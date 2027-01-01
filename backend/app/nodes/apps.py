"""Action Lems for apps connected with a pasted key: Discord, Telegram, Notion, Airtable.

Duplicates: Airtable upserts by a key field and Notion looks for a "Lemeau key" column first, so a retry never adds a second
row. Discord and Telegram cannot be asked "did I already send this?". The engine saves each finished step, so a retry reuses
the result; the only gap is a worker dying after the app accepted the message and before the result was saved."""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx

from app.connections import fail, notion_headers, send
from app.engine.errors import StepError

KEY_COLUMN = "Lemeau key"


def _json(r: httpx.Response) -> dict:
    try:
        v = r.json()
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


# ---- Discord ---------------------------------------------------------------------------------------------------

def discord_post(http: httpx.Client, blob: dict, params: dict[str, Any]) -> dict:
    # allowed_mentions with an empty parse list makes @everyone and @role in email text inert
    r = send(http, "discord", "POST", blob["webhook_url"], params={"wait": "true"},
             json={"content": str(params["text"])[:2000], "allowed_mentions": {"parse": []}})
    if r.status_code in (200, 204):
        return {"action": "posted", "id": _json(r).get("id")}
    if r.status_code in (401, 403, 404):
        raise StepError("discord.auth", "auth", "Discord no longer accepts that channel link. It may have been deleted.")
    if r.status_code == 429:
        wait = _json(r).get("retry_after")
        raise StepError("http.429", "transient", "Discord asked us to slow down", retry_after=float(wait) if wait else None)
    raise fail("discord", r, bad_key="Discord refused the message.")


# ---- Telegram --------------------------------------------------------------------------------------------------

def telegram_send(http: httpx.Client, blob: dict, params: dict[str, Any]) -> dict:
    chat = str(params["chat_id"]).strip()
    # no parse_mode: the text is sent as plain words, so email text cannot turn into formatting or links that run
    r = send(http, "telegram", "POST", f"https://api.telegram.org/bot{blob['bot_token']}/sendMessage",
             json={"chat_id": chat, "text": str(params["text"])[:4096], "disable_web_page_preview": True})
    body = _json(r)
    if r.status_code == 200 and body.get("ok"):
        return {"action": "sent", "message_id": (body.get("result") or {}).get("message_id"), "chat_id": chat}
    if r.status_code == 401:
        raise StepError("telegram.auth", "auth", "Telegram no longer accepts that bot key.")
    if r.status_code == 429:
        wait = (body.get("parameters") or {}).get("retry_after")
        raise StepError("http.429", "transient", "Telegram asked us to slow down", retry_after=float(wait) if wait else None)
    desc = str(body.get("description", "")).lower()
    if r.status_code == 403 or "blocked" in desc or "chat not found" in desc or r.status_code == 400 and "chat" in desc:
        raise StepError("telegram.chat_not_found", "permission",
                        "Telegram cannot message that chat. Open your bot and press Start, then check the chat number.")
    raise fail("telegram", r, bad_key="Telegram refused the message.")


# ---- Notion ----------------------------------------------------------------------------------------------------

ID_RE = re.compile(r"[0-9a-fA-F]{32}")


def notion_id(raw: str) -> str:
    """Accepts a bare id, an id with dashes, or the whole page link."""
    m = ID_RE.search(str(raw).replace("-", ""))
    if not m:
        raise StepError("notion.bad_id", "permanent", "That is not a Notion database link. Open the database and copy its link.")
    return m.group(0).lower()


def _notion_fail(r: httpx.Response) -> StepError:
    code = str(_json(r).get("code", ""))
    if r.status_code == 401:
        return StepError("notion.auth", "auth", "Notion no longer accepts that key.")
    if r.status_code in (403, 404) or code == "object_not_found":
        return StepError("notion.not_shared", "permission",
                         "Notion cannot see that database. Open it, press the ... menu, choose Connections and add your integration.")
    if r.status_code == 409:
        return StepError("http.5xx", "transient", "Notion was busy, trying again")
    if r.status_code == 400:
        return StepError("notion.bad_property", "permanent", f"Notion did not accept the values: {str(_json(r).get('message', ''))[:200]}")
    return fail("notion", r, bad_key="Notion refused the request.")


