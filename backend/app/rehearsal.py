"""Rehearsal: run a workflow over recent real events with every effect replaced by a preview, then say in plain
words what would have happened. Nothing is written or sent. A workflow may only go live after one rehearsal passed.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.spec import WorkflowSpec

MAX_EVENTS = 5
STALL_AFTER_S = 45
DONE = ("succeeded", "succeeded_with_warnings", "failed", "needs_user", "cancelled")


class RehearsalError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


def recent_payloads(db: Engine, workflow_id: UUID) -> list[dict]:
    with db.connect() as c:
        rows = c.execute(text(
            "SELECT payload FROM trigger_events WHERE workflow_id=:w AND event_key NOT LIKE 'rehearsal:%' "
            "ORDER BY received_at DESC LIMIT :n"), {"w": workflow_id, "n": MAX_EVENTS}).all()
    return [r[0] for r in rows][::-1]


def start(db: Engine, workflow_id: UUID, payloads: list[dict] | None = None, *, now: datetime | None = None) -> UUID:
    """Queue one rehearsal run per event. Uses the workflow's current version, never a draft in progress."""
    now = now or datetime.now(timezone.utc)
    with db.connect() as c:
        row = c.execute(text("SELECT current_version_id FROM workflows WHERE id=:w"), {"w": workflow_id}).first()
    if row is None or row[0] is None:
        raise RehearsalError("workflow.not_found", "That workflow does not exist.")
    version_id = row[0]
    events = (payloads or recent_payloads(db, workflow_id))[:MAX_EVENTS]
    if not events:
        raise RehearsalError("rehearsal.no_events",
                             "There are no recent events to test with yet. Send a test email to yourself, or give sample data.")
    with db.begin() as c:
        rid = c.execute(text("INSERT INTO rehearsals(workflow_id, version_id) VALUES (:w, :v) RETURNING id"),
                        {"w": workflow_id, "v": version_id}).scalar()
        for i, payload in enumerate(events):
            ev = c.execute(text(
                "INSERT INTO trigger_events(workflow_id, event_key, payload, received_at) "
                "VALUES (:w, :k, CAST(:p AS jsonb), :now) RETURNING id"),
                {"w": workflow_id, "k": f"rehearsal:{rid}:{i}", "p": json.dumps(payload), "now": now}).scalar()
            c.execute(text(
                "INSERT INTO runs(workflow_id, version_id, trigger_event_id, mode, status, available_at, created_at, rehearsal_id) "
                "VALUES (:w, :v, :e, 'rehearsal', 'queued', :now, :now, :r)"),
                {"w": workflow_id, "v": version_id, "e": ev, "now": now, "r": rid})
    return rid


def _label(step_type: str) -> str:
    return {"sheets.upsert_row": "Google Sheet", "slack.post_message": "Slack", "ai.extract": "AI reading"}.get(step_type, step_type)


