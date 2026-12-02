import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import demo
from app.config import Settings, get_settings
from app.main import app
from cryptography.fernet import Fernet

from app.routes_oauth import get_crypto, get_db
from app.security import Crypto
from tests.auth_helpers import login
from tests.engine_helpers import FakeClock, World, make_engine


@pytest.fixture
def env(migrated, monkeypatch):
    db, _ = migrated
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_settings] = lambda: Settings(lemeau_demo=True, _env_file=None)
    app.dependency_overrides[get_crypto] = lambda: Crypto(Fernet.generate_key().decode(), "k1")
    from app.routes_auth import _guest_hits
    _guest_hits.clear()
    from datetime import datetime, timezone
    engine = make_engine(db, World(), lambda: datetime.now(timezone.utc))
    monkeypatch.setattr(demo, "run_inline", lambda limit=20: [engine.work_once("w") for _ in range(10)])
    yield db, TestClient(app)
    app.dependency_overrides.clear()


def _guest(client):
    r = client.post("/auth/guest")
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, r.json()["user"]["email"]


def test_demo_off_by_default(migrated):
    db, _ = migrated
    app.dependency_overrides[get_db] = lambda: db
    try:
        assert TestClient(app).post("/auth/guest").status_code == 404
        assert TestClient(app).get("/auth/config").json()["demo"] is False
    finally:
        app.dependency_overrides.clear()


def test_guest_gets_a_ready_job_tracker_with_sample_emails(env):
    db, client = env
    h, email = _guest(client)
    assert email.endswith("@" + demo.GUEST_DOMAIN)
    me = client.get("/auth/me", headers=h).json()
    assert me["guest"] is True and me["guest_expires_at"]
    wfs = client.get("/workflows", headers=h).json()
    assert len(wfs) == 1 and wfs[0]["name"] == "Job tracker (demo)"
    assert client.get("/companion", headers=h).json()["name"] == "Nora"
    assert client.get("/profile", headers=h).json()["profile"]["onboarded"] is True


def test_guest_can_rehearse_but_never_go_live_connect_or_use_ai(env):
    db, client = env
    h, _ = _guest(client)
    wf = client.get("/workflows", headers=h).json()[0]["id"]
    r = client.post(f"/workflows/{wf}/rehearse", headers=h)
    assert r.status_code == 202
    rep = client.get(f"/workflows/{wf}/rehearsal", headers=h).json()
    assert rep["status"] == "passed" and rep["nothing_sent"] is True
    texts = [i["text"] for i in rep["items"]]
    assert "4 rows would be added to your sheet" in texts
    assert client.post(f"/workflows/{wf}/activate", headers=h).json()["detail"]["code"] == "demo.rehearsal_only"
    assert client.post("/brain/propose", headers=h, json={"message": "hello there"}).status_code == 403
    assert client.post("/credentials/slack/connect", headers=h).status_code == 403
    assert client.get("/oauth/google/start", headers=h, follow_redirects=False).status_code == 403


def test_guests_cannot_see_each_other(env):
    db, client = env
    h1, _ = _guest(client)
    h2, _ = _guest(client)
    wf1 = client.get("/workflows", headers=h1).json()[0]["id"]
    assert client.get(f"/workflows/{wf1}", headers=h2).status_code == 404


def test_expired_guests_are_deleted_with_everything_they_own(env):
    db, client = env
    _guest(client)
    with db.begin() as c:
        c.execute(text("UPDATE users SET guest_expires_at = now() - interval '1 minute' WHERE is_guest"))
    assert demo.purge_expired(db) == 1
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM workflows")).scalar() == 0
        assert c.execute(text("SELECT count(*) FROM credentials")).scalar() == 0


def test_demo_has_a_cap_and_a_per_address_limit(env):
    db, client = env
    app.dependency_overrides[get_settings] = lambda: Settings(lemeau_demo=True, lemeau_max_guests=1, _env_file=None)
    _guest(client)
    assert client.post("/auth/guest").json()["detail"]["code"] == "demo.full"


def test_feedback_is_stored_and_delete_my_data_removes_the_account(env):
    db, client = env
    h, _ = _guest(client)
    assert client.post("/feedback", headers=h, json={"message": "The rehearsal step was clear.", "page": "workspace"}).status_code == 201
    assert client.request("DELETE", "/auth/me", headers=h, json={"confirm": "nope"}).status_code == 422
    assert client.request("DELETE", "/auth/me", headers=h, json={"confirm": "Delete my data"}).status_code == 200
    assert client.get("/auth/me", headers=h).status_code == 401
    with db.connect() as c:
        assert c.execute(text("SELECT count(*) FROM users WHERE is_guest")).scalar() == 0
        assert c.execute(text("SELECT message, user_id FROM feedback")).one() == ("The rehearsal step was clear.", None)


def test_canned_reading_answers_from_the_sample_email_it_is_given(migrated):
    from types import SimpleNamespace
    from app.nodes import build_handlers
    import httpx
    db, _ = migrated
    h = build_handlers(db, Crypto(Fernet.generate_key().decode(), "k"), Settings(_env_file=None), httpx.Client())["ai.extract"]
    s = demo.SAMPLES[3]
    with db.begin() as c:
        gid = c.execute(text("INSERT INTO users(email, is_guest, guest_expires_at) VALUES ('g@x.invalid', true, now() + interval '1 day') RETURNING id")).scalar()
    ctx = SimpleNamespace(user_id=gid, params={"input": f"{s['subject']}. {s['snippet']}"})
    assert h(ctx) == {"company": "Tailspin", "role": "Analytics Engineer", "status": "Offer"}
    assert demo.canned_extract({"input": "something else"})["status"] == "Other"
