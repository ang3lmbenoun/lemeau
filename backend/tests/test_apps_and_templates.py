import itertools
import json

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import connections, templates as T
from app.engine.errors import StepError
from app.main import app
from app.nodes import IMPLEMENTED_NODES
from app.nodes.apps import airtable_upsert, discord_post, notion_create_page, telegram_send
from app.routes_oauth import get_crypto, get_db, get_http
from app.routes_workflows import _issues
from app.security import Crypto
from app.spec import WorkflowSpec
from tests.test_chat import PW

TG = "123456789:AAH-abcdefghijklmnopqrstuvwxyz012345"
DISCORD = "https://discord.com/api/webhooks/123456789012345678/abc-DEF_ghi"
NOTION = "ntn_abcdefghijklmnop1234"
AIRTABLE = "patABCDEFGH1234.abcdef0123456789"
SLACK = "xoxb-111-222-abc"


def client(responder):
    seen = []

    def handler(request):
        seen.append(request)
        return responder(request)
    return httpx.Client(transport=httpx.MockTransport(handler)), seen


def ok(**body):
    return lambda r: httpx.Response(200, json=body)


# ---- connecting by pasting a key ----------------------------------------------------------------------------------

class Fake:
    def __init__(self):
        self.requests, self.responder = [], ok()

    def handler(self, request):
        self.requests.append(request)
        return self.responder(request)


@pytest.fixture
def env(migrated):
    engine, _ = migrated
    fake, crypto = Fake(), Crypto(Fernet.generate_key().decode())
    app.dependency_overrides[get_db] = lambda: engine
    app.dependency_overrides[get_crypto] = lambda: crypto
    app.dependency_overrides[get_http] = lambda: httpx.Client(transport=httpx.MockTransport(fake.handler))
    c = TestClient(app)
    r = c.post("/auth/register", json={"email": "dana@bakery.io", "password": PW})
    yield c, fake, {"Authorization": f"Bearer {r.json()['token']}"}, engine, crypto
    app.dependency_overrides.clear()


def test_provider_list_needs_login_and_holds_no_secrets(env):
    c, _, h, _, _ = env
    assert TestClient(app).get("/connections/providers").status_code == 401
    r = c.get("/connections/providers", headers=h).json()["providers"]
    assert [p["id"] for p in r] == ["slack", "discord", "telegram", "notion", "airtable"]
    assert all(p["steps"] and p["fields"] for p in r)


@pytest.mark.parametrize("provider,values,reply,label", [
    ("slack", {"bot_token": SLACK}, {"ok": True, "team": "Acme", "user": "lemeau"}, "Acme (bot lemeau)"),
    ("discord", {"webhook_url": DISCORD}, {"name": "alerts", "channel_id": "1"}, "Discord · alerts"),
    ("telegram", {"bot_token": TG}, {"ok": True, "result": {"username": "lemeau_bot"}}, "Telegram · @lemeau_bot"),
    ("notion", {"token": NOTION}, {"bot": {"workspace_name": "Dana HQ"}}, "Notion · Dana HQ"),
    ("airtable", {"token": AIRTABLE}, {"id": "usrX"}, f"Airtable (key ending {AIRTABLE[-4:]})"),
])
def test_check_then_save_stores_the_key_encrypted_and_never_returns_it(env, provider, values, reply, label):
    c, fake, h, engine, crypto = env
    fake.responder = ok(**reply)
    r = c.post(f"/connections/{provider}/check", json={"values": values}, headers=h)
    assert r.json() == {"ok": True, "account_label": label}
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM credentials WHERE provider=:p"), {"p": provider}).scalar() == 0
    r = c.post(f"/connections/{provider}", json={"values": values}, headers=h)
    assert r.json() == {"ref": f"cred_{provider}_main", "account_label": label}
    secret = next(iter(values.values()))
    with engine.connect() as conn:
        row = conn.execute(text("SELECT secret_enc, status FROM credentials WHERE provider=:p"), {"p": provider}).first()
    assert secret.encode() not in bytes(row[0]) and row[1] == "healthy"
    assert crypto.decrypt(row[0]) == values
    assert secret not in json.dumps(c.get("/credentials", headers=h).json())


@pytest.mark.parametrize("provider,values,msg", [
    ("slack", {"bot_token": "nope"}, "xoxb-"),
    ("discord", {"webhook_url": "https://evil.example/api/webhooks/1/x"}, "Discord channel link"),
    ("telegram", {"bot_token": "abc"}, "Telegram bot key"),
    ("notion", {"token": "abc"}, "Notion key"),
    ("airtable", {"token": "abc"}, "personal access token"),
])
def test_a_malformed_key_is_refused_before_any_call_is_made(env, provider, values, msg):
    c, fake, h, _, _ = env
    r = c.post(f"/connections/{provider}/check", json={"values": values}, headers=h)
    assert r.status_code == 400 and msg in r.json()["detail"]["message"]
    assert fake.requests == []