def report(db: Engine, rehearsal_id: UUID) -> dict[str, Any] | None:
    """Plain-words result. While runs are still going, status is 'running'. Once all finish it is stored."""
    with db.connect() as c:
        rh = c.execute(text("SELECT id, workflow_id, version_id, status, report, created_at FROM rehearsals WHERE id=:r"),
                       {"r": rehearsal_id}).mappings().first()
        if rh is None:
            return None
        if rh["status"] != "running":
            return {**rh["report"], "id": str(rh["id"]), "status": rh["status"]}
        spec = WorkflowSpec.model_validate(c.execute(text("SELECT spec FROM workflow_versions WHERE id=:v"),
                                                     {"v": rh["version_id"]}).scalar())
        runs = c.execute(text("SELECT id, status, error_code, error_facts FROM runs WHERE rehearsal_id=:r ORDER BY created_at, id"),
                         {"r": rehearsal_id}).mappings().all()
        steps = c.execute(text(
            "SELECT rs.run_id, rs.step_id, rs.status, rs.output, rs.simulated, rs.error_code FROM run_steps rs "
            "JOIN runs r ON r.id=rs.run_id WHERE r.rehearsal_id=:r ORDER BY rs.step_id, rs.attempt"), {"r": rehearsal_id}).mappings().all()
    if any(r["status"] not in DONE for r in runs):
        age = (datetime.now(timezone.utc) - rh["created_at"]).total_seconds()
        if age > STALL_AFTER_S and any(r["status"] == "queued" for r in runs):
            return {"id": str(rehearsal_id), "status": "stalled", "headline": "Nothing picked up the rehearsal", "items": [], "checked": len(runs),
                    "problems": ["The background worker is not running, so the rehearsal never started. Start it with: docker compose up -d worker. Then rehearse again."]}
        return {"id": str(rehearsal_id), "status": "running", "headline": "Rehearsing…", "items": [], "checked": len(runs)}

    by_step = {s.id: s for s in spec.steps}
    final: dict[tuple, dict] = {}
    for s in steps:                       # later attempts overwrite earlier ones
        final[(s["run_id"], s["step_id"])] = s
    problems: list[str] = []
    for r in runs:
        if r["status"] != "succeeded":
            facts = r["error_facts"] or {}
            problems.append(facts.get("message") or f"A rehearsal run ended as {r['status']}" + (f" ({r['error_code']})" if r["error_code"] else ""))

    items: list[dict] = []
    for step_id, step in by_step.items():
        outs = [s for (rid, sid), s in final.items() if sid == step_id and s["status"] == "succeeded"]
        if step.type == "sheets.upsert_row":
            keys = [str((s["output"] or {}).get("key", "")) for s in outs]
            unique, dupes = len(set(keys)), len(keys) - len(set(keys))
            items.append({"step": step_id, "ok": bool(keys), "text": f"{unique} row{'s' if unique != 1 else ''} would be added to your sheet"})
            if dupes:
                items.append({"step": step_id, "ok": True, "text": f"{dupes} duplicate{'s' if dupes != 1 else ''} would update an existing row instead"})
        elif step.type == "slack.post_message":
            items.append({"step": step_id, "ok": bool(outs), "text": f"{len(outs)} Slack message{'s' if len(outs) != 1 else ''} would be posted (none were sent)"})
        elif step.type == "ai.extract":
            items.append({"step": step_id, "ok": bool(outs), "text": f"The AI read {len(outs)} email{'s' if len(outs) != 1 else ''}"})
        else:
            items.append({"step": step_id, "ok": bool(outs), "text": f"{_label(step.type)}: {len(outs)} ran"})
    passed = not problems and all(i["ok"] for i in items)
    out = {"headline": "Last rehearsal passed" if passed else "The rehearsal found problems", "items": items,
           "problems": problems, "checked": len(runs), "nothing_sent": True}
    with db.begin() as c:
        c.execute(text("UPDATE rehearsals SET status=:s, report=CAST(:p AS jsonb), finished_at=now() WHERE id=:r AND status='running'"),
                  {"s": "passed" if passed else "failed", "p": json.dumps(out), "r": rehearsal_id})
    return {**out, "id": str(rehearsal_id), "status": "passed" if passed else "failed"}


def latest(db: Engine, workflow_id: UUID) -> dict[str, Any] | None:
    with db.connect() as c:
        rid = c.execute(text("SELECT id FROM rehearsals WHERE workflow_id=:w ORDER BY created_at DESC LIMIT 1"), {"w": workflow_id}).scalar()
    return report(db, rid) if rid else None


def passed_for_current_version(db: Engine, workflow_id: UUID) -> bool:
    with db.connect() as c:
        row = c.execute(text(
            "SELECT 1 FROM rehearsals r JOIN workflows w ON w.id=r.workflow_id AND w.current_version_id=r.version_id "
            "WHERE r.workflow_id=:w AND r.status='passed' LIMIT 1"), {"w": workflow_id}).first()
    return row is not None
