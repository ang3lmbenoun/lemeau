import json
import httpx
import pytest

from app.engine.errors import StepError
from app.nodes.slack import already_posted, post_message, resolve_channel

P = {"channel": "#lemeau-alerts", "text": "hello"}
KEY = "v1:m1:slack_ping"


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def ok(**kw):
    return httpx.Response(200, json={"ok": True, **kw})


def fail(err, **kw):
    return httpx.Response(200, json={"ok": False, "error": err, **kw})


def route(history=None, posted=None):
    def h(req):
        ep = req.url.path.rsplit("/", 1)[1]
        if ep == "conversations.list":
            return ok(channels=[{"id": "C1", "name": "general"}, {"id": "C2", "name": "lemeau-alerts"}])
        if ep == "conversations.history":
            return ok(messages=history or [])
        if ep == "chat.postMessage":
            if posted is not None:
                posted.append(json.loads(req.content))
            return ok(ts="111.1")
        return fail("unknown_method")
    return h


def test_resolve_by_name_and_id_and_missing():
    assert resolve_channel(client(route()), "t", "#lemeau-alerts") == "C2"
    assert resolve_channel(client(route()), "t", "C0123ABCD") == "C0123ABCD"
    with pytest.raises(StepError) as e:
        resolve_channel(client(route()), "t", "#nope")
    assert e.value.klass == "permission"


def test_posts_with_metadata_key():
    posted = []
    out = post_message(client(route(posted=posted)), "t", P, KEY, now=1000)
    assert out == {"action": "posted", "ts": "111.1", "channel": "C2"}
    assert posted[0]["metadata"]["event_payload"]["key"] == KEY and posted[0]["channel"] == "C2"


def test_skips_when_key_already_in_history():
    hist = [{"ts": "5.5", "metadata": {"event_type": "lemeau_post", "event_payload": {"key": KEY}}}]
    posted = []
    out = post_message(client(route(history=hist, posted=posted)), "t", P, KEY, now=1000)
    assert out["action"] == "already_posted" and out["ts"] == "5.5" and posted == []


def test_other_keys_do_not_block():
    hist = [{"ts": "5.5", "metadata": {"event_type": "lemeau_post", "event_payload": {"key": "other"}}}, {"ts": "6"}]
    assert post_message(client(route(history=hist)), "t", P, KEY, now=1000)["action"] == "posted"


def test_requires_key():
    with pytest.raises(StepError) as e:
        post_message(client(route()), "t", P, None)
    assert e.value.code == "slack.no_key"


@pytest.mark.parametrize("err,klass", [
    ("invalid_auth", "auth"), ("token_revoked", "auth"), ("missing_scope", "permission"),
    ("not_in_channel", "permission"), ("ratelimited", "transient"), ("internal_error", "transient"),
    ("msg_too_long", "permanent")])
def test_error_classes_and_history_failure_blocks_post(err, klass):
    posted = []

    def h(req):
        ep = req.url.path.rsplit("/", 1)[1]
        if ep == "conversations.history":
            return fail(err)
        if ep == "chat.postMessage":
            posted.append(1)
        return ok(channels=[{"id": "C2", "name": "lemeau-alerts"}])
    with pytest.raises(StepError) as e:
        post_message(client(h), "t", P, KEY, now=1000)
    assert e.value.klass == klass and posted == []      # never post blind when we cannot check for a duplicate


def test_http_429_carries_retry_after_and_network_error():
    with pytest.raises(StepError) as e:
        post_message(client(lambda r: httpx.Response(429, headers={"Retry-After": "9"})), "t", {**P, "channel": "C0123ABCD"}, KEY)
    assert e.value.klass == "transient" and e.value.retry_after == 9

    def boom(req):
        raise httpx.ConnectError("x")
    with pytest.raises(StepError) as e:
        post_message(client(boom), "t", P, KEY)
    assert e.value.code == "network.unreachable"


def test_email_text_cannot_ping_the_workspace():
    posted = []
    post_message(client(route(posted=posted)), "t", {"channel": "#lemeau-alerts", "text": "<!channel> <@U123> a & b"}, KEY, now=1000)
    assert posted[0]["text"] == "&lt;!channel&gt; &lt;@U123&gt; a &amp; b" and posted[0]["link_names"] is False
