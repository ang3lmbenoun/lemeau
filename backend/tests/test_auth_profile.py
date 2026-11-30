import pytest
from fastapi.testclient import TestClient

from app.auth import throttle
from app.config import get_settings
from app.main import app
from app.routes_oauth import get_db

PW = "correct horse battery"


@pytest.fixture
def client(migrated):
    engine, _ = migrated
    app.dependency_overrides[get_db] = lambda: engine
    throttle.clear()
    yield TestClient(app), engine
    app.dependency_overrides.clear()


def register(c, email="dana@bakery.io", pw=PW):
    return c.post("/auth/register", json={"email": email, "password": pw})


def bearer(r):
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_register_login_me_logout(client):
    c, _ = client
    r = register(c)
    assert r.status_code == 200 and r.json()["user"]["email"] == "dana@bakery.io"
    assert c.get("/auth/me").json()["email"] == "dana@bakery.io"          # cookie from register works
    assert c.post("/auth/logout").json() == {"ok": True}
    assert c.get("/auth/me", headers=bearer(r)).status_code == 401        # session is really gone


def test_requires_login(client):
    c, _ = client
    for path in ("/auth/me", "/profile", "/companion"):
        assert c.get(path).status_code == 401
    assert c.put("/companion", json={}).status_code == 401


def test_register_rules(client):
    c, _ = client
    assert register(c, pw="short").status_code == 422
    assert register(c, email="not-an-email").status_code == 422
    assert register(c, email="Dana@Bakery.io").status_code == 200
    assert register(c, email="dana@bakery.io").status_code == 409        # case-insensitive duplicate


def test_signup_can_be_closed(client):
    c, _ = client
    settings = get_settings()
    app.dependency_overrides[get_settings] = lambda: settings.model_copy(update={"lemeau_allow_signup": False})
    try:
        assert register(c).status_code == 403
    finally:
        app.dependency_overrides.pop(get_settings)


def test_login_wrong_password_and_unknown_email_look_the_same(client):
    c, _ = client
    register(c)
    a = c.post("/auth/login", json={"email": "dana@bakery.io", "password": "wrong wrong wrong"})
    b = c.post("/auth/login", json={"email": "nobody@x.io", "password": "wrong wrong wrong"})
    assert a.status_code == b.status_code == 401 and a.json() == b.json()


def test_login_locks_after_five_failures(client):
    c, _ = client
    register(c)
    for _ in range(5):
        assert c.post("/auth/login", json={"email": "dana@bakery.io", "password": "nope nope nope"}).status_code == 401
    r = c.post("/auth/login", json={"email": "dana@bakery.io", "password": PW})
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


def test_owner_row_from_google_connect_can_be_claimed(client):
    from app.google_oauth import ensure_owner
    c, engine = client
    uid = ensure_owner(engine, "angel@x.io")             # exists with no password, as after the Google connect
    r = register(c, email="angel@x.io")
    assert r.status_code == 200 and r.json()["user"]["id"] == str(uid)
    assert register(c, email="angel@x.io").status_code == 409


def test_profile_defaults_then_patch_merges(client):
    c, _ = client
    h = bearer(register(c))
    p = c.get("/profile", headers=h).json()
    assert p["version"] == 0 and p["tech_level_effective"] == "novice" and p["profile"]["send_policy"] == "ask_always"
    r = c.patch("/profile", headers=h, json={"preferred_name": "Dana", "work_summary": "I run a bakery\nwith two employees",
                                             "scenario_answer": "a", "known_terms": ["Spreadsheet", "spreadsheet ", "API"]}).json()
    assert r["profile"]["preferred_name"] == "Dana"
    assert r["profile"]["work_summary"] == "I run a bakery with two employees"      # newline removed
    assert r["tech_level_declared"] == "novice" and r["known_terms"] == ["spreadsheet", "api"] and r["version"] == 1
    r = c.patch("/profile", headers=h, json={"tools": ["gmail"], "explain_depth": "full"}).json()
    assert r["profile"]["preferred_name"] == "Dana" and r["profile"]["tools"] == ["gmail"] and r["version"] == 2


