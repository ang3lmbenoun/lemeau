"""Starter requests and a tiny retriever. Each template is a sentence the brain can turn into a workflow, plus a hint about the shape.

retrieve() is plain keyword overlap on purpose: with four templates a vector index adds a moving part and no accuracy.
The matches go into the brain prompt as shape hints; they never replace what the person asked for."""
from __future__ import annotations

import re

TEMPLATES = [
    {"id": "job-tracker", "title": "Job tracker",
     "sentence": "When a job email arrives, pull out the company, role and status, add it to my Job Tracker sheet, and tell me in Slack.",
     "keywords": {"job", "jobs", "application", "applications", "interview", "recruiter", "tracker", "role"},
     "hint": "gmail.new_message -> ai.extract (company, role, status) -> sheets.upsert_row -> slack.post_message"},
    {"id": "invoices", "title": "Invoice log",
     "sentence": "When an email about an invoice arrives, pull out the vendor, amount and due date, and add it to my Invoices sheet.",
     "keywords": {"invoice", "invoices", "bill", "bills", "vendor", "receipt", "receipts", "amount", "due"},
     "hint": "gmail.new_message -> ai.extract (vendor, amount, due_date) -> sheets.upsert_row"},
    {"id": "urgent-alert", "title": "Urgent email alert",
     "sentence": "When an urgent email arrives, tell me in Slack who sent it and what the subject is.",
     "keywords": {"urgent", "alert", "important", "notify", "boss", "asap", "slack"},
     "hint": "gmail.new_message -> slack.post_message (no AI step needed)"},
    {"id": "bakery-orders", "title": "Bakery orders",
     "sentence": "When a new order email arrives, pull out the customer, the items and the pickup date, add it to my Orders sheet, and post it in my Slack orders channel.",
     "keywords": {"order", "orders", "bakery", "customer", "pickup", "cake", "cakes", "items", "shop"},
     "hint": "gmail.new_message -> ai.extract (customer, items, pickup_date) -> sheets.upsert_row -> slack.post_message"},
    {"id": "property-requests", "title": "Property requests",
     "sentence": "When a tenant emails a maintenance request, pull out the unit, the problem and how urgent it is, add it to my Requests sheet, and tell me in Slack.",
     "keywords": {"tenant", "tenants", "property", "maintenance", "repair", "unit", "landlord", "rent", "request", "requests"},
     "sheet": {"name": "Requests", "headers": ["sender", "unit", "problem", "urgency", "message_id"]},
     "hint": "gmail.new_message -> ai.extract (unit, problem, urgency) -> sheets.upsert_row (range Requests!A:E, row values in this order: sender, unit, problem, urgency, message id; key column E is the message id) -> slack.post_message",
     "samples": [
         {"id": "sample-p1", "subject": "Unit 4B sink", "sender": "Dana Cole <dana@tenant.example>",
          "snippet": "Hi, the kitchen sink in 4B is leaking under the cabinet and the floor is getting wet. Can someone come today?"},
         {"id": "sample-p2", "subject": "Hallway light", "sender": "Marcus Webb <marcus@tenant.example>",
          "snippet": "Unit 2A here. The light bulb in the hallway is out. No rush, whenever someone is around."}]},
    {"id": "social-ideas", "title": "Social post ideas",
     "sentence": "When I email myself a post idea, pull out the platform, the topic and the hook, add it to my Content Calendar sheet, and tell me in Slack.",
     "keywords": {"social", "post", "posts", "content", "calendar", "instagram", "tiktok", "linkedin", "idea", "ideas", "hook"},
     "sheet": {"name": "Content Calendar", "headers": ["sender", "platform", "topic", "hook", "message_id"]},
     "hint": "gmail.new_message -> ai.extract (platform, topic, hook) -> sheets.upsert_row (range Content Calendar!A:E, row values in this order: sender, platform, topic, hook, message id; key column E is the message id) -> slack.post_message",
     "samples": [
         {"id": "sample-s1", "subject": "Post idea", "sender": "Me <me@example.com>",
          "snippet": "TikTok idea: show how I automate a job tracker in 30 seconds. Hook: you are still copying job emails by hand?"},
         {"id": "sample-s2", "subject": "Idea", "sender": "Me <me@example.com>",
          "snippet": "Idea: why every small shop needs an order sheet. Keep it simple, no jargon."}]},
]


def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-z]+", s.lower()))


def retrieve(request: str, k: int = 2) -> list[dict]:
    w = _words(request)
    scored = sorted(((len(w & t["keywords"]), t) for t in TEMPLATES), key=lambda x: -x[0])
    return [t for n, t in scored[:k] if n > 0]


def samples_for(text_: str) -> list[dict]:
    """Sample emails for the closest template, so a workflow can be rehearsed without sending real mail."""
    for t in retrieve(text_, 1):
        if t.get("samples"):
            return t["samples"]
        if t["id"] == "job-tracker":
            from app.demo import SAMPLES
            return [{k: v for k, v in e.items() if k != "fields"} for e in SAMPLES]
    return []


def hints(request: str) -> str:
    found = retrieve(request)
    if not found:
        return ""
    lines = [f'- "{t["sentence"]}" became: {t["hint"]}' for t in found]
    return "\n\nSIMILAR REQUESTS (shape hints only; build what the person actually asked for):\n" + "\n".join(lines)
