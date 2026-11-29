import base64
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest

from app.engine.errors import StepError
from app.nodes import gmail
from app.nodes.gmail import due, get_message, list_message_ids, poll_gmail, to_payload

NOW = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)


def msg(i, subject="Lemeau test", sender="A <a@x.com>", snippet="hi &amp; bye"):
    return {"id": i, "threadId": "t" + i, "snippet": snippet, "internalDate": "1796000000000", "labelIds": ["INBOX"],
            "payload": {"headers": [{"name": "Subject", "value": subject}, {"name": "From", "value": sender},
                                    {"name": "Date", "value": "x"}]}}


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_to_payload_decodes_headers_and_snippet():
    enc = "=?UTF-8?B?" + base64.b64encode("Café".encode()).decode() + "?="
    p = to_payload(msg("1", subject=enc))["message"]
    assert p["subject"] == "Café" and p["snippet"] == "hi & bye" and p["sender"] == "A <a@x.com>"
    assert p["id"] == "1" and p["date"].startswith("2026-")


def test_list_paginates():
    def h(req):
        if req.url.params.get("pageToken"):
            return httpx.Response(200, json={"messages": [{"id": "c"}]})
        return httpx.Response(200, json={"messages": [{"id": "a"}, {"id": "b"}], "nextPageToken": "p2"})
    assert list_message_ids(client(h), "t", "q") == ["a", "b", "c"]


def test_get_message_404_returns_none_other_errors_raise():
    assert get_message(client(lambda r: httpx.Response(404, json={})), "t", "x") is None
    with pytest.raises(StepError):
        get_message(client(lambda r: httpx.Response(500)), "t", "x")


class Runner:
    def __init__(self):
        self.seen = set()
        self.calls = []

    def ingest(self, wf, payload):
        k = payload["message"]["id"]
        self.calls.append(k)
        if k in self.seen:
            return None
        self.seen.add(k)
        return k


@pytest.fixture
def env(monkeypatch):
    store = {}
    monkeypatch.setattr(gmail, "get_state", lambda db, w: dict(store))
    monkeypatch.setattr(gmail, "save_state", lambda db, w, p: store.update(p))
    monkeypatch.setattr(gmail, "google_access_token", lambda *a, **k: "tok")
    return store


SPEC = SimpleNamespace(trigger=SimpleNamespace(credential=None, params={"query": 'subject:"Lemeau test"'}))


def test_poll_first_run_uses_now_no_backfill_and_dedupes_overlap(env):
    queries = []

    def h(req):
        if req.url.path.endswith("/messages"):
            queries.append(req.url.params["q"])
            return httpx.Response(200, json={"messages": [{"id": "m2"}, {"id": "m1"}]})
        return httpx.Response(200, json=msg(req.url.path.rsplit("/", 1)[1]))

    r = Runner()
    wf = uuid4()
    out = poll_gmail(None, None, None, client(h), r, wf, uuid4(), SPEC, now=NOW)
    assert out == {"listed": 2, "new_runs": 2, "already_seen": 0}
    assert r.calls == ["m1", "m2"]                      # oldest first
    assert f"after:{int((NOW - timedelta(seconds=600)).timestamp())}" in queries[0]
    assert queries[0].startswith('(subject:"Lemeau test")')
    assert env["cursor"] == NOW.isoformat()

    out = poll_gmail(None, None, None, client(h), r, wf, uuid4(), SPEC, now=NOW + timedelta(seconds=60))
    assert out == {"listed": 2, "new_runs": 0, "already_seen": 2}


def test_poll_failure_leaves_cursor_unchanged(env):
    env["cursor"] = NOW.isoformat()
    with pytest.raises(StepError):
        poll_gmail(None, None, None, client(lambda r: httpx.Response(401, json={})), Runner(), uuid4(), uuid4(), SPEC,
                   now=NOW + timedelta(seconds=60))
    assert env["cursor"] == NOW.isoformat()


def test_poll_skips_deleted_message(env):
    def h(req):
        if req.url.path.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": "gone"}, {"id": "ok"}]})
        if req.url.path.endswith("/gone"):
            return httpx.Response(404, json={})
        return httpx.Response(200, json=msg("ok"))
    out = poll_gmail(None, None, None, client(h), Runner(), uuid4(), uuid4(), SPEC, now=NOW)
    assert out["new_runs"] == 1


def test_due():
    spec = SimpleNamespace(trigger=SimpleNamespace(params={"poll_interval_s": 120}))
    assert due(spec, {}, NOW)
    assert not due(spec, {"last_polled_at": (NOW - timedelta(seconds=30)).isoformat()}, NOW)
    assert due(spec, {"last_polled_at": (NOW - timedelta(seconds=130)).isoformat()}, NOW)
