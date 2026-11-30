"""Deterministic run engine. No LLM. Executes a pinned workflow version step by step.

Guarantees (each covered by tests):
- Trigger dedupe: the same (workflow, event_key) creates exactly one run.
- Step results are committed before the next step starts; a re-claimed run resumes from the last committed step.
- A step whose idempotency_key already succeeded anywhere reuses that output instead of repeating the effect.
- Effects must also be idempotent at the target (upsert by key, Slack metadata check): the engine can crash
  after an effect and before recording it, and the retry then repeats the call.
- Runs are leased. A worker that loses its lease is fenced out of all writes (LostLease).
- Retries follow the error class. Auth errors never loop: refresh once, then needs_user.
- A run that keeps crashing workers is failed after max_claims. No run stays 'running' forever.
"""
from __future__ import annotations

import json
import logging
import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Mapping
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.engine.errors import LostLease, RunAbort, StepError
from app.previews import PREVIEWS
from app.spec import WorkflowSpec
from app.spec.expressions import ExpressionError, evaluate, render
from app.spec.models import Step

log = logging.getLogger("lemeau.engine")

WORKER_LOST = "engine.worker_lost"


@dataclass(frozen=True)
class StepContext:
    run_id: UUID
    step_id: str
    type: str
    params: dict[str, Any]
    credential: str | None
    idempotency_key: str | None
    attempt: int
    user_id: UUID
    simulated: bool = False


