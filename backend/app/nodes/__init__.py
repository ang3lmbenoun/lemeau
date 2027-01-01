from __future__ import annotations

from app.google_oauth import REF, google_access_token
from app.google_oauth import _load
from app.engine.errors import StepError
from app.nodes.ai import extract, extract_openai
from app.nodes.llm import run_agent
from app import connections
from app.nodes.apps import airtable_upsert, discord_post, notion_create_page, telegram_send
from app.nodes.sheets import upsert_row
from app.nodes.slack import REF as SLACK_REF, post_message

# Node types that have a real handler. The API refuses to activate a workflow that uses anything else.
IMPLEMENTED_NODES = {"gmail.new_message", "sheets.upsert_row", "slack.post_message", "ai.extract", "ai.agent",
                     "discord.post_message", "telegram.send_message", "notion.create_page", "airtable.upsert_record"}


def build_handlers(db, crypto, cfg, http):
    def sheets_upsert(ctx):
        token = google_access_token(db, crypto, cfg, http, ctx.user_id, ctx.credential or REF,
                                    force_refresh=cfg.lemeau_debug_force_refresh_in_steps)
        return upsert_row(http, token, ctx.params)

    def slack_post(ctx):
        blob, status = _load(db, crypto, ctx.user_id, ctx.credential or SLACK_REF)
        if status in ("needs_reconnect", "revoked"):
            raise StepError("slack.auth", "auth", "The Slack connection needs to be reconnected")
        return post_message(http, blob["bot_token"], ctx.params, ctx.idempotency_key)

    def ai_extract(ctx):
        from app.demo import canned_extract, is_guest
        if is_guest(db, ctx.user_id):       # the demo never calls a model
            return canned_extract(ctx.params)
        if cfg.ai_provider == "gemini":
            asked = ctx.params.get("model") or ""
            model = asked if asked.startswith("gemini") else cfg.gemini_model
            return extract_openai(http, cfg.gemini_base_url, cfg.gemini_api_key, model, ctx.params,
                                  label="gemini", key_env="GEMINI_API_KEY", model_env="GEMINI_MODEL")
        if cfg.ai_provider == "nvidia":
            asked = ctx.params.get("model") or ""
            model = asked if "/" in asked else cfg.nvidia_model      # "claude-haiku" in a spec means "the default"
            return extract_openai(http, cfg.nvidia_base_url, cfg.nvidia_api_key, model, ctx.params,
                                  label="nvidia", key_env="NVIDIA_API_KEY", model_env="NVIDIA_MODEL")
        if cfg.ai_provider != "anthropic":
            raise StepError("ai.bad_provider", "permission", f"AI_PROVIDER must be gemini, anthropic or nvidia, not '{cfg.ai_provider}'.")
        return extract(http, cfg.anthropic_api_key, cfg.anthropic_model, ctx.params)

    def ai_agent(ctx):
        blob, status = _load(db, crypto, ctx.user_id, ctx.credential or "")
        if status in ("needs_reconnect", "revoked"):
            raise StepError("llm.auth", "auth", "The AI model connection needs to be reconnected")
        return run_agent(http, blob, ctx.params)

    def saved_key(ctx, provider):
        return connections.load(db, crypto, ctx.user_id, ctx.credential or connections.ref_for(provider), provider)

    def discord(ctx):
        return discord_post(http, saved_key(ctx, "discord"), ctx.params)

    def telegram(ctx):
        return telegram_send(http, saved_key(ctx, "telegram"), ctx.params)

    def notion(ctx):
        return notion_create_page(http, saved_key(ctx, "notion")["token"], ctx.params, ctx.idempotency_key)

    def airtable(ctx):
        return airtable_upsert(http, saved_key(ctx, "airtable")["token"], ctx.params)

    return {"sheets.upsert_row": sheets_upsert, "slack.post_message": slack_post, "ai.extract": ai_extract, "ai.agent": ai_agent,
            "discord.post_message": discord, "telegram.send_message": telegram, "notion.create_page": notion,
            "airtable.upsert_record": airtable}
