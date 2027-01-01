from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class NodeType:
    kind: str                      # "trigger" | "action" | "logic"
    required_params: frozenset[str] = field(default_factory=frozenset)
    provider: str | None = None    # credential provider this node needs
    effect: bool = False           # changes something outside Lemeau (needs an idempotency key)


NODE_TYPES: dict[str, NodeType] = {
    "gmail.new_message": NodeType("trigger", frozenset({"query"}), provider="google"),
    "schedule.cron": NodeType("trigger", frozenset({"cron"})),
    "sheets.upsert_row": NodeType(
        "action", frozenset({"spreadsheet_id", "range", "key_column", "key", "values"}),
        provider="google", effect=True),
    "slack.post_message": NodeType("action", frozenset({"channel", "text"}), provider="slack", effect=True),
    "discord.post_message": NodeType("action", frozenset({"text"}), provider="discord", effect=True),
    "telegram.send_message": NodeType("action", frozenset({"chat_id", "text"}), provider="telegram", effect=True),
    "notion.create_page": NodeType("action", frozenset({"database_id", "title"}), provider="notion", effect=True),
    "airtable.upsert_record": NodeType("action", frozenset({"base_id", "table", "key_field", "key", "fields"}), provider="airtable", effect=True),
    "ai.extract": NodeType("action", frozenset({"input", "schema"})),
    "ai.agent": NodeType("action", frozenset({"instructions", "input"}), provider="llm"),
    "flow.branch": NodeType("logic", frozenset({"condition"})),
    "postgres.query": NodeType("action", frozenset({"sql"}), provider="postgres"),
}
