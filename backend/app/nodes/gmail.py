"""gmail.new_message trigger: poll with a time-windowed search, hand each message to the engine.

Design: every poll lists messages matching (query) after (cursor - overlap) and ingests them oldest first.
The engine's unique (workflow_id, event_key) makes repeats harmless, so the overlap absorbs Gmail's search delay
and a missed poll costs nothing. There is no history id to expire or resync.
"""
from __future__ import annotations

import html
import logging
from datetime import datetime, timedelta, timezone
from email.header import decode_header, make_header
from uuid import UUID

import httpx

from app.engine.errors import StepError
from app.google_oauth import REF, google_access_token
from app.nodes.google_http import call
from app.spec import WorkflowSpec
from app.trigger_state import get_state, save_state

log = logging.getLogger("lemeau.gmail")
BASE = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
OVERLAP_S = 600
MAX_MESSAGES = 500


def _decode(value: str) -> str:
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def to_payload(m: dict) -> dict:
    headers = {h["name"].lower(): h["value"] for h in m.get("payload", {}).get("headers", [])}
    internal = int(m.get("internalDate", "0")) / 1000
    return {"message": {
        "id": m["id"],
        "thread_id": m.get("threadId"),
        "subject": _decode(headers.get("subject", "")),
        "sender": _decode(headers.get("from", "")),
        "snippet": html.unescape(m.get("snippet", "")),
        "date": datetime.fromtimestamp(internal, timezone.utc).isoformat(),
        "labels": m.get("labelIds", []),
    }}


def list_message_ids(http: httpx.Client, token: str, q: str, cap: int = MAX_MESSAGES) -> list[str]:
    ids: list[str] = []
    page = None
    while len(ids) < cap:
        params = {"q": q, "maxResults": 100}
        if page:
            params["pageToken"] = page
        body = call(http, "GET", BASE, token=token, app="gmail", params=params).json()
        ids += [m["id"] for m in body.get("messages", [])]
        page = body.get("nextPageToken")
        if not page:
            break
    return ids[:cap]


def get_message(http: httpx.Client, token: str, msg_id: str) -> dict | None:
    try:
        r = call(http, "GET", f"{BASE}/{msg_id}", token=token, app="gmail",
                 params=[("format", "metadata"), ("metadataHeaders", "Subject"),
                         ("metadataHeaders", "From"), ("metadataHeaders", "Date")])
    except StepError as err:
        if err.code == "gmail.not_found":      # deleted between listing and reading: nothing to do
            return None
        raise
    return r.json()


def poll_gmail(db, crypto, cfg, http, runner, workflow_id: UUID, user_id: UUID, spec: WorkflowSpec,
               now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    state = get_state(db, workflow_id)
    cursor = datetime.fromisoformat(state["cursor"]) if state.get("cursor") else now   # never backfill old mail
    token = google_access_token(db, crypto, cfg, http, user_id, spec.trigger.credential or REF)
    since = int((cursor - timedelta(seconds=OVERLAP_S)).timestamp())
    q = f"({spec.trigger.params['query']}) after:{since}"
    ids = list_message_ids(http, token, q)
    new_runs = seen = 0
    for msg_id in reversed(ids):                      # oldest first
        msg = get_message(http, token, msg_id)
        if msg is None:
            continue
        if runner.ingest(workflow_id, to_payload(msg)) is None:
            seen += 1
        else:
            new_runs += 1
    if len(ids) >= MAX_MESSAGES:
        log.warning("event=gmail_poll_capped workflow_id=%s cap=%s", workflow_id, MAX_MESSAGES)
    save_state(db, workflow_id, {"cursor": now.isoformat(), "last_polled_at": now.isoformat(), "last_error": None})
    log.info("event=gmail_polled workflow_id=%s listed=%s new_runs=%s already_seen=%s", workflow_id, len(ids), new_runs, seen)
    return {"listed": len(ids), "new_runs": new_runs, "already_seen": seen}


def due(spec: WorkflowSpec, state: dict, now: datetime) -> bool:
    interval = float(spec.trigger.params.get("poll_interval_s", 120))
    last = state.get("last_attempt_at") or state.get("last_polled_at")
    return last is None or (now - datetime.fromisoformat(last)).total_seconds() >= interval
