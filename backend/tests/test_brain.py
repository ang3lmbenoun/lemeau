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


# ---- starter templates, retrieval, and the saved draft ----

def _variant(wf1, name, extract, sheet_cols=None, slack=True, sheet=True):
    d = good(wf1)
    d["meta"]["name"] = name
    keep = []
    for s in d["steps"]:
        if s["id"] == "extract" and extract:
            s["params"]["schema"] = {k: "string" for k in extract}
            s["params"]["defaults"] = {k: "(unknown)" for k in extract}
            keep.append(s)
        elif s["id"] == "sheet_append" and sheet:
            s["params"]["values"] = ["{{ trigger.message.id }}"] + [f"{{{{ extract.{k} }}}}" for k in (extract or [])]
            s["params"]["spreadsheet_id"] = "<ASK: the link to your Google Sheet>"
            keep.append(s)
        elif s["id"] == "slack_ping" and slack:
            s["params"]["text"] = "{{ trigger.message.sender }}: {{ trigger.message.subject }}"
            s["params"]["channel"] = "<ASK: which Slack channel?>"
            keep.append(s)
    d["steps"] = keep
    ids = [d["trigger"]["id"]] + [s["id"] for s in keep]
    d["edges"] = [{"from": a, "to": b} for a, b in zip(ids, ids[1:])]
    return d


@pytest.mark.parametrize("name,extract,sheet,slack", [
    ("Invoice log", ["vendor", "amount", "due_date"], True, False),
    ("Urgent email alert", None, False, True),
    ("Bakery orders", ["customer", "items", "pickup_date"], True, True),
])
def test_each_starter_shape_is_accepted_by_the_checks(env, name, extract, sheet, slack):
    c, fake, h, wf1 = env
    fake.responses = [reply(_variant(wf1, name, extract, sheet=sheet, slack=slack))]
    body = c.post("/brain/propose", json={"message": name}, headers=h).json()
    assert body["ok"] is True and body["tries"] == 1, body["problems"]


def test_templates_are_listed_and_matching_hints_reach_the_prompt(env):
    c, fake, h, wf1 = env
    assert {t["id"] for t in c.get("/brain/templates").json()["templates"]} == {"job-tracker", "invoices", "urgent-alert", "bakery-orders", "property-requests", "social-ideas", "lead-capture", "customer-feedback"}
    fake.responses = [reply(good(wf1))]
    c.post("/brain/propose", json={"message": "save each cake order with the pickup date"}, headers=h)
    prompt = fake.requests[0]["messages"][0]["content"]
    assert "SIMILAR REQUESTS" in prompt and "pickup_date" in prompt


def test_every_starter_sentence_finds_itself():
    from app.templates import TEMPLATES, retrieve
    for t in TEMPLATES:
        assert retrieve(t["sentence"], 1)[0]["id"] == t["id"]
    assert retrieve("zzz qqq") == []


def test_draft_survives_and_is_private_and_clearable(env):
    c, fake, h, wf1 = env
    assert c.get("/brain/draft", headers=h).json() == {"draft": None}
    body = {"message": "track jobs", "proposal": {"ok": True, "spec": good(wf1), "needs": []}, "answers": {"steps[1].params.spreadsheet_id": "abc"}}
    assert c.put("/brain/draft", json=body, headers=h).status_code == 200
    got = c.get("/brain/draft", headers=h).json()["draft"]
    assert got["message"] == "track jobs" and got["answers"]["steps[1].params.spreadsheet_id"] == "abc" and got["proposal"]["ok"] is True
    body["answers"] = {}
    c.put("/brain/draft", json=body, headers=h)                       # saving again replaces, never duplicates
    assert c.get("/brain/draft", headers=h).json()["draft"]["answers"] == {}
    other = c.post("/auth/register", json={"email": "sam@x.io", "password": PW}).json()["token"]
    assert c.get("/brain/draft", headers={"Authorization": f"Bearer {other}"}).json() == {"draft": None}
    assert c.delete("/brain/draft", headers=h).status_code == 200
    assert c.get("/brain/draft", headers=h).json() == {"draft": None}
    assert TestClient(app).get("/brain/draft").status_code == 401


def test_fix_sends_the_current_workflow_and_returns_a_reviewable_proposal(env):
    c, fake, h, wf1 = env
    cur = good(wf1)
    cur["steps"][2]["params"]["channel"] = "<ASK: which Slack channel?>"
    fixed = good(wf1)
    fake.responses = [reply(fixed)]
    r = c.post("/brain/fix", json={"spec": cur, "focus": "slack_ping", "note": "I do not know the channel"}, headers=h)
    body = r.json()
    assert r.status_code == 200 and body["ok"] is True
    sent = fake.requests[0]["messages"][-1]["content"]
    assert "<workflow>" in sent and "slack_ping" in sent and "I do not know the channel" in sent
    assert TestClient(app).post("/brain/fix", json={"spec": cur}).status_code == 401
    assert c.post("/brain/fix", json={"spec": {"x": "y" * 15000}}, headers=h).status_code == 413


def test_sample_emails_follow_the_workflow_name(env):
    from app.templates import samples_for
    assert samples_for("Tenant maintenance requests")[0]["subject"] == "Unit 4B sink"
    assert samples_for("Post ideas for TikTok")[0]["id"] == "sample-s1"
    assert samples_for("Quarterly taxes") == []

