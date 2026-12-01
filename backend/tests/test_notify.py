from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import notify
from app.explain import BANNED, FALLBACK, TABLE, explain
from app.main import app
from app.routes_oauth import get_db
from tests.auth_helpers import login
from tests.engine_helpers import seed


def test_every_explanation_is_in_plain_words():
    for code, e in list(TABLE.items()) + [("fallback", FALLBACK)]:
        for part in (e["title"], e["what"], e["fix"]):
            low = part.lower()
            assert not any(b in low for b in BANNED), (code, part)
        assert e["action"] in {"reconnect", "edit", "retry", "wait", "none"}


def test_unknown_and_missing_codes_still_get_an_answer():
    assert explain("nobody.knows")["title"] == FALLBACK["title"] and explain("nobody.knows")["code"] == "nobody.knows"
    assert explain(None)["code"] is None
    assert explain("google.invalid_grant")["action"] == "reconnect"


@pytest.fixture
def env(migrated, wf1):
    db, _ = migrated
    ids = seed(db, wf1)
    return db, ids


def fail_run(db, ids, code="google.invalid_grant", mode="live", status="failed"):
    with db.begin() as c:
        return c.execute(text(
            "INSERT INTO runs(workflow_id, version_id, mode, status, error_code, finished_at) "
            "VALUES (:w, :v, :m, :s, :c, now()) RETURNING id"),
            {"w": ids["workflow_id"], "v": ids["version_id"], "m": mode, "s": status, "c": code}).scalar()


def test_a_failed_live_run_makes_one_message_and_rehearsals_make_none(env):
    db, ids = env
    fail_run(db, ids, mode="rehearsal")
    assert notify.scan(db) == 0
    rid = fail_run(db, ids)
    assert notify.scan(db) == 1 and notify.scan(db) == 0
    with db.connect() as c:
        row = c.execute(text("SELECT title, body, action, app, run_id FROM notifications")).mappings().one()
    assert "sign in again" in row["title"] and row["action"] == "reconnect" and row["app"] == "google" and row["run_id"] == rid


def test_email_goes_out_once_an_hour_per_workflow_and_a_broken_mailer_changes_nothing(env):
    db, ids = env
    sent = []
    send = lambda to, subject, body: sent.append((to, subject, body)) or True
    now = datetime.now(timezone.utc)
    fail_run(db, ids); fail_run(db, ids, code="slack.auth")
    assert notify.scan(db, send, now) == 2
    assert len(sent) == 1 and "needs you" in sent[0][1]
    fail_run(db, ids)
    notify.scan(db, send, now + timedelta(hours=2))
    assert len(sent) == 2
    fail_run(db, ids, code="network.unreachable")
    assert notify.scan(db, lambda *a: False, now + timedelta(hours=4)) == 1       # mail failed, message still exists
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM notifications")).scalar() == 4


def test_notifications_api_is_private_and_markable(env):
    db, ids = env
    fail_run(db, ids); notify.scan(db)
    app.dependency_overrides[get_db] = lambda: db
    try:
        c = TestClient(app)
        assert c.get("/notifications").status_code == 401
        with db.begin() as conn:
            other = conn.execute(text("INSERT INTO users(email) VALUES ('o@example.com') RETURNING id")).scalar()
        mine, theirs = login(db, ids["user_id"]), login(db, other)
        r = c.get("/notifications", headers=mine).json()
        assert r["unread"] == 1 and r["items"][0]["action"] == "reconnect" and r["email_enabled"] is False
        assert c.get("/notifications", headers=theirs).json()["items"] == []
        nid = r["items"][0]["id"]
        assert c.post(f"/notifications/{nid}/read", headers=theirs).status_code == 404
        assert c.post(f"/notifications/{nid}/read", headers=mine).status_code == 200
        assert c.get("/notifications", headers=mine).json()["unread"] == 0
        run = c.get("/runs", headers=mine).json()[0]
        assert run["plain"] == "Google needs you to sign in again"
    finally:
        app.dependency_overrides.clear()
