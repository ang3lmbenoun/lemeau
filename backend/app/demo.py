"""Public demo: a guest session with sample emails and a ready job tracker. Rehearsal only.

A guest never connects Google or Slack and never goes live, so no real email is read and nothing is sent. The AI
reading step answers from a fixed table instead of calling a model, so strangers cannot spend anyone's AI quota.
Guest accounts and everything they own are deleted when they expire (ON DELETE CASCADE does the work)."""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.config import Settings
from app.routes_oauth import get_db

GUEST_DOMAIN = "demo.lemeau.invalid"

SAMPLES = [
    {"id": "demo-1", "subject": "Interview invitation: Data Analyst at Northwind", "sender": "Priya Shah <recruiting@northwind.example>",
     "snippet": "Hi, we would like to invite you to interview for the Data Analyst role at Northwind. Are you free Thursday at 2pm?",
     "fields": {"company": "Northwind", "role": "Data Analyst", "status": "Interview"}},
    {"id": "demo-2", "subject": "Thanks for applying to Contoso", "sender": "Contoso Careers <no-reply@contoso.example>",
     "snippet": "Thank you for applying for the BI Developer position at Contoso. We received your application and will be in touch.",
     "fields": {"company": "Contoso", "role": "BI Developer", "status": "Applied"}},
    {"id": "demo-3", "subject": "Update on your application to Fabrikam", "sender": "Fabrikam Talent <jobs@fabrikam.example>",
     "snippet": "After careful review we have decided to move forward with other candidates for the Reporting Analyst role at Fabrikam.",
     "fields": {"company": "Fabrikam", "role": "Reporting Analyst", "status": "Rejected"}},
    {"id": "demo-4", "subject": "Offer: Analytics Engineer at Tailspin", "sender": "Sam Lee <sam@tailspin.example>",
     "snippet": "We are delighted to offer you the Analytics Engineer position at Tailspin. The offer letter is attached.",
     "fields": {"company": "Tailspin", "role": "Analytics Engineer", "status": "Offer"}},
]
STATUSES = "enum[Applied, Interview, Offer, Rejected, Other]"


def canned_extract(params: dict) -> dict:
    """What the AI reading step returns for a guest: the answer stored with the sample email whose text it was given."""
    given = str(params.get("input", ""))
    for s in SAMPLES:
        if s["subject"] in given or s["snippet"][:40] in given:
            return dict(s["fields"])
    return {"company": "", "role": "", "status": "Other"}


def seed_spec() -> dict:
    retry = {"max": 5, "backoff": "exp_jitter", "base_s": 2, "honor_retry_after": True}
    return {
        "schema_version": "1.0",
        "meta": {"name": "Job tracker (demo)", "created_by": "template",
                 "plain_summary": "When a job email arrives, read the company, role and status, add one row to the Job Tracker sheet, and tell me in Slack. Nothing happens twice for the same email."},
        "trigger": {"id": "t_gmail", "type": "gmail.new_message", "credential": "cred_google_main",
                    "params": {"query": "newer_than:7d", "poll_interval_s": 60}, "event_key": "{{ message.id }}"},
        "steps": [
            {"id": "read", "type": "ai.extract",
             "params": {"input": "{{ trigger.message.subject }}. {{ trigger.message.snippet }}",
                        "schema": {"company": "string", "role": "string", "status": STATUSES}},
             "retry": retry, "on_error": "fail_run"},
            {"id": "sheet_row", "type": "sheets.upsert_row", "credential": "cred_google_main",
             "params": {"spreadsheet_id": "demo-sheet", "range": "Tracker!A:E", "key_column": "E", "key": "{{ trigger.message.id }}",
                        "values": ["{{ trigger.message.date }}", "{{ read.company }}", "{{ read.role }}", "{{ read.status }}", "{{ trigger.message.id }}"]},
             "idempotency_key": "{{ run.workflow_version_id }}:{{ trigger.message.id }}:sheet_row", "retry": retry, "on_error": "fail_run"},
            {"id": "tell_me", "type": "slack.post_message", "credential": "cred_slack_main",
             "params": {"channel": "#job-search", "text": "{{ read.status }}: {{ read.role }} at {{ read.company }}"},
             "idempotency_key": "{{ run.workflow_version_id }}:{{ trigger.message.id }}:tell_me", "retry": retry, "on_error": "fail_run"},
        ],
        "edges": [{"from": "t_gmail", "to": "read"}, {"from": "read", "to": "sheet_row"}, {"from": "sheet_row", "to": "tell_me"}],
    }


