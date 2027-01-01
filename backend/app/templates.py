"""Templates: ready-made workflows you can build without asking an AI.

Each template is data: which emails to read, which fields to pull out, which columns to save, what to say. build_spec()
turns that plus a person's answers (where to save, where to be told) into a WorkflowSpec. The same template can save to a
Google Sheet, Airtable or Notion, and tell you in Slack, Discord or Telegram.

The sentence, keywords and hint on each template also feed the brain (retrieve/hints) when someone asks for something
similar in their own words; they never replace what the person asked for."""
from __future__ import annotations

import re
from typing import Any

RETRY = {"max": 5, "backoff": "exp_jitter", "base_s": 2, "honor_retry_after": True}
EX = "extract_details"
SAVED_AT = {"sheets": "a Google Sheet", "airtable": "Airtable", "notion": "Notion"}
TELL = {"slack": "Slack", "discord": "Discord", "telegram": "Telegram"}
CRED = {"google": "cred_google_main", "slack": "cred_slack_main", "discord": "cred_discord_main", "telegram": "cred_telegram_main",
        "notion": "cred_notion_main", "airtable": "cred_airtable_main"}
SINKS = ("sheets", "airtable", "notion")
NOTIFIES = ("slack", "discord", "telegram", "none")

# Follow-up questions, shown only for the option picked. A blank answer becomes an <ASK:> the workspace asks about later.
DETAILS: dict[str, list[dict]] = {
    "sheets": [{"key": "spreadsheet_id", "label": "Your Google Sheet link", "hint": "Open the sheet and copy the link from the address bar."}],
    "airtable": [{"key": "base_id", "label": "Your Airtable base link", "hint": "Open the base and copy the link. It contains app..."},
                 {"key": "table", "label": "Table name", "hint": "The name of the table tab inside the base."}],
    "notion": [{"key": "database_id", "label": "Your Notion database link", "hint": "Open the database as a full page and copy its link."}],
    "slack": [{"key": "channel", "label": "Slack channel", "hint": "Like #alerts. Invite the bot to it first.", "placeholder": "#alerts"}],
    "telegram": [{"key": "chat_id", "label": "Your Telegram chat number", "hint": "Message @userinfobot in Telegram and it replies with your number."}],
    "discord": [],
}


def _c(name: str, value: str) -> dict:
    return {"name": name, "value": value}


FROM = _c("sender", "{{ trigger.message.sender }}")
DATE = _c("date", "{{ trigger.message.date }}")
SUBJ = _c("subject", "{{ trigger.message.subject }}")


def _x(field: str) -> dict:
    return _c(field, "{{ %s.%s }}" % (EX, field))