def test_a_key_the_app_rejects_is_a_plain_error_and_the_key_is_not_echoed(env):
    c, fake, h, engine, _ = env
    fake.responder = lambda r: httpx.Response(401, json={"ok": False})
    r = c.post("/connections/telegram", json={"values": {"bot_token": TG}}, headers=h)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "telegram.auth"
    assert TG not in r.text
    with engine.connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM credentials")).scalar() == 0


def test_unknown_app_and_wrong_fields(env):
    c, _, h, _, _ = env
    assert c.post("/connections/myspace/check", json={"values": {"x": "y"}}, headers=h).status_code == 404
    assert c.post("/connections/notion/check", json={"values": {"token": NOTION, "extra": "1"}}, headers=h).status_code == 422
    r = c.post("/connections/notion/check", json={"values": {"token": " "}}, headers=h)
    assert r.status_code == 400


# ---- the four new Lems ------------------------------------------------------------------------------------------

def test_discord_post_blocks_mass_mentions_and_reads_retry_after():
    http, seen = client(ok(id="m1"))
    out = discord_post(http, {"webhook_url": DISCORD}, {"text": "hi @everyone"})
    body = json.loads(seen[0].content)
    assert out == {"action": "posted", "id": "m1"} and body["allowed_mentions"] == {"parse": []} and body["content"] == "hi @everyone"
    http, _ = client(lambda r: httpx.Response(429, json={"retry_after": 2.5}))
    with pytest.raises(StepError) as e:
        discord_post(http, {"webhook_url": DISCORD}, {"text": "x"})
    assert e.value.klass == "transient" and e.value.retry_after == 2.5
    http, _ = client(lambda r: httpx.Response(404, json={"message": "Unknown Webhook"}))
    with pytest.raises(StepError) as e:
        discord_post(http, {"webhook_url": DISCORD}, {"text": "x"})
    assert e.value.code == "discord.auth" and e.value.klass == "auth" and DISCORD not in e.value.message


def test_telegram_send_is_plain_text_and_explains_a_chat_it_cannot_reach():
    http, seen = client(ok(ok=True, result={"message_id": 7}))
    out = telegram_send(http, {"bot_token": TG}, {"chat_id": " 42 ", "text": "<b>hi</b>"})
    body = json.loads(seen[0].content)
    assert out["message_id"] == 7 and body == {"chat_id": "42", "text": "<b>hi</b>", "disable_web_page_preview": True}
    http, _ = client(lambda r: httpx.Response(400, json={"ok": False, "description": "Bad Request: chat not found"}))
    with pytest.raises(StepError) as e:
        telegram_send(http, {"bot_token": TG}, {"chat_id": "1", "text": "x"})
    assert e.value.code == "telegram.chat_not_found" and TG not in e.value.message


def notion_http(*, has_key_col=True, existing=False, create_status=200):
    props = {"Name": {"type": "title"}, "Unit": {"type": "rich_text"}, "Cost": {"type": "number"}}
    if has_key_col:
        props["Lemeau key"] = {"type": "rich_text"}

    def responder(r):
        if r.method == "GET":
            return httpx.Response(200, json={"properties": props})
        if r.url.path.endswith("/query"):
            return httpx.Response(200, json={"results": [{"id": "old"}] if existing else []})
        return httpx.Response(create_status, json={"id": "new"})
    return client(responder)


def test_notion_creates_a_page_with_a_key_and_typed_columns():
    http, seen = notion_http()
    out = notion_create_page(http, NOTION, {"database_id": "https://www.notion.so/Requests-0123456789abcdef0123456789abcdef?v=1",
                                            "title": "Sink", "fields": {"Unit": "4B", "Cost": "12.5"}}, "key-1")
    assert out == {"action": "created", "id": "new"}
    sent = json.loads(seen[-1].content)
    assert sent["parent"] == {"database_id": "0123456789abcdef0123456789abcdef"}
    assert sent["properties"]["Cost"] == {"number": 12.5}
    assert sent["properties"]["Lemeau key"]["rich_text"][0]["text"]["content"] == "key-1"
    assert seen[-1].headers["Notion-Version"] and seen[-1].headers["Authorization"] == f"Bearer {NOTION}"