Handler = Callable[[StepContext], dict]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RunEngine:
    def __init__(
        self,
        db: Engine,
        handlers: Mapping[str, Handler],
        *,
        clock: Callable[[], datetime] = _utcnow,
        lease_s: float = 60,
        max_claims: int = 5,
        rng: random.Random | None = None,
        refresh_credential: Callable[[UUID, str], bool] | None = None,
        debug_step_delay_s: float = 0,
        debug_before_step_delay_s: float = 0,
        previews: Mapping[str, Handler] | None = None,
    ):
        self.db = db
        self.handlers = dict(handlers)
        self.clock = clock
        self.lease_s = lease_s
        self.max_claims = max_claims
        self.rng = rng or random.Random()
        self.refresh_credential = refresh_credential
        self.previews = dict(PREVIEWS if previews is None else previews)
        self.debug_before_step_delay_s = debug_before_step_delay_s   # test hook: pause before a step's handler runs
        self.debug_step_delay_s = debug_step_delay_s   # test hook: pause after a step's effect, before its result is saved

    # ------------------------------------------------------------------ ingest
    def compute_event_key(self, spec: WorkflowSpec, payload: dict) -> str:
        return str(render(spec.trigger.event_key, payload))

    def ingest(self, workflow_id: UUID, payload: dict, event_key: str | None = None) -> UUID | None:
        """Record a trigger event and queue a run. Returns the run id, or None if this event was already seen."""
        now = self.clock()
        with self.db.begin() as c:
            row = c.execute(text(
                "SELECT w.current_version_id, v.spec FROM workflows w "
                "JOIN workflow_versions v ON v.id = w.current_version_id WHERE w.id = :w"), {"w": workflow_id}).first()
            if row is None:
                raise ValueError("workflow has no current version")
            version_id, spec_json = row
            if event_key is None:
                event_key = self.compute_event_key(WorkflowSpec.model_validate(spec_json), payload)
            ev = c.execute(text(
                "INSERT INTO trigger_events(workflow_id, event_key, payload, received_at) "
                "VALUES (:w, :k, CAST(:p AS jsonb), :now) ON CONFLICT (workflow_id, event_key) DO NOTHING RETURNING id"),
                {"w": workflow_id, "k": event_key, "p": json.dumps(payload), "now": now}).scalar()
            if ev is None:
                self._log("event_duplicate", workflow_id=workflow_id, event_key=event_key)
                return None
            run_id = c.execute(text(
                "INSERT INTO runs(workflow_id, version_id, trigger_event_id, mode, status, available_at, created_at) "
                "VALUES (:w, :v, :e, 'live', 'queued', :now, :now) RETURNING id"),
                {"w": workflow_id, "v": version_id, "e": ev, "now": now}).scalar()
        self._log("run_queued", run_id=run_id, workflow_id=workflow_id, event_key=event_key)
        return run_id

    # ------------------------------------------------------------------ claim
    def claim(self, worker: str) -> UUID | None:
        now = self.clock()
        with self.db.begin() as c:
            doomed = c.execute(text(
                "UPDATE runs SET status='failed', finished_at=:now, lease_until=NULL, lease_owner=NULL, "
                "error_code='engine.crash_loop', "
                "error_facts=CAST(:f AS jsonb) "
                "WHERE status='running' AND lease_until < :now AND claim_count >= :max RETURNING id"),
                {"now": now, "max": self.max_claims,
                 "f": json.dumps({"code": "engine.crash_loop", "message": "workers kept dying while running this"})}).fetchall()
            for (rid,) in doomed:
                self._log("run_crash_loop", level=logging.ERROR, run_id=rid)
            row = c.execute(text(
                "UPDATE runs SET status='running', lease_owner=:w, lease_until=:lease, "
                "started_at=COALESCE(started_at, :now), claim_count=claim_count+1 "
                "WHERE id = ("
                "  SELECT r.id FROM runs r JOIN workflows w ON w.id = r.workflow_id "
                "  WHERE ((r.status='queued' AND r.available_at <= :now) OR (r.status='running' AND r.lease_until < :now)) "
                "    AND (r.mode='rehearsal' OR w.status='active') "
                "  ORDER BY r.available_at, r.created_at FOR UPDATE OF r SKIP LOCKED LIMIT 1) "
                "RETURNING id, claim_count"),
                {"w": worker, "lease": now + timedelta(seconds=self.lease_s), "now": now}).first()
        if row is None:
            return None
        self._log("run_claimed", run_id=row[0], worker=worker, claim_count=row[1])
        return row[0]

    def work_once(self, worker: str) -> UUID | None:
        run_id = self.claim(worker)
        if run_id is None:
            return None
        try:
            self._execute(run_id, worker)
        except LostLease:
            self._log("lost_lease", level=logging.WARNING, run_id=run_id, worker=worker)
        return run_id

    # ------------------------------------------------------------------ execute
    def _execute(self, run_id: UUID, worker: str) -> None:
        run = self._load_run(run_id)
        spec = WorkflowSpec.model_validate(run["spec"])
        self._mark_lost_attempts(run_id, worker)
        ctx: dict[str, Any] = {
            "trigger": run["payload"],
            "run": {"id": str(run_id), "workflow_version_id": str(run["version_id"])},
        }
        state: dict[str, str] = {spec.trigger.id: "ok"}
        incoming = {s.id: [e for e in spec.edges if e.to == s.id] for s in spec.steps}
        warnings = False
        try:
            for step in self._order(spec):
                self._heartbeat(run_id, worker)
                if not self._is_active(incoming[step.id], state, ctx):
                    self._record_skip(run_id, worker, step.id)
                    state[step.id] = "skipped"
                    continue
                final = self._latest_final(run_id, step.id)
                if final is not None:
                    out = final["output"] or {}
                    ctx[step.id] = {**out, "ok": final["status"] == "succeeded"}
                    state[step.id] = "ok" if final["status"] == "succeeded" else ("skipped" if out.get("skipped") else "failed_continued")
                    warnings = warnings or final["status"] != "succeeded"
                    continue
                result = self._run_step(run, worker, spec, step, ctx)
                if result in ("wait", "stop"):
                    return
                state[step.id] = result
                warnings = warnings or result in ("failed_continued", "skipped")
            self._finish(run_id, worker, "succeeded_with_warnings" if warnings else "succeeded", None, None)
            self._log("run_finished", run_id=run_id, status="succeeded_with_warnings" if warnings else "succeeded")
        except RunAbort as abort:
            self._finish(run_id, worker, "failed", abort.code, {"code": abort.code, "message": abort.message})
            self._log("run_aborted", level=logging.ERROR, run_id=run_id, code=abort.code, message=abort.message)

    def _is_active(self, edges, state, ctx) -> bool:
        for e in edges:
            if state.get(e.from_) not in ("ok", "failed_continued"):
                continue
            if e.when is None:
                return True
            try:
                value = render(e.when, ctx) if "{{" in e.when else evaluate(e.when, ctx)
            except ExpressionError as exc:
                raise RunAbort("spec.expression_failed", f"edge condition could not be evaluated: {exc}") from None
            if value:
                return True
        return False

    @staticmethod
    def _order(spec: WorkflowSpec) -> list[Step]:
        done = {spec.trigger.id}
        remaining = list(spec.steps)
        out: list[Step] = []
        while remaining:
            progressed = False
            for s in list(remaining):
                preds = [e.from_ for e in spec.edges if e.to == s.id]
                if all(p in done for p in preds):
                    out.append(s)
                    done.add(s.id)
                    remaining.remove(s)
                    progressed = True
            if not progressed:
                raise RunAbort("spec.cycle", "steps contain a cycle")
        return out

    def _run_step(self, run: dict, worker: str, spec: WorkflowSpec, step: Step, ctx: dict) -> str:
        run_id = run["id"]
        simulated = run.get("mode") == "rehearsal"
        handler = self._pick_handler(step.type, simulated)
        try:
            params = render(step.params, ctx)
            key = render(step.idempotency_key, ctx) if step.idempotency_key else None
        except ExpressionError as exc:
            raise RunAbort("spec.expression_failed", f"step {step.id}: {exc}") from None

        if key is not None and not simulated:
            reused = self._succeeded_by_key(key)
            if reused is not None:
                self._record_reuse(run_id, worker, step.id, key, reused)
                ctx[step.id] = {**reused, "ok": True}
                self._log("step_reused", run_id=run_id, step=step.id, idempotency_key=key)
                return "ok"

        attempt, retries_used = self._attempt_counts(run_id, step.id)
        attempt += 1
        self._start_attempt(run_id, worker, step.id, attempt, params, key, simulated)
        self._heartbeat(run_id, worker)
        self._log("step_start", run_id=run_id, step=step.id, attempt=attempt)
        sctx = StepContext(run_id, step.id, step.type, params, step.credential, key, attempt, run["user_id"], simulated)
        if self.debug_before_step_delay_s:
            self._log("debug_before_step_delay", level=logging.WARNING, run_id=run_id, step=step.id,
                      seconds=self.debug_before_step_delay_s)
            time.sleep(self.debug_before_step_delay_s)
        try:
            out = handler(sctx)
        except StepError as err:
            return self._on_error(run, worker, step, attempt, retries_used, err, ctx)
        except Exception as exc:  # unexpected bug in a handler: treat as unknown, never crash the worker
            err = StepError("engine.unexpected", "unknown", f"{type(exc).__name__}: {exc}", raw={"type": type(exc).__name__})
            return self._on_error(run, worker, step, attempt, retries_used, err, ctx)

        if self.debug_step_delay_s:
            self._log("debug_step_delay", level=logging.WARNING, run_id=run_id, step=step.id, seconds=self.debug_step_delay_s)
            time.sleep(self.debug_step_delay_s)

        with self.db.begin() as c:
            self._fence(c, run_id, worker)
            c.execute(text(
                "UPDATE run_steps SET status='succeeded', output=CAST(:o AS jsonb), finished_at=:now "
                "WHERE run_id=:r AND step_id=:s AND attempt=:a"),
                {"o": json.dumps(out), "now": self.clock(), "r": run_id, "s": step.id, "a": attempt})
        ctx[step.id] = {**out, "ok": True}
        self._log("step_succeeded", run_id=run_id, step=step.id, attempt=attempt)
        return "ok"

    def _on_error(self, run, worker, step: Step, attempt: int, retries_used: int, err: StepError, ctx: dict) -> str:
        run_id = run["id"]
        policy = step.retry
        self._log("step_error", level=logging.WARNING, run_id=run_id, step=step.id, attempt=attempt,
                  code=err.code, klass=err.klass)

        if err.klass == "auth":
            if retries_used == 0 and self.refresh_credential and step.credential:
                try:
                    if self.refresh_credential(run["user_id"], step.credential):
                        return self._schedule_retry(run_id, worker, step.id, attempt, err, delay=0)
                except StepError as refresh_err:
                    err = refresh_err          # the refresh's reason (e.g. google.invalid_grant) is the real one
            if err.klass == "auth":
                self._mark_credential(run["user_id"], step.credential, err)
                return self._stop(run_id, worker, step.id, attempt, retries_used, err, "needs_user")
        if err.klass == "permission":
            return self._stop(run_id, worker, step.id, attempt, retries_used, err, "needs_user")

        allowed = (retries_used < policy.max) if err.klass == "transient" else \
                  (retries_used < 1) if err.klass == "unknown" else False
        if allowed:
            return self._schedule_retry(run_id, worker, step.id, attempt, err, delay=self._delay(step, retries_used + 1, err))

        if step.on_error == "fail_run":
            return self._stop(run_id, worker, step.id, attempt, retries_used, err, "failed")

        # continue policies: record the failure, keep going
        skipped = step.on_error == "skip"
        defaults = step.params.get("defaults", {}) if step.on_error == "continue_with_defaults" else {}
        output = {**defaults, "continued": True, **({"skipped": True} if skipped else {})}
        with self.db.begin() as c:
            self._fence(c, run_id, worker)
            c.execute(text(
                "UPDATE run_steps SET status='failed', error_code=:c, error_raw=CAST(:raw AS jsonb), "
                "output=CAST(:o AS jsonb), finished_at=:now WHERE run_id=:r AND step_id=:s AND attempt=:a"),
                {"c": err.code, "raw": json.dumps(err.raw if err.raw is not None else {"message": err.message}),
                 "o": json.dumps(output), "now": self.clock(), "r": run_id, "s": step.id, "a": attempt})
        ctx[step.id] = {**defaults, "ok": False}
        self._log("step_failed_continuing", level=logging.WARNING, run_id=run_id, step=step.id, policy=step.on_error)
        return "skipped" if skipped else "failed_continued"

    def _delay(self, step: Step, n: int, err: StepError) -> float:
        p = step.retry
        if p.honor_retry_after and err.retry_after is not None:
            return float(err.retry_after)
        if p.backoff == "none":
            return p.base_s
        d = p.base_s * (2 ** (n - 1))
        if p.backoff == "exp_jitter":
            d *= 0.5 + self.rng.random()
        return d

    # ------------------------------------------------------------------ writes (all fenced by lease ownership)
    def _fence(self, c: Connection, run_id: UUID, worker: str) -> None:
        row = c.execute(text("SELECT lease_owner, status FROM runs WHERE id=:r FOR UPDATE"), {"r": run_id}).first()
        if row is None or row[0] != worker or row[1] != "running":
            raise LostLease()

    def _heartbeat(self, run_id: UUID, worker: str) -> None:
        with self.db.begin() as c:
            n = c.execute(text(
                "UPDATE runs SET lease_until=:t WHERE id=:r AND lease_owner=:w AND status='running'"),
                {"t": self.clock() + timedelta(seconds=self.lease_s), "r": run_id, "w": worker}).rowcount
        if n == 0:
            raise LostLease()

    def _pick_handler(self, node_type: str, rehearsal: bool) -> Handler:
        """Live runs use the real handler. Rehearsals use a preview for any node with an effect; nodes without an
        effect run for real. A node with an effect and no preview blocks the rehearsal rather than risk a write."""
        if rehearsal:
            if node_type in self.previews:
                return self.previews[node_type]
            from app.spec.registry import NODE_TYPES
            info = NODE_TYPES.get(node_type)
            if info is not None and not info.effect and node_type in self.handlers:
                return self.handlers[node_type]
            raise RunAbort("rehearsal.no_preview", f"{node_type} has no safe preview yet, so it cannot be rehearsed")
        handler = self.handlers.get(node_type)
        if handler is None:
            raise RunAbort("engine.no_handler", f"no handler for node type {node_type}")
        return handler

    def _start_attempt(self, run_id, worker, step_id, attempt, params, key, simulated: bool = False) -> None:
        with self.db.begin() as c:
            self._fence(c, run_id, worker)
            c.execute(text(
                "INSERT INTO run_steps(run_id, step_id, attempt, status, input, idempotency_key, started_at, simulated) "
                "VALUES (:r, :s, :a, 'running', CAST(:i AS jsonb), :k, :now, :sim)"),
                {"r": run_id, "s": step_id, "a": attempt, "i": json.dumps(params), "k": key, "now": self.clock(), "sim": simulated})

    def _record_skip(self, run_id, worker, step_id) -> None:
        with self.db.begin() as c:
            self._fence(c, run_id, worker)
            exists = c.execute(text("SELECT 1 FROM run_steps WHERE run_id=:r AND step_id=:s AND status='skipped' AND output->>'reason'='condition_false'"),
                               {"r": run_id, "s": step_id}).first()
            if exists:
                return
            a = c.execute(text("SELECT COALESCE(MAX(attempt),0)+1 FROM run_steps WHERE run_id=:r AND step_id=:s"),
                          {"r": run_id, "s": step_id}).scalar()
            c.execute(text(
                "INSERT INTO run_steps(run_id, step_id, attempt, status, output, started_at, finished_at) "
                "VALUES (:r, :s, :a, 'skipped', CAST(:o AS jsonb), :now, :now)"),
                {"r": run_id, "s": step_id, "a": a, "o": json.dumps({"reason": "condition_false"}), "now": self.clock()})

    def _record_reuse(self, run_id, worker, step_id, key, output) -> None:
        with self.db.begin() as c:
            self._fence(c, run_id, worker)
            a = c.execute(text("SELECT COALESCE(MAX(attempt),0)+1 FROM run_steps WHERE run_id=:r AND step_id=:s"),
                          {"r": run_id, "s": step_id}).scalar()
            c.execute(text(
                "INSERT INTO run_steps(run_id, step_id, attempt, status, output, idempotency_key, started_at, finished_at) "
                "VALUES (:r, :s, :a, 'skipped', CAST(:o AS jsonb), :k, :now, :now)"),
                {"r": run_id, "s": step_id, "a": a, "o": json.dumps({**output, "reused": True}), "k": key, "now": self.clock()})

    def _schedule_retry(self, run_id, worker, step_id, attempt, err: StepError, delay: float) -> str:
        at = self.clock() + timedelta(seconds=delay)
        with self.db.begin() as c:
            self._fence(c, run_id, worker)
            c.execute(text(
                "UPDATE run_steps SET status='retrying', error_code=:c, error_raw=CAST(:raw AS jsonb), "
                "finished_at=:now, next_retry_at=:at WHERE run_id=:r AND step_id=:s AND attempt=:a"),
                {"c": err.code, "raw": json.dumps(err.raw if err.raw is not None else {"message": err.message}),
                 "now": self.clock(), "at": at, "r": run_id, "s": step_id, "a": attempt})
            c.execute(text(
                "UPDATE runs SET status='queued', available_at=:at, lease_until=NULL, lease_owner=NULL WHERE id=:r"),
                {"at": at, "r": run_id})
        self._log("step_retry_scheduled", level=logging.WARNING, run_id=run_id, step=step_id, attempt=attempt,
                  code=err.code, delay_s=delay)
        return "wait"

    def _stop(self, run_id, worker, step_id, attempt, retries_used, err: StepError, status: str) -> str:
        facts = {"code": err.code, "step_id": step_id, "attempts": attempt, "retried": retries_used > 0,
                 "message": err.message[:300]}
        with self.db.begin() as c:
            self._fence(c, run_id, worker)
            c.execute(text(
                "UPDATE run_steps SET status=:st, error_code=:c, error_raw=CAST(:raw AS jsonb), finished_at=:now "
                "WHERE run_id=:r AND step_id=:s AND attempt=:a"),
                {"st": "needs_user" if status == "needs_user" else "failed", "c": err.code,
                 "raw": json.dumps(err.raw if err.raw is not None else {"message": err.message}),
                 "now": self.clock(), "r": run_id, "s": step_id, "a": attempt})
            c.execute(text(
                "UPDATE runs SET status=:st, finished_at=:now, lease_until=NULL, lease_owner=NULL, "
                "error_code=:c, error_facts=CAST(:f AS jsonb) WHERE id=:r"),
                {"st": status, "now": self.clock(), "c": err.code, "f": json.dumps(facts), "r": run_id})
        self._log("run_stopped", level=logging.ERROR, run_id=run_id, status=status, code=err.code, step=step_id)
        return "stop"

    def _finish(self, run_id, worker, status, code, facts) -> None:
        with self.db.begin() as c:
            self._fence(c, run_id, worker)
            c.execute(text(
                "UPDATE runs SET status=:st, finished_at=:now, lease_until=NULL, lease_owner=NULL, "
                "error_code=:c, error_facts=CAST(:f AS jsonb) WHERE id=:r"),
                {"st": status, "now": self.clock(), "c": code, "f": json.dumps(facts) if facts else None, "r": run_id})

    def _mark_credential(self, user_id, ref, err: StepError) -> None:
        if not ref:
            return
        with self.db.begin() as c:
            c.execute(text(
                "UPDATE credentials SET status='needs_reconnect', last_error=CAST(:e AS jsonb) "
                "WHERE user_id=:u AND ref=:ref"),
                {"e": json.dumps({"code": err.code, "message": err.message[:300]}), "u": user_id, "ref": ref})

    # ------------------------------------------------------------------ reads
    def _load_run(self, run_id: UUID) -> dict:
        with self.db.connect() as c:
            row = c.execute(text(
                "SELECT r.id, r.version_id, w.user_id, v.spec, e.payload, r.mode "
                "FROM runs r JOIN workflows w ON w.id=r.workflow_id JOIN workflow_versions v ON v.id=r.version_id "
                "LEFT JOIN trigger_events e ON e.id=r.trigger_event_id WHERE r.id=:r"), {"r": run_id}).one()
        return {"id": row[0], "version_id": row[1], "user_id": row[2], "spec": row[3], "payload": row[4] or {}, "mode": row[5]}

    def _mark_lost_attempts(self, run_id: UUID, worker: str) -> None:
        """Attempts left 'running' by a worker that died are closed out so history is truthful."""
        with self.db.begin() as c:
            self._fence(c, run_id, worker)
            c.execute(text(
                "UPDATE run_steps SET status='failed', error_code=:c, finished_at=:now "
                "WHERE run_id=:r AND status='running'"), {"c": WORKER_LOST, "now": self.clock(), "r": run_id})

    def _attempt_counts(self, run_id: UUID, step_id: str) -> tuple[int, int]:
        with self.db.connect() as c:
            last, used = c.execute(text(
                "SELECT COALESCE(MAX(attempt),0), "
                "COUNT(*) FILTER (WHERE status IN ('retrying','failed') AND COALESCE(error_code,'') <> :lost) "
                "FROM run_steps WHERE run_id=:r AND step_id=:s"), {"r": run_id, "s": step_id, "lost": WORKER_LOST}).one()
        return int(last), int(used)

    def _latest_final(self, run_id: UUID, step_id: str) -> dict | None:
        with self.db.connect() as c:
            row = c.execute(text(
                "SELECT status, output FROM run_steps WHERE run_id=:r AND step_id=:s AND "
                "(status='succeeded' OR (status='failed' AND output->>'continued'='true')) "
                "ORDER BY attempt DESC LIMIT 1"), {"r": run_id, "s": step_id}).first()
        return {"status": row[0], "output": row[1]} if row else None

    def _succeeded_by_key(self, key: str) -> dict | None:
        with self.db.connect() as c:
            row = c.execute(text(
                "SELECT output FROM run_steps WHERE idempotency_key=:k AND status='succeeded' AND simulated=false LIMIT 1"),
                {"k": key}).first()
        return (row[0] or {}) if row else None

    @staticmethod
    def _log(event: str, level: int = logging.INFO, **kv: Any) -> None:
        log.log(level, "event=%s %s", event, " ".join(f"{k}={v}" for k, v in kv.items()))
