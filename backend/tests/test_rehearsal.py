import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import rehearsal
from app.main import app
from app.routes_oauth import get_db
from tests.auth_helpers import login
from tests.engine_helpers import FakeClock, World, make_engine, payload, run_row, seed


@pytest.fixture
def env(migrated, wf1):
    db, _ = migrated
    world, clock = World(), FakeClock()
    ids = seed(db, wf1, status="draft")
    return type("Env", (), dict(db=db, world=world, clock=clock, ids=ids, engine=make_engine(db, world, clock), wf1=wf1))


def drain(env):
    n = 0
    while env.engine.work_once("w1") is not None and n < 50:
        n += 1
        env.clock.advance(1)


def test_rehearsal_sends_and_writes_nothing_and_says_so_in_plain_words(env):
    rid = rehearsal.start(env.db, env.ids["workflow_id"], [payload("m1"), payload("m2", "Offer from Contoso")], now=env.clock())
    drain(env)
    rep = rehearsal.report(env.db, rid)
    assert env.world.sheet_calls == 0 and env.world.slack_calls == 0 and env.world.sheet_rows == {} and env.world.slack_sent == {}
    assert env.world.extract_calls == 2                      # reading text has no effect, so it runs for real
    assert rep["status"] == "passed" and rep["headline"] == "Last rehearsal passed" and rep["nothing_sent"] is True
    texts = [i["text"] for i in rep["items"]]
    assert "2 rows would be added to your sheet" in texts
    assert "2 Slack messages would be posted (none were sent)" in texts
    with env.db.connect() as c:
        sim = c.execute(text("SELECT step_id, simulated FROM run_steps rs JOIN runs r ON r.id=rs.run_id WHERE r.rehearsal_id=:r"), {"r": rid}).all()
    assert {s for s, flag in sim if s in ("sheet_append", "slack_ping")} == {"sheet_append", "slack_ping"}
    assert all(flag for _, flag in sim)


def test_same_email_twice_is_reported_as_an_update_not_a_second_row(env):
    rid = rehearsal.start(env.db, env.ids["workflow_id"], [payload("m1"), payload("m1")], now=env.clock())
    drain(env)
    texts = [i["text"] for i in rehearsal.report(env.db, rid)["items"]]
    assert "1 row would be added to your sheet" in texts
    assert "1 duplicate would update an existing row instead" in texts


def test_report_says_running_until_every_run_finishes(env):
    rid = rehearsal.start(env.db, env.ids["workflow_id"], [payload("m1")], now=env.clock())
    assert rehearsal.report(env.db, rid)["status"] == "running"


def test_report_says_stalled_when_nothing_picks_the_runs_up(env):
    rid = rehearsal.start(env.db, env.ids["workflow_id"], [payload("m1")], now=env.clock())
    with env.db.begin() as c:
        c.execute(text("UPDATE rehearsals SET created_at = now() - interval '5 minutes' WHERE id=:r"), {"r": rid})
    rep = rehearsal.report(env.db, rid)
    assert rep["status"] == "stalled" and "docker compose up -d worker" in rep["problems"][0]


def test_a_node_with_an_effect_and_no_preview_blocks_instead_of_writing(env):
    engine = make_engine(env.db, env.world, env.clock, previews={})
    rid = rehearsal.start(env.db, env.ids["workflow_id"], [payload("m1")], now=env.clock())
    while engine.work_once("w1") is not None:
        env.clock.advance(1)
    rep = rehearsal.report(env.db, rid)
    assert rep["status"] == "failed" and env.world.sheet_calls == 0 and env.world.slack_calls == 0
    assert any("no safe preview" in p for p in rep["problems"])


def test_a_failing_step_fails_the_rehearsal(env):
    from app.engine import StepError
    env.world.extract_error = StepError("ai.bad_output", "permanent", "The AI answer was not usable")
    rid = rehearsal.start(env.db, env.ids["workflow_id"], [payload("m1")], now=env.clock())
    drain(env)
    rep = rehearsal.report(env.db, rid)
    assert rep["status"] == "failed" and rep["headline"] == "The rehearsal found problems"
    assert not rehearsal.passed_for_current_version(env.db, env.ids["workflow_id"])