def test_notion_does_not_add_a_second_page_for_the_same_key():
    http, seen = notion_http(existing=True)
    out = notion_create_page(http, NOTION, {"database_id": "0123456789abcdef0123456789abcdef", "title": "x"}, "key-1")
    assert out == {"action": "already_created", "id": "old"} and not any(r.url.path.endswith("/pages") for r in seen)


def test_notion_names_the_missing_column_and_the_ones_that_exist():
    http, _ = notion_http()
    with pytest.raises(StepError) as e:
        notion_create_page(http, NOTION, {"database_id": "0123456789abcdef0123456789abcdef", "title": "x", "fields": {"Urgency": "high"}}, None)
    assert e.value.code == "notion.bad_property" and "Urgency" in e.value.message and "Unit" in e.value.message


def test_notion_unshared_database_says_how_to_share_it():
    http, _ = client(lambda r: httpx.Response(404, json={"code": "object_not_found"}))
    with pytest.raises(StepError) as e:
        notion_create_page(http, NOTION, {"database_id": "0123456789abcdef0123456789abcdef", "title": "x"}, None)
    assert e.value.code == "notion.not_shared" and "Connections" in e.value.message
    with pytest.raises(StepError) as e:
        notion_create_page(http, NOTION, {"database_id": "not a link", "title": "x"}, None)
    assert e.value.code == "notion.bad_id"


def test_airtable_upsert_merges_on_the_key_field_so_a_retry_cannot_duplicate():
    http, seen = client(ok(records=[{"id": "rec1"}], createdRecords=["rec1"], updatedRecords=[]))
    out = airtable_upsert(http, AIRTABLE, {"base_id": "https://airtable.com/appABCDEFGHIJKLMN/tblXYZ", "table": "Leads & more",
                                           "key_field": "Message ID", "key": "m-1", "fields": {"Name": "Rosa"}})
    assert out == {"action": "created", "id": "rec1"}
    body = json.loads(seen[0].content)
    assert seen[0].method == "PATCH" and "/appABCDEFGHIJKLMN/Leads%20%26%20more" in str(seen[0].url)
    assert body["performUpsert"] == {"fieldsToMergeOn": ["Message ID"]}
    assert body["records"][0]["fields"] == {"Name": "Rosa", "Message ID": "m-1"}
    http, _ = client(ok(records=[{"id": "rec1"}], createdRecords=[], updatedRecords=["rec1"]))
    assert airtable_upsert(http, AIRTABLE, {"base_id": "appABCDEFGHIJKLMN", "table": "t", "key_field": "k", "key": "1", "fields": {}})["action"] == "updated"


def test_airtable_errors_are_plain():
    for status, code in [(401, "airtable.auth"), (404, "airtable.not_shared"), (422, "airtable.bad_field")]:
        http, _ = client(lambda r, s=status: httpx.Response(s, json={"error": {"type": "UNKNOWN_FIELD_NAME", "message": "Unknown field name: Foo"}}))
        with pytest.raises(StepError) as e:
            airtable_upsert(http, AIRTABLE, {"base_id": "appABCDEFGHIJKLMN", "table": "t", "key_field": "k", "key": "1", "fields": {}})
        assert e.value.code == code


# ---- templates ---------------------------------------------------------------------------------------------------

ALL_HEALTHY = {ref: {"provider": p, "status": "healthy"} for p, ref in T.CRED.items()}
ANSWERS = {"spreadsheet_id": "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789/edit",
           "base_id": "appABCDEFGHIJKLMN", "table": "Things", "database_id": "0123456789abcdef0123456789abcdef",
           "channel": "#alerts", "chat_id": "42"}


@pytest.mark.parametrize("tid,sink,notify", [
    (t["id"], s, n) for t in T.TEMPLATES
    for s, n in itertools.product(T.SINKS if t.get("sink", True) else ("sheets",), T.NOTIFIES if t.get("sink", True) else ("slack", "discord", "telegram"))])
def test_every_template_builds_a_workflow_the_validator_accepts(tid, sink, notify):
    spec = T.build_spec(tid, {**ANSWERS, "sink": sink, "notify": notify}, ALL_HEALTHY)
    wf = WorkflowSpec.model_validate(spec)
    issues = [i for i in _issues(wf, ALL_HEALTHY) if i["severity"] == "error"]
    assert issues == []
    assert {s.type for s in wf.steps} | {wf.trigger.type} <= IMPLEMENTED_NODES
    ids = [wf.trigger.id] + [s.id for s in wf.steps]
    assert [(e.from_, e.to) for e in wf.edges] == list(zip(ids, ids[1:]))
    assert "<ASK" not in json.dumps(spec)