TEMPLATES: list[dict] = [
    {"id": "job-tracker", "title": "Job tracker", "needs_ai": True,
     "sentence": "When a job email arrives, pull out the company, role and status, add it to my Job Tracker sheet, and tell me in Slack.",
     "keywords": {"job", "jobs", "application", "applications", "interview", "recruiter", "tracker", "role"},
     "hint": "gmail.new_message -> ai.extract (company, role, status) -> sheets.upsert_row -> slack.post_message",
     "query": "label:jobs OR subject:(application OR interview OR offer)", "tab": "Job Tracker",
     "schema": {"company": "string", "role": "string", "status": "enum[applied, interview, rejected, offer, other]"},
     "defaults": {"company": "(unknown)", "role": "(unknown)", "status": "other"},
     "columns": [DATE, FROM, _x("company"), _x("role"), _x("status"), SUBJ], "title_column": "company",
     "message": "Job update: {{ extract_details.status }} · {{ extract_details.role }} at {{ extract_details.company }}",
     "samples": "job"},
    {"id": "invoices", "title": "Invoice log", "needs_ai": True,
     "sentence": "When an email about an invoice arrives, pull out the vendor, amount and due date, and add it to my Invoices sheet.",
     "keywords": {"invoice", "invoices", "bill", "bills", "vendor", "receipt", "receipts", "amount", "due"},
     "hint": "gmail.new_message -> ai.extract (vendor, amount, due_date) -> sheets.upsert_row",
     "query": "subject:(invoice OR bill OR receipt)", "tab": "Invoices",
     "schema": {"vendor": "string", "amount": "string", "due_date": "string"},
     "defaults": {"vendor": "(unknown)", "amount": "", "due_date": ""},
     "columns": [DATE, FROM, _x("vendor"), _x("amount"), _x("due_date"), SUBJ], "title_column": "vendor",
     "message": "Invoice from {{ extract_details.vendor }}: {{ extract_details.amount }}, due {{ extract_details.due_date }}",
     "samples": [
         {"id": "sample-i1", "subject": "Invoice 1042 from Greenleaf Supplies", "sender": "Billing <billing@greenleaf.example>",
          "snippet": "Your invoice 1042 for $318.40 is due on January 15. Thank you for your business."},
         {"id": "sample-i2", "subject": "Receipt from Cloudbox", "sender": "Cloudbox <no-reply@cloudbox.example>",
          "snippet": "Payment received: $12.00 for your monthly plan. Next invoice is due February 1."}]},
    {"id": "urgent-alert", "title": "Urgent email alert", "needs_ai": False, "sink": False,
     "sentence": "When an urgent email arrives, tell me in Slack who sent it and what the subject is.",
     "keywords": {"urgent", "alert", "important", "notify", "boss", "asap", "slack"},
     "hint": "gmail.new_message -> slack.post_message (no AI step needed)",
     "query": "is:unread (subject:urgent OR subject:asap OR is:important)",
     "message": "Urgent email from {{ trigger.message.sender }}: {{ trigger.message.subject }}",
     "samples": [
         {"id": "sample-u1", "subject": "URGENT: server is down", "sender": "Alex Kim <alex@work.example>",
          "snippet": "The checkout page has been down for ten minutes. Can you look right now?"}]},
    {"id": "bakery-orders", "title": "Bakery orders", "needs_ai": True,
     "sentence": "When a new order email arrives, pull out the customer, the items and the pickup date, add it to my Orders sheet, and post it in my Slack orders channel.",
     "keywords": {"order", "orders", "bakery", "customer", "pickup", "cake", "cakes", "items", "shop"},
     "hint": "gmail.new_message -> ai.extract (customer, items, pickup_date) -> sheets.upsert_row -> slack.post_message",
     "query": "subject:order", "tab": "Orders",
     "schema": {"customer": "string", "items": "string", "pickup_date": "string"},
     "defaults": {"customer": "(unknown)", "items": "", "pickup_date": ""},
     "columns": [DATE, FROM, _x("customer"), _x("items"), _x("pickup_date")], "title_column": "customer",
     "message": "New order from {{ extract_details.customer }}: {{ extract_details.items }} for {{ extract_details.pickup_date }}",
     "samples": [
         {"id": "sample-b1", "subject": "Order for Saturday", "sender": "Lena Ortiz <lena@mail.example>",
          "snippet": "Hi! I'd like two dozen cinnamon rolls and one lemon cake for pickup this Saturday at 10am. Thanks, Lena."},
         {"id": "sample-b2", "subject": "Birthday cake order", "sender": "Tom Reed <tom@mail.example>",
          "snippet": "Can I order a chocolate birthday cake for 12 people? Pickup Friday afternoon please."}]},
    {"id": "property-requests", "title": "Property requests", "needs_ai": True,
     "sentence": "When a tenant emails a maintenance request, pull out the unit, the problem and how urgent it is, add it to my Requests sheet, and tell me in Slack.",
     "keywords": {"tenant", "tenants", "property", "maintenance", "repair", "unit", "landlord", "rent", "request", "requests"},
     "hint": "gmail.new_message -> ai.extract (unit, problem, urgency) -> sheets.upsert_row (range Requests!A:E, row values in this order: sender, unit, problem, urgency, message id; key column E is the message id) -> slack.post_message",
     "query": "subject:(maintenance OR repair OR leak OR broken OR request)", "tab": "Requests",
     "schema": {"unit": "string", "problem": "string", "urgency": "enum[low, medium, urgent]"},
     "defaults": {"unit": "(unknown)", "problem": "", "urgency": "medium"},
     "columns": [FROM, _x("unit"), _x("problem"), _x("urgency")], "title_column": "problem",
     "message": "{{ extract_details.urgency }} request, unit {{ extract_details.unit }}: {{ extract_details.problem }}",
     "samples": [
         {"id": "sample-p1", "subject": "Unit 4B sink", "sender": "Dana Cole <dana@tenant.example>",
          "snippet": "Hi, the kitchen sink in 4B is leaking under the cabinet and the floor is getting wet. Can someone come today?"},
         {"id": "sample-p2", "subject": "Hallway light", "sender": "Marcus Webb <marcus@tenant.example>",
          "snippet": "Unit 2A here. The light bulb in the hallway is out. No rush, whenever someone is around."}]},
    {"id": "social-ideas", "title": "Social post ideas", "needs_ai": True,
     "sentence": "When I email myself a post idea, pull out the platform, the topic and the hook, add it to my Content Calendar sheet, and tell me in Slack.",
     "keywords": {"social", "post", "posts", "content", "calendar", "instagram", "tiktok", "linkedin", "idea", "ideas", "hook"},
     "hint": "gmail.new_message -> ai.extract (platform, topic, hook) -> sheets.upsert_row (range Content Calendar!A:E, row values in this order: sender, platform, topic, hook, message id; key column E is the message id) -> slack.post_message",
     "query": "from:me subject:idea", "tab": "Content Calendar",
     "schema": {"platform": "string", "topic": "string", "hook": "string"},
     "defaults": {"platform": "(any)", "topic": "", "hook": ""},
     "columns": [FROM, _x("platform"), _x("topic"), _x("hook")], "title_column": "topic",
     "message": "New {{ extract_details.platform }} idea: {{ extract_details.topic }}. Hook: {{ extract_details.hook }}",
     "samples": [
         {"id": "sample-s1", "subject": "Post idea", "sender": "Me <me@example.com>",
          "snippet": "TikTok idea: show how I automate a job tracker in 30 seconds. Hook: you are still copying job emails by hand?"},
         {"id": "sample-s2", "subject": "Idea", "sender": "Me <me@example.com>",
          "snippet": "Idea: why every small shop needs an order sheet. Keep it simple, no jargon."}]},
    {"id": "lead-capture", "title": "Lead capture", "needs_ai": True,
     "sentence": "When someone emails to ask about my services, pull out their name, company and what they want, and save it to my Leads list.",
     "keywords": {"lead", "leads", "inquiry", "enquiry", "quote", "pricing", "customer", "prospect", "sales", "interested"},
     "hint": "gmail.new_message -> ai.extract (name, company, interest) -> save row -> notify",
     "query": "subject:(quote OR pricing OR inquiry OR interested OR services)", "tab": "Leads",
     "schema": {"name": "string", "company": "string", "interest": "string"},
     "defaults": {"name": "(unknown)", "company": "", "interest": ""},
     "columns": [DATE, FROM, _x("name"), _x("company"), _x("interest")], "title_column": "name",
     "message": "New lead: {{ extract_details.name }} ({{ extract_details.company }}) wants {{ extract_details.interest }}",
     "samples": [
         {"id": "sample-l1", "subject": "Pricing for your services", "sender": "Rosa Alvarez <rosa@brightco.example>",
          "snippet": "Hi, I'm Rosa from BrightCo. We'd like a quote to automate our weekly invoicing. Could you send pricing?"},
         {"id": "sample-l2", "subject": "Interested in a website", "sender": "Jim Park <jim@parkcafe.example>",
          "snippet": "Hello, Jim here, I run Park Cafe. I'm interested in a simple website with online ordering."}]},
    {"id": "customer-feedback", "title": "Customer feedback", "needs_ai": True,
     "sentence": "When a customer sends feedback, pull out how they feel, the topic and a short summary, and save it to my Feedback list.",
     "keywords": {"feedback", "review", "reviews", "complaint", "complaints", "survey", "customer", "support", "sentiment"},
     "hint": "gmail.new_message -> ai.extract (sentiment, topic, summary) -> save row -> notify",
     "query": "subject:(feedback OR review OR complaint)", "tab": "Feedback",
     "schema": {"sentiment": "enum[positive, neutral, negative]", "topic": "string", "summary": "string"},
     "defaults": {"sentiment": "neutral", "topic": "", "summary": ""},
     "columns": [DATE, FROM, _x("sentiment"), _x("topic"), _x("summary")], "title_column": "summary",
     "message": "{{ extract_details.sentiment }} feedback about {{ extract_details.topic }}: {{ extract_details.summary }}",
     "samples": [
         {"id": "sample-f1", "subject": "Great service", "sender": "Ana Ruiz <ana@mail.example>",
          "snippet": "I just wanted to say the delivery was super fast and the packaging was lovely. Thank you!"},
         {"id": "sample-f2", "subject": "Feedback on my order", "sender": "Ben Ito <ben@mail.example>",
          "snippet": "My order arrived two days late and nobody answered my emails. Really disappointed."}]},
]

