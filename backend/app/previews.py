"""Safe previews. A preview says what a node WOULD do, in words, and touches nothing outside Lemeau.

Rehearsal mode never calls the real handler of a node that has an effect (it writes or sends). It calls the
preview instead. Nodes without an effect (for example ai.extract) run for real, because downstream previews
need real values.
"""
from __future__ import annotations

from typing import Any

PREVIEWS: dict = {}


def preview(node_type: str):
    def wrap(fn):
        PREVIEWS[node_type] = fn
        return fn
    return wrap


def _short(v: Any, n: int = 160) -> str:
    s = v if isinstance(v, str) else str(v)
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


@preview("sheets.upsert_row")
def sheets_upsert_row(ctx) -> dict:
    p = ctx.params
    return {"simulated": True, "action": "upsert_row", "key": str(p.get("key", "")),
            "summary": f"Would add or update the row where {p.get('key_column', 'the key column')} is {_short(p.get('key', ''), 60)}",
            "values": p.get("values")}


@preview("slack.post_message")
def slack_post_message(ctx) -> dict:
    p = ctx.params
    return {"simulated": True, "action": "post_message", "channel": str(p.get("channel", "")),
            "summary": f"Would post in {p.get('channel', 'the channel')}: {_short(p.get('text', ''))}"}


@preview("discord.post_message")
def discord_post_message(ctx) -> dict:
    return {"simulated": True, "action": "post_message", "summary": f"Would post in Discord: {_short(ctx.params.get('text', ''))}"}


@preview("telegram.send_message")
def telegram_send_message(ctx) -> dict:
    p = ctx.params
    return {"simulated": True, "action": "send_message", "chat_id": str(p.get("chat_id", "")),
            "summary": f"Would message you in Telegram: {_short(p.get('text', ''))}"}


@preview("notion.create_page")
def notion_create_page(ctx) -> dict:
    p = ctx.params
    return {"simulated": True, "action": "create_page", "fields": p.get("fields"),
            "summary": f"Would add a page to Notion titled {_short(p.get('title', ''), 80)}"}


@preview("airtable.upsert_record")
def airtable_upsert_record(ctx) -> dict:
    p = ctx.params
    return {"simulated": True, "action": "upsert_record", "key": str(p.get("key", "")), "fields": p.get("fields"),
            "summary": f"Would add or update the Airtable row where {p.get('key_field', 'the key field')} is {_short(p.get('key', ''), 60)}"}
