import json
import httpx
import pytest

from app.engine.errors import StepError
from app.nodes.sheets import upsert_row

P = {"spreadsheet_id": "S1", "range": "Tracker!A:D", "key_column": "D", "key": "m1",
     "values": ["2026-11-29", "a@x.com", "Hi", "m1"]}


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_appends_when_key_missing_and_uses_raw():
    seen = []

    def h(req):
        seen.append(req)
        if req.method == "GET":
            return httpx.Response(200, json={"values": [["Message ID"], ["other"]]})
        return httpx.Response(200, json={"updates": {"updatedRange": "Tracker!A3:D3"}})

    out = upsert_row(client(h), "tok", P)
    assert out == {"action": "appended", "row": 3}
    assert seen[1].method == "POST" and seen[1].url.params["valueInputOption"] == "RAW"
    assert seen[1].headers["authorization"] == "Bearer tok"


def test_updates_in_place_when_key_exists():
    seen = []

    def h(req):
        seen.append(req)
        if req.method == "GET":
            return httpx.Response(200, json={"values": [["Message ID"], ["m1"]]})
        return httpx.Response(200, json={})

    out = upsert_row(client(h), "tok", P)
    assert out == {"action": "updated", "row": 2}
    assert seen[1].method == "PUT" and "A2%3AD2" in str(seen[1].url)
    assert json.loads(seen[1].content)["values"] == [P["values"]]


def test_key_mismatch_and_bad_range_are_permanent():
    with pytest.raises(StepError) as e:
        upsert_row(client(lambda r: httpx.Response(200)), "t", {**P, "key": "zzz"})
    assert e.value.code == "sheets.key_mismatch"
    for bad in ("Tracker!A1:D5", "Tracker", "Tracker!A:D5"):
        with pytest.raises(StepError) as e:
            upsert_row(client(lambda r: httpx.Response(200)), "t", {**P, "range": bad})
        assert e.value.code == "sheets.bad_range"
    with pytest.raises(StepError):
        upsert_row(client(lambda r: httpx.Response(200)), "t", {**P, "key_column": "F"})


@pytest.mark.parametrize("status,body,code,klass", [
    (401, {}, "google.401", "auth"),
    (403, {"error": {"message": "no", "errors": [{"reason": "forbidden"}]}}, "sheets.permission_denied", "permission"),
    (403, {"error": {"errors": [{"reason": "rateLimitExceeded"}]}}, "http.429", "transient"),
    (404, {}, "sheets.not_found", "permission"),
    (429, {}, "http.429", "transient"),
    (503, {}, "http.5xx", "transient"),
    (400, {"error": {"message": "Unable to parse range: x"}}, "sheets.bad_range", "permanent"),
])
def test_error_mapping(status, body, code, klass):
    with pytest.raises(StepError) as e:
        upsert_row(client(lambda r: httpx.Response(status, json=body, headers={"Retry-After": "7"})), "t", P)
    assert (e.value.code, e.value.klass) == (code, klass) if hasattr(e.value, "klass") else e.value.code == code


def test_429_carries_retry_after():
    with pytest.raises(StepError) as e:
        upsert_row(client(lambda r: httpx.Response(429, headers={"Retry-After": "7"})), "t", P)
    assert e.value.retry_after == 7


def test_network_error_is_transient():
    def h(req):
        raise httpx.ConnectError("boom")
    with pytest.raises(StepError) as e:
        upsert_row(client(h), "t", P)
    assert e.value.code == "network.unreachable"