BY_ID = {t["id"]: t for t in TEMPLATES}


class TemplateError(Exception):
    def __init__(self, code: str, message: str, **extra: Any):
        super().__init__(message)
        self.code, self.message, self.extra = code, message, extra


def headers_for(t: dict) -> list[str]:
    return [c["name"] for c in t.get("columns", [])] + ["message_id"]


def pretty(name: str) -> str:
    return name.replace("_", " ").capitalize()


def col_letter(n: int) -> str:
    return chr(64 + n)


def sheet_id(raw: str) -> str:
    """Accepts the whole link or the bare id."""
    m = re.search(r"/d/([A-Za-z0-9_-]{20,})", raw)
    return m.group(1) if m else raw.strip()


def public(t: dict) -> dict:
    has_sink = t.get("sink", True)
    return {
        "id": t["id"], "title": t["title"], "sentence": t["sentence"], "query": t["query"],
        "sink": has_sink, "tab": t.get("tab"), "columns": [pretty(n) for n in headers_for(t)[:-1]] if has_sink else [],
        "sheet": {"name": t["tab"], "headers": headers_for(t)} if has_sink else None,
        "samples": samples(t),
    }


def samples(t: dict) -> list[dict]:
    s = t.get("samples", [])
    if s == "job":
        from app.demo import SAMPLES
        return [{k: v for k, v in e.items() if k != "fields"} for e in SAMPLES]
    return s


