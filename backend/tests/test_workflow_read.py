import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routes_oauth import get_db
from tests.auth_helpers import login
from tests.engine_helpers import seed


@pytest.fixture
def client(migrated, wf1):
    engine, _ = migrated
    app.dependency_overrides[get_db] = lambda: engine
    yield TestClient(app), engine, wf1
    app.dependency_overrides.clear()


def test_get_workflow_returns_spec_and_summary(client):
    c, engine, wf1 = client
    ids = seed(engine, wf1)
    r = c.get(f"/workflows/{ids['workflow_id']}", headers=login(engine, ids["user_id"]))
    assert r.status_code == 200
    body = r.json()
    assert body["spec"]["trigger"]["type"] == "gmail.new_message" and len(body["spec"]["steps"]) >= 2


def test_get_workflow_unknown_is_404(client):
    c, engine, wf1 = client
    ids = seed(engine, wf1)
    assert c.get(f"/workflows/{uuid.uuid4()}", headers=login(engine, ids["user_id"])).status_code == 404


def test_node_catalog_lists_types_with_built_flag(client):
    c, engine, wf1 = client
    ids = seed(engine, wf1)
    nodes = {n["type"]: n for n in c.get("/nodes", headers=login(engine, ids["user_id"])).json()}
    assert nodes["gmail.new_message"]["kind"] == "trigger" and nodes["gmail.new_message"]["built"] is True
    assert nodes["postgres.query"]["built"] is False