def _payload(s: dict, now: datetime, i: int) -> dict:
    return {"message": {"id": s["id"], "thread_id": s["id"], "subject": s["subject"], "sender": s["sender"], "snippet": s["snippet"],
                        "date": (now - timedelta(hours=3 * (i + 1))).isoformat(), "labels": ["INBOX"]}}


def purge_expired(db: Engine) -> int:
    with db.begin() as c:
        return c.execute(text("DELETE FROM users WHERE is_guest AND guest_expires_at < now()")).rowcount


def create_guest(db: Engine, cfg: Settings) -> tuple[UUID, str]:
    from app.spec import WorkflowSpec
    from app.spec.models import spec_hash
    purge_expired(db)
    with db.connect() as c:
        live = c.execute(text("SELECT count(*) FROM users WHERE is_guest")).scalar()
    if live >= cfg.lemeau_max_guests:
        raise HTTPException(503, {"code": "demo.full", "message": "The demo is full right now. Try again in an hour."})
    email = f"guest-{secrets.token_hex(6)}@{GUEST_DOMAIN}"
    expires = datetime.now(timezone.utc) + timedelta(hours=cfg.lemeau_guest_hours)
    spec_json = seed_spec()
    spec = WorkflowSpec.model_validate(spec_json)
    now = datetime.now(timezone.utc)
    with db.begin() as c:
        uid = c.execute(text("INSERT INTO users(email, is_guest, guest_expires_at) VALUES (:e, true, :x) RETURNING id"),
                        {"e": email, "x": expires}).scalar()
        for ref, provider, label in (("cred_google_main", "google", "Sample Google account (demo)"),
                                     ("cred_slack_main", "slack", "Sample Slack workspace (demo)")):
            c.execute(text("INSERT INTO credentials(user_id, provider, account_label, secret_enc, key_id, status, ref) "
                           "VALUES (:u, :p, :l, :s, 'demo', 'healthy', :r)"),
                      {"u": uid, "p": provider, "l": label, "s": b"demo", "r": ref})
        c.execute(text("INSERT INTO companions(user_id, name, tone, emoji, generation, avatar) "
                       "VALUES (:u, 'Nora', 'plain', 'none', 'plain', CAST(:a AS jsonb))"),
                  {"u": uid, "a": json.dumps({"portrait": "f_02", "accent": "#634BFC"})})
        c.execute(text("INSERT INTO user_profiles(user_id, profile) VALUES (:u, CAST(:p AS jsonb))"),
                  {"u": uid, "p": json.dumps({"preferred_name": "Guest", "onboarded": True, "tools": ["Gmail", "Google Sheets", "Slack"],
                                              "first_goal": "Try the job tracker"})})
        wf = c.execute(text("INSERT INTO workflows(user_id, name, created_by) VALUES (:u, :n, 'template') RETURNING id"),
                       {"u": uid, "n": spec.meta.name}).scalar()
        ver = c.execute(text("INSERT INTO workflow_versions(workflow_id, version, spec, plain_summary, spec_hash) "
                             "VALUES (:w, 1, CAST(:s AS jsonb), :p, :h) RETURNING id"),
                        {"w": wf, "s": json.dumps(spec_json), "p": spec.meta.plain_summary, "h": spec_hash(spec)}).scalar()
        c.execute(text("UPDATE workflows SET current_version_id=:v WHERE id=:w"), {"v": ver, "w": wf})
        for i, s in enumerate(SAMPLES):          # sample "recent emails": rehearsal reads the newest of these
            c.execute(text("INSERT INTO trigger_events(workflow_id, event_key, payload, received_at) VALUES (:w, :k, CAST(:p AS jsonb), :n)"),
                      {"w": wf, "k": s["id"], "p": json.dumps(_payload(s, now, i)), "n": now - timedelta(hours=3 * (i + 1))})
    return uid, email


def is_guest(db: Engine, user_id: UUID) -> bool:
    with db.connect() as c:
        return bool(c.execute(text("SELECT is_guest FROM users WHERE id=:i"), {"i": user_id}).scalar())


def real_account_only(what: str):
    """Dependency: a guest gets a plain 403 on anything that touches the real world or spends AI quota."""
    from app.auth import current_user

    def dep(user_id: UUID = Depends(current_user), db: Engine = Depends(get_db)) -> UUID:
        if is_guest(db, user_id):
            raise HTTPException(403, {"code": "demo.not_in_demo", "message": f"{what} is switched off in the demo. Create a free account to use it."})
        return user_id
    return dep



def run_inline(limit: int = 20) -> int:
    """Run queued runs inside the API process. Used for guests, so the demo works on one free web service."""
    from app.tasks import WORKER_ID, _ctx
    engine = _ctx()[4]
    done = 0
    while done < limit and engine.work_once(WORKER_ID):
        done += 1
    return done