def needs(t: dict, a: dict) -> list[str]:
    out = ["google"]
    if t.get("sink", True):
        sink = a.get("sink", "sheets")
        out.append("google" if sink == "sheets" else sink)
    notify = a.get("notify", "slack")
    if notify != "none":
        out.append(notify)
    return list(dict.fromkeys(out))


def _ask(text_: str) -> str:
    return f"<ASK: {text_}>"


def _id(step: str) -> str:
    return "{{ run.workflow_version_id }}:{{ trigger.message.id }}:" + step


def _effect(step_id: str, type_: str, provider: str, params: dict) -> dict:
    return {"id": step_id, "type": type_, "credential": CRED[provider], "params": params,
            "idempotency_key": _id(step_id), "retry": dict(RETRY), "on_error": "fail_run"}


def build_spec(template_id: str, answers: dict, credentials: dict) -> dict:
    """A complete workflow for this template and these answers. Raises TemplateError for an unknown template, an
    unknown choice, or an app that is not connected yet. A blank answer (a sheet link, a channel) becomes an <ASK:> that
    the workspace asks about later, so someone can build first and fill in after."""
    t = BY_ID.get(template_id)
    if t is None:
        raise TemplateError("template.unknown", "There is no such template.")
    has_sink = t.get("sink", True)
    sink = str(answers.get("sink") or "sheets")
    notify = str(answers.get("notify") or "slack")
    if has_sink and sink not in SINKS:
        raise TemplateError("template.bad_choice", "Pick Google Sheets, Airtable or Notion to save to.")
    if notify not in NOTIFIES or (not has_sink and notify == "none"):
        raise TemplateError("template.bad_choice", "Pick Slack, Discord or Telegram to be told in." if not has_sink
                            else "Pick Slack, Discord, Telegram or nowhere to be told in.")
    have = {c["provider"] for c in credentials.values() if c.get("status") == "healthy"}
    missing = [p for p in needs(t, {"sink": sink, "notify": notify}) if p not in have]
    if missing:
        raise TemplateError("template.needs_connections", "Connect these apps first: " + ", ".join(missing), missing=missing)

    a = {k: str(v).strip() for k, v in answers.items() if v is not None}
    query = a.get("query") or t["query"]
    steps: list[dict] = []
    if t.get("schema"):
        steps.append({"id": EX, "type": "ai.extract",
                      "params": {"input": "Subject: {{ trigger.message.subject }}\nFrom: {{ trigger.message.sender }}\n{{ trigger.message.snippet }}",
                                 "schema": t["schema"], "defaults": t["defaults"], "cache_key": "{{ trigger.message.id }}"},
                      "retry": {"max": 2, "backoff": "exp", "base_s": 5}, "on_error": "continue_with_defaults"})
    cols = t.get("columns", [])
    if has_sink and sink == "sheets":
        n = len(cols) + 1
        steps.append(_effect("save_row", "sheets.upsert_row", "google", {
            "spreadsheet_id": sheet_id(a["spreadsheet_id"]) if a.get("spreadsheet_id") else _ask("Which Google Sheet? Paste its link."),
            "range": f"{t['tab']}!A:{col_letter(n)}", "key_column": col_letter(n), "key": "{{ trigger.message.id }}",
            "values": [c["value"] for c in cols] + ["{{ trigger.message.id }}"]}))
    elif has_sink and sink == "airtable":
        steps.append(_effect("save_row", "airtable.upsert_record", "airtable", {
            "base_id": a.get("base_id") or _ask("Which Airtable base? Paste its link."),
            "table": a.get("table") or t["tab"], "key_field": "Message ID", "key": "{{ trigger.message.id }}",
            "fields": {pretty(c["name"]): c["value"] for c in cols}}))
    elif has_sink and sink == "notion":
        title = next((c for c in cols if c["name"] == t.get("title_column")), cols[0])
        steps.append(_effect("save_row", "notion.create_page", "notion", {
            "database_id": a.get("database_id") or _ask("Which Notion database? Paste its link."),
            "title": title["value"], "fields": {pretty(c["name"]): c["value"] for c in cols if c is not title}}))
    if notify == "slack":
        steps.append(_effect("notify", "slack.post_message", "slack", {"channel": a.get("channel") or _ask("Which Slack channel?"), "text": t["message"]}))
    elif notify == "discord":
        steps.append(_effect("notify", "discord.post_message", "discord", {"text": t["message"]}))
    elif notify == "telegram":
        steps.append(_effect("notify", "telegram.send_message", "telegram", {"chat_id": a.get("chat_id") or _ask("What is your Telegram chat number?"), "text": t["message"]}))

    trigger = {"id": "t_gmail", "type": "gmail.new_message", "credential": CRED["google"],
               "params": {"query": query, "poll_interval_s": 120}, "event_key": "{{ message.id }}"}
    chain = ["t_gmail"] + [s["id"] for s in steps]
    saved = f" and save it to {SAVED_AT[sink]}" if has_sink else ""
    told = f", then tell you in {TELL[notify]}" if notify != "none" else ""
    return {"schema_version": "1.0",
            "meta": {"name": t["title"], "created_by": "template",
                     "plain_summary": f"When a matching email arrives, read it{saved}{told}. Nothing happens twice for the same email."},
            "trigger": trigger, "steps": steps,
            "edges": [{"from": x, "to": y} for x, y in zip(chain, chain[1:])]}


# ---- the brain's retriever (unchanged behaviour) ---------------------------------------------------------------------

def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-z]+", s.lower()))


def retrieve(request: str, k: int = 2) -> list[dict]:
    w = _words(request)
    scored = sorted(((len(w & t["keywords"]), t) for t in TEMPLATES), key=lambda x: -x[0])
    return [t for n, t in scored[:k] if n > 0]


def samples_for(text_: str) -> list[dict]:
    """Sample emails for the closest template, so a workflow can be rehearsed without sending real mail."""
    for t in retrieve(text_, 1):
        s = samples(t)
        if s:
            return s
    return []


def hints(request: str) -> str:
    found = retrieve(request)
    if not found:
        return ""
    lines = [f'- "{t["sentence"]}" became: {t["hint"]}' for t in found]
    return "\n\nSIMILAR REQUESTS (shape hints only; build what the person actually asked for):\n" + "\n".join(lines)
