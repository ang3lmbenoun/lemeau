"""slack.post_message with look-before-post dedupe.

Every message carries metadata {event_type: lemeau_post, event_payload: {key: <idempotency key>}}. Before posting, we read
the channel's recent history (with metadata) and skip the post if that key is already there. This closes the one gap the
engine cannot: a worker dying after Slack accepted the message but before the step result was saved.
Limits: looks back 24h and 200 messages. Needs scopes chat:write, channels:read, channels:history and the bot in the channel.
"""
from __future__ import annotations

import re
import time
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.engine.errors import StepError

API = "https://slack.com/api"
REF = "cred_slack_main"
EVENT_TYPE = "lemeau_post"
LOOKBACK_S = 86400
ID_RE = re.compile(r"^[CG][A-Z0-9]{6,}$")

AUTH = {"invalid_auth", "not_authed", "token_revoked", "token_expired", "account_inactive"}
PERMISSION = {"missing_scope", "not_in_channel", "channel_not_found", "is_archived", "restricted_action",
              "no_permission", "access_denied", "org_login_required"}
TRANSIENT = {"ratelimited", "rate_limited", "internal_error", "fatal_error", "service_unavailable", "request_timeout"}


def _call(http: httpx.Client, method: str, endpoint: str, token: str, *, params=None, json=None) -> dict:
    try:
        r = http.request(method, f"{API}/{endpoint}", headers={"Authorization": f"Bearer {token}"},
                         params=params, json=json, timeout=20)
    except httpx.TransportError as exc:
        raise StepError("network.unreachable", "transient", "Could not reach Slack", raw={"type": type(exc).__name__}) from None
    if r.status_code == 429:
        try:
            ra = float(r.headers.get("Retry-After", ""))
        except ValueError:
            ra = None
        raise StepError("http.429", "transient", "Slack asked us to slow down", retry_after=ra)
    if r.status_code >= 500:
        raise StepError("http.5xx", "transient", "Slack had a temporary problem")
    try:
        body = r.json()
    except Exception:
        raise StepError("slack.bad_response", "unknown", "Slack sent a reply we could not read") from None
    if body.get("ok"):
        return body
    err = str(body.get("error", "unknown_error"))
    raw = {"error": err, "needed": body.get("needed")}
    if err in AUTH:
        raise StepError("slack.auth", "auth", "Slack rejected the bot token", raw=raw)
    if err in PERMISSION:
        msg = {"missing_scope": f"The Slack app is missing a permission ({body.get('needed', 'unknown')}). Add it and reinstall the app.",
               "not_in_channel": "The Lemeau bot is not in that channel. Type /invite @Lemeau in the channel.",
               "channel_not_found": "Slack cannot find that channel, or the bot cannot see it."}.get(err, f"Slack refused: {err}")
        raise StepError(f"slack.{err}", "permission", msg, raw=raw)
    if err in TRANSIENT:
        raise StepError("http.429" if "rate" in err else "http.5xx", "transient", f"Slack: {err}", raw=raw)
    raise StepError(f"slack.{err}", "permanent", f"Slack rejected the message: {err}", raw=raw)


def resolve_channel(http: httpx.Client, token: str, channel: str) -> str:
    if ID_RE.match(channel):
        return channel
    name = channel.lstrip("#").lower()
    cursor = None
    while True:
        params: dict[str, Any] = {"types": "public_channel", "exclude_archived": "true", "limit": 200}
        if cursor:
            params["cursor"] = cursor
        body = _call(http, "GET", "conversations.list", token, params=params)
        for ch in body.get("channels", []):
            if ch.get("name") == name:
                return ch["id"]
        cursor = (body.get("response_metadata") or {}).get("next_cursor")
        if not cursor:
            raise StepError("slack.channel_not_found", "permission", f"No public channel named #{name} was found")


def already_posted(http: httpx.Client, token: str, channel_id: str, key: str, now: float) -> str | None:
    body = _call(http, "GET", "conversations.history", token, params={
        "channel": channel_id, "oldest": f"{now - LOOKBACK_S:.6f}", "limit": 200, "include_all_metadata": "true"})
    for m in body.get("messages", []):
        md = m.get("metadata") or {}
        if md.get("event_type") == EVENT_TYPE and (md.get("event_payload") or {}).get("key") == key:
            return m.get("ts")
    return None


def _plain(text_: str) -> str:
    """Slack treats <!channel>, <@U123> and <http://x|label> as live markup. Text built from emails must stay inert."""
    return text_.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def post_message(http: httpx.Client, token: str, params: dict[str, Any], idempotency_key: str | None,
                 now: float | None = None) -> dict:
    now = time.time() if now is None else now
    if not idempotency_key:
        raise StepError("slack.no_key", "permanent", "slack.post_message needs an idempotency key")
    channel_id = resolve_channel(http, token, str(params["channel"]))
    ts = already_posted(http, token, channel_id, idempotency_key, now)
    if ts:
        return {"action": "already_posted", "ts": ts, "channel": channel_id}
    body = _call(http, "POST", "chat.postMessage", token, json={
        "channel": channel_id, "text": _plain(str(params["text"])), "link_names": False,
        "metadata": {"event_type": EVENT_TYPE, "event_payload": {"key": idempotency_key}}})
    return {"action": "posted", "ts": body.get("ts"), "channel": channel_id}


def connect_from_env(db: Engine, crypto, cfg, http: httpx.Client, user_id) -> dict:
    """Verify SLACK_BOT_TOKEN with Slack, then store it encrypted like every other credential."""
    token = cfg.slack_bot_token
    if not token.startswith("xoxb-"):
        raise StepError("slack.no_token", "permanent", "SLACK_BOT_TOKEN is missing or is not a bot token (xoxb-...)")
    who = _call(http, "POST", "auth.test", token)
    label = f"{who.get('team', 'Slack')} (bot {who.get('user', '')})".strip()
    with db.begin() as c:
        c.execute(text(
            "INSERT INTO credentials(user_id, provider, ref, account_label, scopes, secret_enc, key_id, status, last_verified_at) "
            "VALUES (:u, 'slack', :ref, :label, CAST('{}' AS text[]), :blob, :kid, 'healthy', now()) "
            "ON CONFLICT (user_id, ref) DO UPDATE SET account_label=EXCLUDED.account_label, secret_enc=EXCLUDED.secret_enc, "
            "key_id=EXCLUDED.key_id, status='healthy', last_verified_at=now(), last_error=NULL"),
            {"u": user_id, "ref": REF, "label": label, "blob": crypto.encrypt({"bot_token": token}), "kid": crypto.key_id})
    return {"ref": REF, "account_label": label}