def _notion_value(kind: str, name: str, v: Any) -> dict:
    s = "" if v is None else str(v)
    if kind == "rich_text":
        return {"rich_text": [{"text": {"content": s[:2000]}}]}
    if kind == "number":
        try:
            return {"number": float(s)}
        except ValueError:
            raise StepError("notion.bad_property", "permanent", f"'{name}' is a number column but got '{s[:30]}'") from None
    if kind == "select":
        return {"select": {"name": s[:100]} if s else None}
    if kind == "url":
        return {"url": s or None}
    if kind == "email":
        return {"email": s or None}
    if kind == "phone_number":
        return {"phone_number": s or None}
    if kind == "date":
        return {"date": {"start": s} if s else None}
    if kind == "checkbox":
        return {"checkbox": s.strip().lower() in ("true", "yes", "1", "x")}
    raise StepError("notion.bad_property", "permanent", f"Lemeau cannot fill the '{name}' column yet. Use a Text, Number, Select, Date, URL, Email, Phone or Checkbox column.")


def notion_create_page(http: httpx.Client, token: str, params: dict[str, Any], key: str | None) -> dict:
    h = notion_headers(token)
    db = notion_id(params["database_id"])
    r = send(http, "notion", "GET", f"https://api.notion.com/v1/databases/{db}", headers=h)
    if r.status_code != 200:
        raise _notion_fail(r)
    props = _json(r).get("properties", {})
    title_col = next((n for n, p in props.items() if p.get("type") == "title"), None)
    if title_col is None:
        raise StepError("notion.bad_property", "permanent", "That Notion database has no title column.")
    use_key = bool(key) and (props.get(KEY_COLUMN) or {}).get("type") == "rich_text"
    if use_key:
        q = send(http, "notion", "POST", f"https://api.notion.com/v1/databases/{db}/query", headers=h,
                 json={"filter": {"property": KEY_COLUMN, "rich_text": {"equals": key}}, "page_size": 1})
        if q.status_code != 200:
            raise _notion_fail(q)
        found = _json(q).get("results") or []
        if found:
            return {"action": "already_created", "id": found[0].get("id")}
    out: dict[str, Any] = {title_col: {"title": [{"text": {"content": str(params["title"])[:2000]}}]}}
    for name, value in (params.get("fields") or {}).items():
        if name not in props:
            have = ", ".join(sorted(props)) or "none"
            raise StepError("notion.bad_property", "permanent", f"The Notion database has no column called '{name}'. It has: {have}")
        out[name] = _notion_value(props[name].get("type", ""), name, value)
    if use_key:
        out[KEY_COLUMN] = _notion_value("rich_text", KEY_COLUMN, key)
    c = send(http, "notion", "POST", "https://api.notion.com/v1/pages", headers=h, json={"parent": {"database_id": db}, "properties": out})
    if c.status_code != 200:
        raise _notion_fail(c)
    return {"action": "created", "id": _json(c).get("id")}


# ---- Airtable --------------------------------------------------------------------------------------------------

BASE_RE = re.compile(r"app[A-Za-z0-9]{10,}")


def airtable_upsert(http: httpx.Client, token: str, params: dict[str, Any]) -> dict:
    m = BASE_RE.search(str(params["base_id"]))
    if not m:
        raise StepError("airtable.bad_id", "permanent", "That is not an Airtable base link. Open the base and copy its link; it contains app...")
    key_field, key = str(params["key_field"]), str(params["key"])
    fields = dict(params.get("fields") or {})
    fields[key_field] = key
    r = send(http, "airtable", "PATCH", f"https://api.airtable.com/v0/{m.group(0)}/{quote(str(params['table']), safe='')}",
             headers={"Authorization": f"Bearer {token}"},
             json={"performUpsert": {"fieldsToMergeOn": [key_field]}, "typecast": True, "records": [{"fields": fields}]})
    body = _json(r)
    if r.status_code == 200:
        rec = (body.get("records") or [{}])[0]
        return {"action": "created" if body.get("createdRecords") else "updated", "id": rec.get("id")}
    if r.status_code == 401:
        raise StepError("airtable.auth", "auth", "Airtable no longer accepts that key.")
    if r.status_code in (403, 404):
        raise StepError("airtable.not_shared", "permission",
                        "Airtable cannot find that base or table with this key. Check the names, and that the key was given this base.")
    if r.status_code == 422:
        err = body.get("error") or {}
        raise StepError("airtable.bad_field", "permanent", f"Airtable did not accept the values: {str(err.get('message') or err.get('type') or '')[:200]}")
    raise fail("airtable", r, bad_key="Airtable refused the request.")
