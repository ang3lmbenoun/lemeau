"""Plain-words explanations for error codes. The table is the whole taxonomy; nothing here calls an AI.

Every text avoids words a non-technical person would not know (see BANNED, enforced by a test).
`action` tells the app which button to show: reconnect, edit, retry, wait or none."""
from __future__ import annotations

BANNED = ("webhook", "json", "api", "token", "oauth", "payload", "endpoint", "schema", "http", "credential", "lease", "sql", "stack")

def _e(title: str, what: str, fix: str, action: str = "none", app: str | None = None) -> dict:
    return {"title": title, "what": what, "fix": fix, "action": action, "app": app}

TABLE: dict[str, dict] = {
    "google.invalid_grant": _e("Google needs you to sign in again", "Google stopped trusting Lemeau's access to your account. This happens now and then.", "Reconnect Google, then run the workflow again.", "reconnect", "google"),
    "credential.missing": _e("A connection is missing", "One of the steps needs an account that is not connected.", "Connect the account, then run the workflow again.", "reconnect"),
    "slack.auth": _e("Slack did not accept the connection", "Slack refused the saved connection, so nothing was posted.", "Reconnect Slack, then run the workflow again.", "reconnect", "slack"),
    "slack.no_token": _e("Slack is not connected", "There is no Slack connection yet.", "Connect Slack, then run the workflow again.", "reconnect", "slack"),
    "slack.no_key": _e("Slack is not connected", "There is no Slack connection yet.", "Connect Slack, then run the workflow again.", "reconnect", "slack"),
    "slack.channel_not_found": _e("Slack cannot find that channel", "The channel name does not exist, or Lemeau's bot has not been invited to it.", "Check the channel name in the Slack step, and invite the bot to the channel.", "edit", "slack"),
    "slack.bad_response": _e("Slack sent back something unexpected", "Slack answered in a way Lemeau did not understand.", "Wait a few minutes and run it again.", "retry", "slack"),
    "sheets.bad_range": _e("That part of your sheet is not there", "The tab or range in the sheet step does not exist in your Google Sheet.", "Check the tab name in the sheet step.", "edit", "google"),
    "sheets.key_mismatch": _e("The sheet's identifying column does not match", "Lemeau could not find the column it uses to tell rows apart.", "Check the column letter in the sheet step.", "edit", "google"),
    "discord.auth": _e("Discord did not accept the connection", "Discord no longer accepts the saved channel link. It may have been deleted.", "Open Connections, make a new channel link in Discord and paste it.", "reconnect", "discord"),
    "discord.not_connected": _e("Discord is not connected", "There is no Discord connection yet.", "Open Connections and connect Discord, then run the workflow again.", "reconnect", "discord"),
    "telegram.auth": _e("Telegram did not accept the connection", "Telegram no longer accepts the saved bot key.", "Open Connections and paste a fresh bot key from BotFather.", "reconnect", "telegram"),
    "telegram.not_connected": _e("Telegram is not connected", "There is no Telegram connection yet.", "Open Connections and connect Telegram, then run the workflow again.", "reconnect", "telegram"),
    "telegram.chat_not_found": _e("Telegram cannot message that chat", "The bot is not allowed to message that chat number.", "Open your bot in Telegram and press Start, then check the chat number in the step.", "edit", "telegram"),
    "notion.auth": _e("Notion did not accept the connection", "Notion no longer accepts the saved key.", "Open Connections and paste a new Notion key.", "reconnect", "notion"),
    "notion.not_connected": _e("Notion is not connected", "There is no Notion connection yet.", "Open Connections and connect Notion, then run the workflow again.", "reconnect", "notion"),
    "notion.not_shared": _e("Notion cannot see that database", "The database has not been shared with Lemeau's connection.", "Open the database in Notion, press the ... menu, choose Connections and add your integration.", "edit", "notion"),
    "notion.bad_property": _e("A Notion column does not match", "A column in the step is missing from the database, or is a kind Lemeau cannot fill.", "Check the column names in the step against your database.", "edit", "notion"),
    "notion.bad_id": _e("That is not a Notion database link", "Lemeau could not find a database in what was pasted.", "Open the database as a full page, copy its link and paste it in the step.", "edit", "notion"),
    "airtable.auth": _e("Airtable did not accept the connection", "Airtable no longer accepts the saved key.", "Open Connections and paste a new Airtable key.", "reconnect", "airtable"),
    "airtable.not_connected": _e("Airtable is not connected", "There is no Airtable connection yet.", "Open Connections and connect Airtable, then run the workflow again.", "reconnect", "airtable"),
    "airtable.not_shared": _e("Airtable cannot find that table", "The base or table name is wrong, or the key was not given that base.", "Check the names in the step, and make sure the key can open that base.", "edit", "airtable"),
    "airtable.bad_field": _e("An Airtable field does not match", "Airtable did not accept a value for one of the fields.", "Check that your table has a field for each column, with the same names.", "edit", "airtable"),
    "airtable.bad_id": _e("That is not an Airtable base link", "Lemeau could not find a base in what was pasted.", "Open the base, copy its link and paste it in the step.", "edit", "airtable"),
    "ai.bad_output": _e("The AI's answer did not fit", "The AI replied, but not in the shape the next step needed.", "Run it again. If it keeps happening, make the AI step's instructions simpler.", "retry"),
    "ai.empty_reply": _e("The AI did not answer", "The AI came back empty.", "Run it again in a minute.", "retry"),
    "ai.bad_schema": _e("The list of details to pull out is not valid", "The AI step's list of fields could not be read.", "Open the AI step and check the list of fields.", "edit"),
    "ai.bad_provider": _e("The AI service is not set up", "Lemeau does not know which AI service to use.", "Open Connections and connect your own AI model.", "reconnect", "ai"),
    "anthropic.auth": _e("Your AI key was rejected", "The AI service did not accept the saved key.", "Open Connections and paste a new key.", "reconnect", "ai"),
    "llm.auth": _e("Your AI key was rejected", "The AI service did not accept the saved key.", "Open Connections and paste a new key.", "reconnect", "ai"),
    "anthropic.no_key": _e("No AI key is saved", "The AI step has no key to use.", "Open Connections and connect your own AI model.", "reconnect", "ai"),
    "anthropic.no_credit": _e("Your AI account is out of credit", "The AI service says the account has no credit left.", "Add credit with your AI provider, then run it again.", "wait", "ai"),
    "llm.no_credit": _e("Your AI account is out of credit", "The AI service says the account has no credit left.", "Add credit with your AI provider, then run it again.", "wait", "ai"),
    "anthropic.model_not_found": _e("That AI model is not available", "The AI service does not offer the model you picked.", "Open Connections and pick another model.", "reconnect", "ai"),
    "llm.no_model": _e("No AI model is picked", "The AI step has no model to use.", "Open Connections and pick a model.", "reconnect", "ai"),
    "anthropic.bad_request": _e("The AI service refused the request", "The AI service did not accept what Lemeau sent.", "Simplify the AI step's instructions and run it again.", "edit"),
    "llm.bad_request": _e("The AI service refused the request", "The AI service did not accept what Lemeau sent.", "Simplify the AI step's instructions and run it again.", "edit"),
    "llm.bad_url": _e("The AI service address is not allowed", "Only secure, public web addresses can be used for your own AI service.", "Open Connections and check the address.", "reconnect", "ai"),
    "network.unreachable": _e("Lemeau could not reach the app", "The internet connection, or the other app, was not available for a moment.", "Run it again in a few minutes.", "retry"),
    "engine.crash_loop": _e("Something broke inside Lemeau", "Lemeau stopped this run after it kept failing to finish.", "Run it again. If it keeps happening, tell Lemeau's builder.", "none"),
    "engine.unexpected": _e("Something unexpected happened", "A step stopped for a reason Lemeau does not recognise yet.", "Run it again. If it keeps happening, tell Lemeau's builder.", "none"),
}
FALLBACK = _e("A step did not finish", "One step stopped and Lemeau does not have a plain explanation for it yet.", "Run it again. If it keeps happening, tell Lemeau's builder.", "none")


def explain(code: str | None) -> dict:
    """Never raises. Unknown codes get the fallback, with the family hint when there is one (for example slack.*)."""
    if not code:
        return {**FALLBACK, "code": None}
    hit = TABLE.get(code)
    if hit:
        return {**hit, "code": code}
    return {**FALLBACK, "code": code}
