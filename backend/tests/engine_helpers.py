from __future__ import annotations

import copy
import json
import random
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.engine import RunEngine, StepError


class FakeClock:
    def __init__(self):
        self.t = datetime(2026, 11, 29, 12, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.t

    def advance(self, seconds: float):
        self.t += timedelta(seconds=seconds)


class SimulatedCrash(BaseException):
    """A worker dying mid-step. BaseException so the engine's own error handling cannot swallow it."""


@dataclass
class World:
    sheet_rows: dict = field(default_factory=dict)
    slack_sent: dict = field(default_factory=dict)
    sheet_errors: list = field(default_factory=list)
    slack_errors: list = field(default_factory=list)
    extract_error: Exception | None = None
    sheet_crash_once: bool = False
    slack_crash_once: bool = False
    sheet_always_crash: bool = False
    slack_hook: object = None
    sheet_calls: int = 0
    slack_calls: int = 0
    extract_calls: int = 0

    def handlers(self):
        def extract(ctx):
            self.extract_calls += 1
            if self.extract_error:
                raise self.extract_error
            return {"company": "Northwind Analytics", "role": "Data Analyst", "status": "interview"}

        def sheets(ctx):
            self.sheet_calls += 1
            if self.sheet_always_crash:
                raise SimulatedCrash()
            if self.sheet_errors:
                raise self.sheet_errors.pop(0)
            self.sheet_rows[ctx.params["key"]] = ctx.params["values"]      # upsert by key
            if self.sheet_crash_once:
                self.sheet_crash_once = False
                raise SimulatedCrash()                                      # dies after the effect, before recording
            return {"row_key": ctx.params["key"]}

        def slack(ctx):
            self.slack_calls += 1
            if self.slack_errors:
                raise self.slack_errors.pop(0)
            self.slack_sent.setdefault(ctx.idempotency_key, ctx.params["text"])   # effect-level dedupe
            if self.slack_hook:
                hook, self.slack_hook = self.slack_hook, None
                hook()                                                              # runs while this worker is 'slow'
            if self.slack_crash_once:
                self.slack_crash_once = False
                raise SimulatedCrash()
            return {"ts": "1700000000.000100"}

        return {"ai.extract": extract, "sheets.upsert_row": sheets, "slack.post_message": slack}


def payload(msg_id: str = "m1", subject: str = "Interview at Northwind Analytics") -> dict:
    return {"message": {"id": msg_id, "subject": subject, "snippet": "We would like to schedule...",
                        "date": "2026-11-29", "sender": "sarah@creative.co"}}


def seed(db, spec: dict, *, status: str = "active") -> dict:
    with db.begin() as c:
        uid = c.execute(text("INSERT INTO users(email) VALUES (:e) RETURNING id"), {"e": f"{uuid.uuid4()}@x.io"}).scalar()
        for ref, provider in (("cred_gmail_main", "google"), ("cred_google_main", "google"), ("cred_slack_main", "slack")):
            c.execute(text(
                "INSERT INTO credentials(user_id, provider, ref, secret_enc, key_id) VALUES (:u, :p, :r, '\\x00', 'k1')"),
                {"u": uid, "p": provider, "r": ref})
        wid = c.execute(text("INSERT INTO workflows(user_id, name, status) VALUES (:u, 'w', :s) RETURNING id"),
                        {"u": uid, "s": status}).scalar()
        vid = c.execute(text(
            "INSERT INTO workflow_versions(workflow_id, version, spec, spec_hash) VALUES (:w, 1, CAST(:s AS jsonb), 'h') RETURNING id"),
            {"w": wid, "s": json.dumps(spec)}).scalar()
        c.execute(text("UPDATE workflows SET current_version_id=:v WHERE id=:w"), {"v": vid, "w": wid})
    return {"user_id": uid, "workflow_id": wid, "version_id": vid}


def make_engine(db, world: World, clock: FakeClock, **kw) -> RunEngine:
    kw.setdefault("rng", random.Random(7))
    return RunEngine(db, world.handlers(), clock=clock, **kw)


def run_row(db, run_id):
    with db.connect() as c:
        return c.execute(text(
            "SELECT status, error_code, error_facts, lease_owner, lease_until, claim_count, available_at "
            "FROM runs WHERE id=:r"), {"r": run_id}).mappings().one()


def steps(db, run_id, step_id=None):
    q = "SELECT step_id, attempt, status, error_code, output FROM run_steps WHERE run_id=:r"
    params = {"r": run_id}
    if step_id:
        q += " AND step_id=:s"
        params["s"] = step_id
    with db.connect() as c:
        return [dict(r) for r in c.execute(text(q + " ORDER BY step_id, attempt"), params).mappings()]


def run_until_done(engine, clock, db, run_id, worker="w1", tick=5, max_ticks=200):
    for _ in range(max_ticks):
        engine.work_once(worker)
        status = run_row(db, run_id)["status"]
        if status not in ("queued", "running"):
            return status
        clock.advance(tick)
    raise AssertionError("run never reached a terminal status")


def spec_with(wf1: dict, fn) -> dict:
    d = copy.deepcopy(wf1)
    fn(d)
    return d
