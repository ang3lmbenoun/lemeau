import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from cryptography.fernet import Fernet

from app.routes_oauth import get_crypto, get_db
from app.security import Crypto
from tests.auth_helpers import login
from tests.engine_helpers import seed

PATHS = [("get", "/workflows"), ("get", "/runs"), ("get", "/nodes"), ("get", "/credentials"), ("post", "/credentials/slack/connect"),
         ("get", f"/workflows/{uuid.uuid4()}"), ("post", f"/workflows/{uuid.uuid4()}/rehearse"), ("post", f"/workflows/{uuid.uuid4()}/activate"),
         ("post", f"/workflows/{uuid.uuid4()}/pause"), ("get", f"/runs/{uuid.uuid4()}"), ("get", "/oauth/google/start")]


@pytest.fixture
def env(migrated, wf1):
    engine, _ = migrated
    app.dependency_overrides[get_db] = lambda: engine
    app.dependency_overrides[get_crypto] = lambda: Crypto(Fernet.generate_key().decode())
    yield TestClient(app), engine, wf1
    app.dependency_overrides.clear()


def test_every_data_endpoint_needs_a_signed_in_person(env):
    c, _, _ = env
    for method, path in PATHS:
        r = getattr(c, method)(path)
        assert r.status_code == 401, (method, path, r.status_code)


def test_someone_else_cannot_see_or_change_my_workflow(env):
    c, engine, wf1 = env
    ids = seed(engine, wf1, status="active")
    with engine.begin() as conn:
        other = conn.execute(text("INSERT INTO users(email) VALUES ('other@example.com') RETURNING id")).scalar()
    mine, theirs = login(engine, ids["user_id"]), login(engine, other)
    wid = ids["workflow_id"]
    assert c.get(f"/workflows/{wid}", headers=mine).status_code == 200
    assert c.get(f"/workflows/{wid}", headers=theirs).status_code == 404
    assert c.get("/workflows", headers=theirs).json() == []
    assert [w["id"] for w in c.get("/workflows", headers=mine).json()] == [str(wid)]
    assert c.post(f"/workflows/{wid}/pause", headers=theirs).status_code == 404
    assert c.post(f"/workflows/{wid}/rehearse", headers=theirs).status_code == 404
    assert c.put(f"/workflows/{wid}", json=wf1, headers=theirs).status_code in (404, 422)
    assert c.get("/runs", headers=theirs).json() == []
    assert c.get("/credentials", headers=theirs).json() == []
    assert len(c.get("/credentials", headers=mine).json()) >= 1