def test_profile_rejects_bad_input(client):
    c, _ = client
    h = bearer(register(c))
    assert c.patch("/profile", headers=h, json={"send_policy": "always_send"}).status_code == 422
    assert c.patch("/profile", headers=h, json={"is_admin": True}).status_code == 422
    assert c.patch("/profile", headers=h, json={"work_summary": "x" * 501}).status_code == 422


def test_scenario_answers_map_to_levels(client):
    c, _ = client
    h = bearer(register(c))
    for ans, level in (("a", "novice"), ("b", "comfortable"), ("c", "technical")):
        assert c.patch("/profile", headers=h, json={"scenario_answer": ans}).json()["tech_level_declared"] == level


def test_observed_level_wins_over_declared(client):
    from app.profile import effective_level
    assert effective_level("novice", "technical") == "technical"
    assert effective_level("comfortable", None) == "comfortable"
    assert effective_level(None, None) == "novice"


def test_companion_create_update_and_validation(client):
    c, _ = client
    h = bearer(register(c))
    assert c.get("/companion", headers=h).status_code == 404
    body = {"name": "  Ava ", "tone": "bestie", "tone_notes": "never use exclamation marks", "avatar": {"portrait": "ava_01", "accent": "#7c5cff"}}
    r = c.put("/companion", headers=h, json=body).json()
    assert r["name"] == "Ava" and r["avatar"] == {"portrait": "ava_01", "accent": "#7c5cff"}
    c.put("/companion", headers=h, json={**body, "name": "Mira", "tone": "direct"})
    got = c.get("/companion", headers=h).json()
    assert got["name"] == "Mira" and got["tone"] == "direct"
    for bad in ({**body, "name": ""}, {**body, "name": "x" * 25}, {**body, "tone": "sarcastic"},
                {**body, "tone_notes": "x" * 301}, {**body, "avatar": {"portrait": "../etc/passwd"}},
                {**body, "avatar": {"portrait": "ava_01", "accent": "red"}}):
        assert c.put("/companion", headers=h, json=bad).status_code == 422


def test_users_cannot_see_each_other(client):
    c, _ = client
    a = bearer(register(c, email="a@x.io"))
    b = bearer(register(c, email="b@x.io"))
    c.patch("/profile", headers=a, json={"preferred_name": "Alice"})
    c.put("/companion", headers=a, json={"name": "Ava", "tone": "bestie", "avatar": {"portrait": "ava_01"}})
    assert c.get("/profile", headers=b).json()["profile"]["preferred_name"] is None
    assert c.get("/companion", headers=b).status_code == 404


def test_onboarded_flag_defaults_false_and_sticks(client):
    c, _ = client
    h = bearer(register(c))
    assert c.get("/profile", headers=h).json()["profile"]["onboarded"] is False
    r = c.patch("/profile", headers=h, json={"onboarded": True}).json()
    assert r["profile"]["onboarded"] is True
    r = c.patch("/profile", headers=h, json={"preferred_name": "Dana"}).json()      # other patches keep it
    assert r["profile"]["onboarded"] is True and r["profile"]["preferred_name"] == "Dana"


def test_profile_survives_logout_and_new_login(client):
    c, _ = client
    r = register(c)
    c.patch("/profile", headers=bearer(r), json={"preferred_name": "Dana", "scenario_answer": "a"})
    c.post("/auth/logout")
    c.cookies.clear()
    r2 = c.post("/auth/login", json={"email": "dana@bakery.io", "password": PW})
    p = c.get("/profile", headers=bearer(r2)).json()
    assert p["profile"]["preferred_name"] == "Dana" and p["tech_level_declared"] == "novice"


def test_migration_downgrade_and_upgrade(migrated):
    from alembic import command
    engine, cfg = migrated
    command.downgrade(cfg, "0003")
    command.upgrade(cfg, "head")
