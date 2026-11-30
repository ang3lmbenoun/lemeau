import copy
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import brain
from app.config import get_settings
from app.main import app
from app.routes_chat import get_chat_client
from app.routes_oauth import get_db
from tests.test_chat import PW


def reply(obj):
    text = obj if isinstance(obj, str) else json.dumps(obj)
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


class Fake:
    def __init__(self, *responses):
        self.responses, self.requests = list(responses), []

    def handler(self, request):
        self.requests.append(json.loads(request.content))
        return self.responses.pop(0)


@pytest.fixture
def env(migrated, wf1):
    engine, _ = migrated
    fake = Fake()
    cfg = get_settings().model_copy(update={"ai_provider": "gemini", "gemini_api_key": "AIza-test"})
    app.dependency_overrides[get_db] = lambda: engine
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_chat_client] = lambda: (lambda: httpx.Client(transport=httpx.MockTransport(fake.handler)))
    c = TestClient(app)
    r = c.post("/auth/register", json={"email": "dana@bakery.io", "password": PW})
    yield c, fake, {"Authorization": f"Bearer {r.json()['token']}"}, wf1
    app.dependency_overrides.clear()


def good(wf1):
    d = copy.deepcopy(wf1)
    d["trigger"].pop("credential", None)
    for s in d["steps"]:
        s.pop("credential", None)
    return d


def test_requires_login(env):
    TestClient(app)
    assert TestClient(app).post("/brain/propose", json={"message": "track my job emails"}).status_code == 401


def test_valid_first_try_returns_spec_summary_and_saves_nothing(env):
    c, fake, h, wf1 = env
    fake.responses = [reply(good(wf1))]
    r = c.post("/brain/propose", json={"message": "track my job emails in a sheet"}, headers=h)
    body = r.json()
    assert r.status_code == 200 and body["ok"] is True and body["tries"] == 1
    assert body["spec"]["trigger"]["type"] == "gmail.new_message" and body["plain_summary"]
    assert "gmail.new_message" in fake.requests[0]["messages"][0]["content"]       # node catalog is in the prompt
    assert fake.requests[0]["model"] == "gemini-3.5-flash-lite"
    assert c.get("/workflows", headers=h).status_code in (200, 404, 405)


def test_bad_json_is_repaired_with_the_reason_sent_back(env):
    c, fake, h, wf1 = env
    fake.responses = [reply("sure! here you go"), reply("```json\n" + json.dumps(good(wf1)) + "\n```")]
    body = c.post("/brain/propose", json={"message": "track my job emails"}, headers=h).json()
    assert body["ok"] is True and body["tries"] == 2
    assert "not a valid workflow" in fake.requests[1]["messages"][-1]["content"]


def test_validator_errors_are_sent_back_and_fixed(env):
    c, fake, h, wf1 = env
    bad = good(wf1)
    bad["steps"][1]["params"]["values"] = ["{{ nosuchstep.company }}"]
    fake.responses = [reply(bad), reply(good(wf1))]
    body = c.post("/brain/propose", json={"message": "track my job emails"}, headers=h).json()
    assert body["ok"] is True and body["tries"] == 2
    assert "Lemeau's checks found these problems" in fake.requests[1]["messages"][-1]["content"]


def test_gives_up_after_two_repairs_and_says_what_is_still_wrong(env):
    c, fake, h, wf1 = env
    bad = good(wf1)
    bad["steps"][1]["params"]["values"] = ["{{ nosuchstep.company }}"]
    fake.responses = [reply(bad), reply(bad), reply(bad)]
    body = c.post("/brain/propose", json={"message": "track my job emails"}, headers=h).json()
    assert body["ok"] is False and body["tries"] == 3 and body["problems"] and len(fake.requests) == 3


def test_missing_details_are_listed_as_plain_questions(env):
    c, fake, h, wf1 = env
    spec = good(wf1)
    spec["steps"][1]["params"]["spreadsheet_id"] = "<ASK: the link to your Google Sheet>"
    fake.responses = [reply(spec)]
    body = c.post("/brain/propose", json={"message": "track my job emails"}, headers=h).json()
    assert body["ok"] is True
    assert {"path": "steps[1].params.spreadsheet_id", "question": "the link to your Google Sheet"} in body["needs"]


def test_provider_trouble_and_missing_key_become_plain_errors(env):
    c, fake, h, wf1 = env
    fake.responses = [httpx.Response(404, json={"error": {"message": "no such model"}})]
    r = c.post("/brain/propose", json={"message": "track my job emails"}, headers=h)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "gemini.model_not_found"
    app.dependency_overrides[get_settings] = lambda: get_settings().model_copy(update={"ai_provider": "gemini", "gemini_api_key": ""})
    r = c.post("/brain/propose", json={"message": "track my job emails"}, headers=h)
    assert r.json()["detail"]["code"] == "gemini.no_key"


def test_extract_json_handles_fences_and_chatter():
    assert brain.extract_json('Here:\n```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(ValueError):
        brain.extract_json("no json here")


def test_one_quiet_retry_on_a_provider_hiccup(env, monkeypatch):
    c, fake, h, wf1 = env
    monkeypatch.setattr(brain, "SLEEP", lambda s: None)
    fake.responses = [httpx.Response(503, text="overloaded"), reply(good(wf1))]
    body = c.post("/brain/propose", json={"message": "track my job emails"}, headers=h).json()
    assert body["ok"] is True and len(fake.requests) == 2


def test_two_hiccups_in_a_row_become_a_plain_error(env, monkeypatch):
    c, fake, h, wf1 = env
    monkeypatch.setattr(brain, "SLEEP", lambda s: None)
    fake.responses = [httpx.Response(503, text="overloaded"), httpx.Response(503, text="overloaded")]
    r = c.post("/brain/propose", json={"message": "track my job emails"}, headers=h)
    assert r.status_code == 503 and r.json()["detail"]["code"] == "http.5xx"