def test_the_property_sheet_matches_the_headers_you_make_by_hand():
    t = T.BY_ID["property-requests"]
    assert T.headers_for(t) == ["sender", "unit", "problem", "urgency", "message_id"]
    spec = T.build_spec("property-requests", {**ANSWERS, "sink": "sheets", "notify": "slack"}, ALL_HEALTHY)
    row = next(s for s in spec["steps"] if s["id"] == "save_row")["params"]
    assert row["range"] == "Requests!A:E" and row["key_column"] == "E" and row["spreadsheet_id"] == "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"
    assert row["values"] == ["{{ trigger.message.sender }}", "{{ extract_details.unit }}", "{{ extract_details.problem }}",
                             "{{ extract_details.urgency }}", "{{ trigger.message.id }}"]


def test_every_extracted_field_is_something_the_extract_step_returns():
    for t in T.TEMPLATES:
        for c in t.get("columns", []):
            if "extract_details." in c["value"]:
                assert c["value"].split("extract_details.")[1].split(" ")[0] in t["schema"], (t["id"], c)
        assert set(t.get("schema", {})) == set(t.get("defaults", {})), t["id"]
        assert T.samples(t), t["id"]


def test_a_blank_answer_becomes_a_question_for_the_workspace_and_stays_a_warning():
    spec = T.build_spec("lead-capture", {"sink": "airtable", "notify": "telegram"}, ALL_HEALTHY)
    flat = json.dumps(spec)
    assert flat.count("<ASK:") == 2
    wf = WorkflowSpec.model_validate(spec)
    assert [i for i in _issues(wf, ALL_HEALTHY) if i["severity"] == "error"] == []


def test_a_missing_connection_says_which_one():
    only_google = {"cred_google_main": {"provider": "google", "status": "healthy"}}
    with pytest.raises(T.TemplateError) as e:
        T.build_spec("property-requests", {"sink": "sheets", "notify": "discord"}, only_google)
    assert e.value.code == "template.needs_connections" and e.value.extra["missing"] == ["discord"]
    sick = {**ALL_HEALTHY, "cred_slack_main": {"provider": "slack", "status": "needs_reconnect"}}
    with pytest.raises(T.TemplateError) as e:
        T.build_spec("property-requests", {"sink": "sheets", "notify": "slack"}, sick)
    assert e.value.extra["missing"] == ["slack"]


def test_bad_choices_are_refused():
    for bad in ({"sink": "excel"}, {"notify": "fax"}):
        with pytest.raises(T.TemplateError):
            T.build_spec("property-requests", bad, ALL_HEALTHY)
    with pytest.raises(T.TemplateError):
        T.build_spec("urgent-alert", {"notify": "none"}, ALL_HEALTHY)
    with pytest.raises(T.TemplateError):
        T.build_spec("nope", {}, ALL_HEALTHY)


def test_the_brain_still_finds_a_template_for_a_similar_sentence():
    assert [t["id"] for t in T.retrieve("a tenant reported a leak in my unit")][:1] == ["property-requests"]
    assert T.samples_for("tenant maintenance request")[0]["id"] == "sample-p1"
    assert "SIMILAR REQUESTS" in T.hints("track my job applications")


def test_build_endpoint_creates_the_workflow_and_names_a_missing_app(env):
    c, fake, h, engine, crypto = env
    r = c.post("/brain/templates/property-requests/build", json={"answers": {"sink": "sheets", "notify": "discord"}}, headers=h)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "template.needs_connections"
    uid = engine.connect().execute(text("SELECT id FROM users WHERE email='dana@bakery.io'")).scalar()
    for provider in ("google", "discord"):
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO credentials(user_id, provider, ref, account_label, scopes, secret_enc, key_id, status) "
                              "VALUES (:u, :p, :r, 'x', CAST('{}' AS text[]), :b, 'k', 'healthy')"),
                         {"u": uid, "p": provider, "r": f"cred_{provider}_main", "b": crypto.encrypt({"x": "y"})})
    r = c.post("/brain/templates/property-requests/build", json={"answers": {"sink": "sheets", "notify": "discord", "spreadsheet_id": ANSWERS["spreadsheet_id"]}}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "draft"
    listed = c.get("/brain/templates", headers=h).json()
    assert {t["id"] for t in listed["templates"]} >= {"property-requests", "lead-capture", "customer-feedback"}
    assert listed["sinks"] == ["sheets", "airtable", "notion"] and "channel" in {q["key"] for q in listed["details"]["slack"]}
