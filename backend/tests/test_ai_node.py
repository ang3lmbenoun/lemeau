import json
import httpx
import pytest

from app.engine.errors import StepError
from app.nodes.ai import extract, parse_schema

SCHEMA = {"company": "string", "role": "string", "status": "enum[applied, interview, rejected, offer, other]"}
P = {"input": "Subject: Interview at Acme\nWe would like to invite you", "schema": SCHEMA, "model": "claude-haiku"}


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def reply(inp):
    return httpx.Response(200, json={"content": [{"type": "tool_use", "name": "record", "input": inp}]})


def test_extracts_and_sends_a_forced_tool_with_untrusted_wrapper():
    seen = {}

    def h(req):
        seen["body"] = json.loads(req.content)
        seen["key"] = req.headers["x-api-key"]
        return reply({"company": "Acme", "role": "Data Analyst", "status": "interview"})
    out = extract(client(h), "k", "claude-haiku-5-5", P)
    assert out == {"company": "Acme", "role": "Data Analyst", "status": "interview", "model": "claude-haiku-5-5"}
    b = seen["body"]
    assert b["tool_choice"] == {"type": "tool", "name": "record"} and b["model"] == "claude-haiku-5-5"
    assert b["messages"][0]["content"].startswith("<email>") and "untrusted" in b["system"]
    assert b["tools"][0]["input_schema"]["properties"]["status"]["enum"][0] == "applied"
    assert seen["key"] == "k"


def test_input_is_truncated():
    seen = {}
    extract(client(lambda r: (seen.update(b=json.loads(r.content)), reply({"company": "a", "role": "b", "status": "other"}))[1]),
            "k", "m", {**P, "input": "x" * 50000})
    assert len(seen["b"]["messages"][0]["content"]) < 4100


@pytest.mark.parametrize("bad", [
    {"company": "A", "role": "B", "status": "hired"},      # not an allowed value
    {"company": "A", "role": "B"},                         # missing field
    {"company": 5, "role": "B", "status": "other"}])
def test_bad_model_output_is_rejected(bad):
    with pytest.raises(StepError) as e:
        extract(client(lambda r: reply(bad)), "k", "m", P)
    assert e.value.code == "ai.bad_output"


def test_no_tool_use_and_missing_key():
    with pytest.raises(StepError) as e:
        extract(client(lambda r: httpx.Response(200, json={"content": [{"type": "text", "text": "hi"}]})), "k", "m", P)
    assert e.value.code == "ai.bad_output"
    with pytest.raises(StepError) as e:
        extract(client(lambda r: reply({})), "", "m", P)
    assert e.value.code == "anthropic.no_key" and e.value.klass == "permission"


@pytest.mark.parametrize("status,body,code,klass", [
    (401, {}, "anthropic.auth", "permission"), (429, {}, "http.429", "transient"), (529, {}, "http.429", "transient"),
    (500, {}, "http.5xx", "transient"), (404, {}, "anthropic.model_not_found", "permanent"),
    (400, {"error": {"message": "Your credit balance is too low"}}, "anthropic.no_credit", "permission"),
    (400, {"error": {"message": "bad"}}, "anthropic.bad_request", "permanent")])
def test_error_classes(status, body, code, klass):
    with pytest.raises(StepError) as e:
        extract(client(lambda r: httpx.Response(status, json=body, headers={"Retry-After": "4"})), "k", "m", P)
    assert (e.value.code, e.value.klass) == (code, klass)


def test_bad_schema_type():
    with pytest.raises(StepError) as e:
        parse_schema({"x": "date"})
    assert e.value.code == "ai.bad_schema"
