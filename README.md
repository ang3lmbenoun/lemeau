# Lemeau

An automation platform built around one custom companion. The user creates her (look, name, tone). She plans workflows, remembers the user's world, and fixes failures, in the vocabulary the user actually knows.

Success test: a non-technical person finishes their first automation only by talking to the companion.

## Docs
- docs/DECISIONS.md   decisions made, with dates
- docs/GAPS.md        what n8n / Zapier / Make get wrong, and Lemeau's five differentiators
- docs/PLAN.md        phases, acceptance checks, what to skip
- docs/ARCHITECTURE.md  components, schema, workflow JSON, brain graph, reliability rules
- docs/MOCK_BRIEF.md  screens in the visual mock
- docs/HOSTING.md     local Docker now, Render for 24/7

## Rule
One phase open at a time. No companion art, canvas or LangGraph code until workflow #1 passes the five Phase 1 checks.

## Run it (Windows, Docker Desktop)
1. Copy `.env.example` to `.env` and set the Postgres password and `SECRET_ENC_KEY`.
2. `docker compose up --build`
3. Open http://localhost:8000/health and http://localhost:8000/health/db (both should say ok).

## Run the tests (no Docker needed)
`cd backend && pip install -e ".[dev]" && pytest`

Note: the compose Postgres is published on host port 5433 (container port stays 5432) so it never collides with a Postgres you already run locally on 5432. Containers talk to each other on 5432 as usual.
