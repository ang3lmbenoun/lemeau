# Hosting

## Now: local Docker
docker compose: web, api, worker, scheduler, postgres (pgvector), redis. Note a laptop sleeps, so scheduled runs miss while it is asleep. Fine for development, not for 24/7.

## 24/7: Render
Render covers every piece of the stack as of 2026-11-28 (vendor docs):
- Web service: api and web (Docker supported, render.yaml blueprint).
- Background workers: Celery worker and scheduler/pollers. No free tier for workers, they start at the Starter paid plan.
- Render Postgres with pgvector for vectors and the LangGraph checkpointer. Free Postgres expires after 30 days and caps at 1 GB. Use a paid instance for anything real.
- Render Key Value (Redis-compatible, Valkey) as the Celery broker.
- Stable HTTPS URL for Google OAuth redirects.

Checks before committing to Render:
1. Confirm the pgvector extension can be enabled on the chosen Postgres plan.
2. Price one web service + two workers + Postgres + Key Value.
3. Confirm backups and point-in-time recovery on the chosen tier.
4. Deploy a hello-world compose-equivalent (api + worker + redis) and kill the worker once to see how it restarts.

Move to Render after Phase 1 passes. Not before.