def test_a_pass_unlocks_activation_only_for_the_version_it_tested(env):
    wid = env.ids["workflow_id"]
    assert not rehearsal.passed_for_current_version(env.db, wid)
    rehearsal.start(env.db, wid, [payload("m1")], now=env.clock())
    drain(env)
    rehearsal.latest(env.db, wid)
    assert rehearsal.passed_for_current_version(env.db, wid)
    with env.db.begin() as c:               # a new version appears: the old pass no longer counts
        vid = c.execute(text("INSERT INTO workflow_versions(workflow_id, version, spec, spec_hash) "
                             "SELECT workflow_id, 2, spec, 'h2' FROM workflow_versions WHERE id=:v RETURNING id"), {"v": env.ids["version_id"]}).scalar()
        c.execute(text("UPDATE workflows SET current_version_id=:v WHERE id=:w"), {"v": vid, "w": wid})
    assert not rehearsal.passed_for_current_version(env.db, wid)


def test_rehearsal_does_not_use_up_the_real_email_id(env):
    rehearsal.start(env.db, env.ids["workflow_id"], [payload("m1")], now=env.clock())
    drain(env)
    assert env.engine.ingest(env.ids["workflow_id"], payload("m1")) is not None        # a real m1 still creates a live run


def test_no_events_gives_a_plain_error(env):
    with pytest.raises(rehearsal.RehearsalError) as e:
        rehearsal.start(env.db, env.ids["workflow_id"], now=env.clock())
    assert e.value.code == "rehearsal.no_events"


def test_uses_recent_real_events_and_ignores_rehearsal_copies(env):
    env.engine.ingest(env.ids["workflow_id"], payload("real1"))
    rehearsal.start(env.db, env.ids["workflow_id"], [payload("sample")], now=env.clock())
    got = [p["message"]["id"] for p in rehearsal.recent_payloads(env.db, env.ids["workflow_id"])]
    assert got == ["real1"]


def test_api_rehearse_and_report(env):
    app.dependency_overrides[get_db] = lambda: env.db
    try:
        c = TestClient(app)
        c.headers.update(login(env.db, env.ids["user_id"]))
        wid = env.ids["workflow_id"]
        assert c.get(f"/workflows/{wid}/rehearsal").status_code == 404
        assert c.post(f"/workflows/{wid}/rehearse").json()["detail"]["code"] == "rehearsal.no_events"
        r = c.post(f"/workflows/{wid}/rehearse", json={"payloads": [payload("m1")]})
        assert r.status_code == 202
        assert c.get(f"/workflows/{wid}/rehearsal").json()["status"] == "running"
        from datetime import datetime, timezone
        env.clock.t = datetime.now(timezone.utc)      # the API stamps real time
        drain(env)
        assert c.get(f"/workflows/{wid}/rehearsal").json()["status"] == "passed"
        assert c.post(f"/workflows/{uuid.uuid4()}/rehearse", json={"payloads": [payload("m1")]}).status_code == 404
    finally:
        app.dependency_overrides.clear()



def test_activation_needs_a_passed_rehearsal(env, monkeypatch):
    from datetime import datetime, timezone
    from app import routes_workflows as rw
    monkeypatch.setattr(rw, "_issues", lambda spec, creds: [])
    app.dependency_overrides[get_db] = lambda: env.db
    try:
        c = TestClient(app)
        c.headers.update(login(env.db, env.ids["user_id"]))
        wid = env.ids["workflow_id"]
        r = c.post(f"/workflows/{wid}/activate")
        assert r.status_code == 409 and r.json()["detail"]["code"] == "rehearsal.required"
        c.post(f"/workflows/{wid}/rehearse", json={"payloads": [payload("m1")]})
        env.clock.t = datetime.now(timezone.utc)
        drain(env)
        c.get(f"/workflows/{wid}/rehearsal")
        assert c.post(f"/workflows/{wid}/activate").status_code == 200
    finally:
        app.dependency_overrides.clear()
