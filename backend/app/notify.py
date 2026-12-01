"""Turns failed live runs into plain-words messages, once per run, and emails them when email is set up."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.explain import explain
from app.mailer import Sender

EMAIL_GAP = timedelta(hours=1)        # at most one email per workflow per hour, so a broken workflow does not flood an inbox


def scan(db: Engine, send: Sender | None = None, now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    with db.connect() as c:
        rows = c.execute(text(
            "SELECT r.id, r.workflow_id, r.error_code, w.user_id, w.name, u.email FROM runs r "
            "JOIN workflows w ON w.id = r.workflow_id JOIN users u ON u.id = w.user_id "
            "WHERE r.mode='live' AND r.status IN ('failed','needs_user') AND r.finished_at > :since "
            "AND NOT EXISTS (SELECT 1 FROM notifications n WHERE n.run_id = r.id) ORDER BY r.finished_at"),
            {"since": now - timedelta(days=2)}).all()
    made = 0
    for run_id, wf_id, code, user_id, wf_name, email in rows:
        ex = explain(code)
        with db.begin() as c:
            nid = c.execute(text(
                "INSERT INTO notifications(user_id, workflow_id, run_id, title, body, action, app) "
                "VALUES (:u, :w, :r, :t, :b, :a, :app) ON CONFLICT (run_id) DO NOTHING RETURNING id"),
                {"u": user_id, "w": wf_id, "r": run_id, "t": f"{wf_name}: {ex['title']}", "b": f"{ex['what']} {ex['fix']}",
                 "a": ex["action"], "app": ex["app"]}).scalar()
        if nid is None:
            continue
        made += 1
        if send and email and _may_email(db, wf_id, now):
            ok = send(email, f"Lemeau: {wf_name} needs you", f"{ex['title']}\n\n{ex['what']}\n\nWhat to do: {ex['fix']}\n\nOpen Lemeau to fix it.")
            if ok:
                with db.begin() as c:
                    c.execute(text("UPDATE notifications SET emailed_at=:n WHERE id=:i"), {"n": now, "i": nid})
    return made


def _may_email(db: Engine, workflow_id: UUID, now: datetime) -> bool:
    with db.connect() as c:
        return c.execute(text("SELECT 1 FROM notifications WHERE workflow_id=:w AND emailed_at > :t"),
                         {"w": workflow_id, "t": now - EMAIL_GAP}).first() is None
