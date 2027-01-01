"""Apps you connect by pasting a key. One table drives the form, the check, the saved credential and the Lem that uses it.

Every key is checked against the app before it is saved, stored encrypted like any other credential, and never returned.
Nothing here logs a URL: Telegram puts the bot key inside its address, so the httpx request log is switched off below."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Callable
from uuid import UUID

import httpx
from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.engine.errors import StepError

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

TIMEOUT = 15


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    placeholder: str = ""
    hint: str = ""


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    mark: str
    fields: tuple[Field, ...]
    steps: tuple[str, ...]
    verify: Callable[[httpx.Client, dict], str] = field(repr=False, compare=False, default=lambda http, v: "")
    free: str = ""


def ref_for(provider: str) -> str:
    return f"cred_{provider}_main"


def fail(app: str, r: httpx.Response, *, bad_key: str) -> StepError:
    """One mapping for every app: bad key, no permission, slow down, their problem, anything else."""
    if r.status_code in (401, 403):
        return StepError(f"{app}.auth", "auth", bad_key)
    if r.status_code == 429:
        try:
            wait = float(r.headers.get("Retry-After", ""))
        except ValueError:
            wait = None
        return StepError("http.429", "transient", f"{app.capitalize()} asked us to slow down", retry_after=wait)
    if r.status_code >= 500:
        return StepError("http.5xx", "transient", f"{app.capitalize()} had a temporary problem")
    if r.status_code == 404:
        return StepError(f"{app}.not_found", "permanent", f"{app.capitalize()} could not find that. Check what you pasted.")
    return StepError(f"{app}.rejected", "permanent", f"{app.capitalize()} refused the request ({r.status_code}).")


def send(http: httpx.Client, app: str, method: str, url: str, **kw) -> httpx.Response:
    """Never lets the address (which can hold a key) into an error message."""
    try:
        return http.request(method, url, timeout=TIMEOUT, follow_redirects=False, **kw)
    except httpx.TransportError:
        raise StepError("network.unreachable", "transient", f"Could not reach {app.capitalize()}") from None


# ---- Slack -----------------------------------------------------------------------------------------------------

def _verify_slack(http: httpx.Client, v: dict) -> str:
    from app.nodes.slack import _call
    tok = v["bot_token"].strip()
    if not tok.startswith("xoxb-"):
        raise StepError("slack.no_token", "permanent", "That is not a Slack bot key. It starts with xoxb-")
    who = _call(http, "POST", "auth.test", tok)
    return f"{who.get('team', 'Slack')} (bot {who.get('user', '')})".strip()


# ---- Discord ---------------------------------------------------------------------------------------------------

DISCORD_RE = re.compile(r"^https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+$")


def _verify_discord(http: httpx.Client, v: dict) -> str:
    url = v["webhook_url"].strip()
    if not DISCORD_RE.match(url):
        raise StepError("discord.bad_link", "permanent", "That is not a Discord channel link. It starts with https://discord.com/api/webhooks/")
    r = send(http, "discord", "GET", url)
    if r.status_code != 200:
        raise fail("discord", r, bad_key="Discord does not recognise that link. It may have been deleted. Copy it again.")
    try:
        name = r.json().get("name") or "channel link"
    except ValueError:
        name = "channel link"
    return f"Discord · {name}"


# ---- Telegram --------------------------------------------------------------------------------------------------

TELEGRAM_RE = re.compile(r"^\d{5,}:[\w-]{30,}$")


def _verify_telegram(http: httpx.Client, v: dict) -> str:
    tok = v["bot_token"].strip()
    if not TELEGRAM_RE.match(tok):
        raise StepError("telegram.bad_token", "permanent", "That does not look like a Telegram bot key. It looks like 123456789:ABC...")
    r = send(http, "telegram", "GET", f"https://api.telegram.org/bot{tok}/getMe")
    if r.status_code != 200:
        raise fail("telegram", r, bad_key="Telegram rejected that bot key. Copy it again from @BotFather.")
    try:
        user = (r.json().get("result") or {}).get("username") or "bot"
    except ValueError:
        user = "bot"
    return f"Telegram · @{user}"


# ---- Notion ----------------------------------------------------------------------------------------------------

NOTION_VERSION = "2022-06-28"


def notion_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}", "Notion-Version": NOTION_VERSION, "Content-Type": "application/json"}


def _verify_notion(http: httpx.Client, v: dict) -> str:
    tok = v["token"].strip()
    if not (tok.startswith("ntn_") or tok.startswith("secret_")):
        raise StepError("notion.bad_token", "permanent", "That is not a Notion key. It starts with ntn_ or secret_")
    r = send(http, "notion", "GET", "https://api.notion.com/v1/users/me", headers=notion_headers(tok))
    if r.status_code != 200:
        raise fail("notion", r, bad_key="Notion rejected that key. Copy it again from your integration page.")
    try:
        bot = r.json()
        name = (bot.get("bot") or {}).get("workspace_name") or bot.get("name") or "workspace"
    except ValueError:
        name = "workspace"
    return f"Notion · {name}"


# ---- Airtable --------------------------------------------------------------------------------------------------

def _verify_airtable(http: httpx.Client, v: dict) -> str:
    tok = v["token"].strip()
    if not tok.startswith("pat"):
        raise StepError("airtable.bad_token", "permanent", "That is not an Airtable personal access token. It starts with pat")
    r = send(http, "airtable", "GET", "https://api.airtable.com/v0/meta/whoami", headers={"Authorization": f"Bearer {tok}"})
    if r.status_code != 200:
        raise fail("airtable", r, bad_key="Airtable rejected that key. Make a new personal access token and paste it.")
    return f"Airtable (key ending {tok[-4:]})"


PROVIDERS: dict[str, Provider] = {p.id: p for p in (
    Provider("slack", "Slack", "slack", (Field("bot_token", "Bot key", "xoxb-...", "Starts with xoxb-"),),
             ("Go to api.slack.com/apps and create an app from scratch.",
              "Under OAuth & Permissions add the permissions chat:write, channels:read and channels:history.",
              "Install the app to your workspace and copy the Bot User OAuth Token (xoxb-...).",
              "In your Slack channel type /invite @YourAppName so it can post there."),
             _verify_slack, "Free plan works."),
    Provider("discord", "Discord", "discord", (Field("webhook_url", "Channel link", "https://discord.com/api/webhooks/...", "Looks like https://discord.com/api/webhooks/..."),),
             ("In Discord open the channel's settings, then Integrations, then Webhooks.",
              "Press New Webhook, name it, and press Copy Webhook URL.",
              "Paste it here. Anyone with this link can post in that channel, so keep it private."),
             _verify_discord, "Free."),
    Provider("telegram", "Telegram", "telegram", (Field("bot_token", "Bot key", "123456789:ABC...", "From @BotFather"),),
             ("In Telegram search for @BotFather and send /newbot.",
              "Pick a name, then copy the key it gives you.",
              "Open your new bot and press Start, so it is allowed to message you.",
              "To find your chat number, message @userinfobot. You'll type that number in the step."),
             _verify_telegram, "Free."),
    Provider("notion", "Notion", "notion", (Field("token", "Integration key", "ntn_...", "Starts with ntn_ or secret_"),),
             ("Go to notion.so/profile/integrations and create an internal integration.",
              "Copy its Internal Integration Secret.",
              "Open the Notion database you want to fill, press the ... menu, then Connections, and add your integration. It can only see pages you share with it."),
             _verify_notion, "Free plan works."),
    Provider("airtable", "Airtable", "airtable", (Field("token", "Personal access token", "pat...", "Starts with pat"),),
             ("Go to airtable.com/create/tokens and create a token.",
              "Give it the scopes data.records:read and data.records:write, and add the base you want to fill.",
              "Copy the token. Airtable shows it only once."),
             _verify_airtable, "Free plan works."),
)}


def public(p: Provider) -> dict:
    return {"id": p.id, "name": p.name, "mark": p.mark, "free": p.free, "steps": list(p.steps),
            "fields": [{"key": f.key, "label": f.label, "placeholder": f.placeholder, "hint": f.hint} for f in p.fields]}


def check(http: httpx.Client, provider: str, values: dict) -> str:
    p = PROVIDERS[provider]
    clean = {f.key: str(values.get(f.key, "")).strip() for f in p.fields}
    if not all(clean.values()):
        raise StepError(f"{provider}.empty", "permanent", "Fill in every box first.")
    return p.verify(http, clean)


def save(db: Engine, crypto, user_id: UUID, provider: str, values: dict, label: str) -> dict:
    p = PROVIDERS[provider]
    clean = {f.key: str(values[f.key]).strip() for f in p.fields}
    ref = ref_for(provider)
    with db.begin() as c:
        c.execute(text(
            "INSERT INTO credentials(user_id, provider, ref, account_label, scopes, secret_enc, key_id, status, last_verified_at) "
            "VALUES (:u, :p, :ref, :label, CAST('{}' AS text[]), :blob, :kid, 'healthy', now()) "
            "ON CONFLICT (user_id, ref) DO UPDATE SET account_label=EXCLUDED.account_label, secret_enc=EXCLUDED.secret_enc, "
            "key_id=EXCLUDED.key_id, status='healthy', last_verified_at=now(), last_error=NULL"),
            {"u": user_id, "p": provider, "ref": ref, "label": label, "blob": crypto.encrypt(clean), "kid": crypto.key_id})
    return {"ref": ref, "account_label": label}


def load(db: Engine, crypto, user_id: UUID, ref: str, app: str) -> dict:
    """The saved key for a step, or a plain error the run can show."""
    with db.connect() as c:
        row = c.execute(text("SELECT secret_enc, status FROM credentials WHERE user_id=:u AND ref=:r"),
                        {"u": user_id, "r": ref}).first()
    if row is None:
        raise StepError(f"{app}.not_connected", "permission", f"{app.capitalize()} is not connected yet")
    if row[1] in ("needs_reconnect", "revoked"):
        raise StepError(f"{app}.auth", "auth", f"The {app.capitalize()} connection needs a new key")
    return crypto.decrypt(row[0])
