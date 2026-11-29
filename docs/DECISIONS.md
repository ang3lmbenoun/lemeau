# Decisions log

## 2026-11-18
- Product name: Lemeau. Folder: C:\dev\Lemeau_automation. Python package name: lemeau.
- One companion with three powers (plan, remember, fix). Not three characters.
- Workflow JSON is the single contract between companion, canvas and runner.
- LangGraph runs the companion's reasoning. A deterministic Celery runner runs user workflows.
- Stack: React + React Flow, FastAPI, Postgres + pgvector, Redis, Celery, LangGraph, Claude, Docker.

## 2026-11-28
- Differentiators (the bet): failure as conversation, vocabulary ledger (known_terms), trust ladder, never-silent runs with credential health, rehearsal mode.
- Defaults accepted:
  1. Bakery orders arrive as notification emails or Google Form rows (Gmail / Sheets polling trigger).
  2. One hosted instance for testers. Google OAuth client stays in Testing status, testers added as test users.
  3. Companion drafts every send. User approves each one until they change the trust setting.
- Docker for development. Render for the always-on host (no Fly.io account).
- Rehearsal mode added to Phase 3.
- A visual mock comes before code.
- First user: Angel, on her own machine.

## 2026-11-29
- Mock: Screen 1 frozen (canvas + Ava panel, rehearsal passed). Prompts for screens 2-4 saved in docs/MOCK_PROMPTS.md, parked.
- Angel chose to start building. Phase 1 (runner) opens now. Gate rule unchanged: no companion art, canvas or LangGraph code until workflow #1 passes the five Phase 1 checks.
- Sandbox has no Docker. Compose files are written but unrun here; logic is tested against a real embedded Postgres. Angel runs `docker compose up` on her machine to confirm.
- Found by the first validator test run: workflow #1 used `trigger.message.from`, and `from` is a Python keyword, so the expression parser rejects it. Renamed the Gmail message field to `sender` (spec, fixture and ARCHITECTURE.md updated). Rule: node output fields may not be Python keywords.
- Schema deviation: runs uses UNIQUE (trigger_event_id, mode), not UNIQUE (trigger_event_id), so rehearsal can replay an event that already has a live run while a second live run for the same event is still blocked.
