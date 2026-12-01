# Lemeau build plan

Sizes: S = 1-3 focused days, M = 4-8, L = 9+. One phase open at a time.

## Phase 1: Runner (no companion, no canvas) - L
Status 2026-11-29 (open phase):
- Docker stack confirmed on Angel's machine: /health/db returns ok (Postgres, Redis, API, worker, scheduler up).
- Done and tested against real Postgres (66 tests): task 1 migrations (0001 schema, 0002 leases/credential refs), task 4 spec + validator + expression evaluator, task 5 run engine core (ingest + dedupe, leases with fencing, crash resume, retries by error class, auth never loops, crash-loop guard, continue/skip policies, conditional edges, idempotency-key reuse).
- Engine acceptance checks 2, 3, 4, 5 are proven with fakes (duplicate email, worker killed mid-run, forced 429, revoked Google access). They still have to be proven against the real apps.
- Known gaps in the engine: lease heartbeat runs between steps only (a single step longer than lease_s needs a heartbeat thread); no Celery wiring yet (work_once is not called by the worker); rehearsal mode not built (Phase 3).
- Done and tested (83 tests): task 2 Google half: connect flow (/oauth/google/start + callback, signed state), Fernet-encrypted credentials, access-token refresh with margin, invalid_grant -> needs_reconnect, refresher hook for the engine, /credentials health endpoint (no secrets). Slack token storage still to do. Tested with a mocked Google; the real consent round trip is Angel's check.
- Next: real nodes (Gmail poller, Sheets upsert, Slack post with metadata dedupe) behind the same handler interface, Celery wiring + reaper schedule, Google OAuth + encrypted credentials, minimal API, structured logging config.
Tasks
1. Compose stack: api, worker, scheduler, postgres (pgvector), redis. Alembic migrations for users, credentials, workflows, workflow_versions, trigger_events, runs, run_steps.
2. Credentials: Google OAuth (Gmail readonly + Sheets), Slack token, encrypted at rest, connect/callback endpoints.
3. Nodes: gmail.new_message (history poller), schedule.cron, sheets.upsert_row, slack.post_message, ai.extract, flow.branch, postgres.query.
4. WorkflowSpec Pydantic model, validator, restricted expression evaluator.
5. Run engine: step state machine, retries, leases, idempotency, reaper.
6. Minimal API: create workflow from JSON, activate, list runs, show steps.
7. Structured logs with run_id on every line.
Acceptance (all five must pass)
- Workflow #1 runs on a real Gmail account: correct row, correct Slack message.
- Same email twice: exactly 1 row, 1 Slack message.
- kill -9 the worker mid-run: run resumes after lease expiry, no duplicates.
- Forced 429 from Sheets: retries with backoff, passes, attempts visible in run_steps.
- Revoke Google access: run ends needs_user with error_code=google.invalid_grant, never stuck in running.

## Phase 2: Companion + Profile - M
Status 2026-11-29 (open phase): slice 1 done (migration 0004, login with sessions, companion + profile API, 158 tests passing). Slice 2 done (prompt assembler, snapshot tests, plain-language lint). Slice 3 done (POST /chat streaming over SSE, history, novice replies linted before display, 181 tests). Portraits ava_01, f_02, f_03, m_01, m_02, m_03 are in Design/. Live chat checked on NVIDIA (mistral-small-3.1-24b-instruct, ~20 s). Slices 4 and 5 done in code (web app in web/: login, companion builder, scripted onboarding, SSE chat with companion states, Simpler / More detail control, pages for dashboard, workflows, runs, connections; 190 backend tests, 5 web tests). Remaining for acceptance: Angel's visual check against Design/Mock UI .png, the -Level c comparison, and the companion visibly changing state while a reply streams.
1. Companion builder UI (look parts, name, tone) saved to companions.
2. Onboarding conversation (9 questions) into user_profiles, known_terms.
3. Prompt assembler with snapshot tests.
4. Chat endpoint with SSE streaming.
5. Rive or layered-SVG rig with 5 states: idle, thinking, pointing, worried, celebrating.
6. "Explain simpler / give me details" control writing back to profile.
Acceptance
- Bakery profile vs data-analyst profile, same question: different vocabulary, novice answer passes banned-term lint.
- Changing tone or known_terms changes only the intended prompt blocks (snapshot test).
- Profile survives logout/login and appears in the assembled prompt.

## Phase 3: One Brain + Canvas + Rehearsal - L
1. LangGraph graph with Postgres checkpointer and interrupt-based confirmation.
2. Tools: propose_workflow, validate, activate_workflow, check_connection, read-only getters.
3. RAG ingestion: node cards, templates, workflow summaries, resolved failures. Reuse CareBoard ingest/retrieve.
4. React Flow canvas with custom glass nodes and redrawn app marks. Canvas renders the spec.
5. Companion overlay: focus_node_id pointing, speech bubble, risk callouts from validator warnings.
6. Rehearsal mode: runs.mode, preview() on every node, last-5-events replay, plain-words report, activation gate.
7. Build workflows #1, #2, #3 and the bakery workflow from sentences.
Acceptance
- One sentence produces a valid workflow #1 spec, a plain-language preview, a rehearsal report, and after one confirmation an active workflow, with zero canvas interaction.
- Injected bad node type is repaired in 2 tries or she asks one clarifying question.
- Confirmation survives page refresh.
- Same sentence from two profiles: different questions and previews, identical specs.
- Rehearsal causes zero writes and zero sends (verified by checking the target Sheet and Slack).

## Phase 4: Adaptive Help and Trust - M
1. Error taxonomy rule table, ErrorFacts builder, explain node, novice lint with template fallback.
2. Remediation: re-run, reconnect flow, pause dependents, queue and replay.
3. run_history ingestion; "last time..." recall.
4. Notification center plus email fallback.
5. Send-approval flow and trust ladder.
6. Observed tech-level updater and known_terms growth.
7. Success-test protocol.
Acceptance (gate for v1)
- 3 real non-tech users (not developers, not Angel) each complete the bakery workflow using only the chat. Facilitator may not touch the keyboard or explain terms.
- 3 of 3 complete, 0 canvas drags, 0 banned-term hits in shown messages, each passes the Google consent screen using the companion's pre-brief, median time under 20 minutes (starting thresholds, adjust after user 1).
- Induced failure (revoked Google access): each user recovers through the companion's button without asking for help.
- Any "what does X mean" about a node/webhook/JSON word is logged as a bug.

## Real users (see docs/REAL_USERS.md): planned after the canvas, before inviting anyone

## Skip in v1
Billing, teams, roles, sharing. More than 7 node types, marketplace, n8n/Zapier import. Webhook authoring UI. Gmail Pub/Sub push. Public Google verification. Generative avatar art, voice, 3D. Drag-to-wire edge editing. Loops, sub-workflows, parallel fan-out, agent node. Cross-user learning. Version diff UI, import/export. Autonomous third-party sends.


### Phase 1 status update (2026-11-29)
Done: Gmail poller, Sheets upsert, Celery tasks + beat schedule, workflow API (create/activate/pause/list, runs), workflow #0 JSON in docs/workflows/. 102 tests pass. Next: run workflow #0 against real Gmail and Sheets, then Slack node, ai.extract, heartbeat thread, and the five acceptance checks on real apps.

### Phase 1 status update (2026-11-29, evening)
Workflow #1 (Gmail -> AI extract -> Jobs sheet -> Slack) ran on the real accounts: extracted Northwind Analytics / Data Analyst / interview, one row, one Slack message. The first AI call timed out (network.unreachable) and the retry succeeded, so the retry path also ran for real.
Acceptance on real apps: 1 pass, 2 pass, 3 pass (worker killed in both the Sheets and the Slack window, no duplicates), 4 pass (injected 429, three attempts visible), 5 half proven (real revoked access detected by the poller, credential needs_reconnect; the in-run needs_user path is proven only with fakes). Decision: stop there, not worth more rounds of manual timing.
Open items: Google consent screen must move out of Testing before 2026-12-06 (refresh token expires); AI free tier (NVIDIA) is for development only; heartbeat thread for long steps; rehearsal mode is Phase 3; API has no login yet (localhost only).

### Phase 3 status update (2026-11-30)
Done: brain (sentence -> validated WorkflowSpec, <=2 repairs, <ASK:> questions); Build screen with spec rendered as cards, plain-words step descriptions, companion pointing at the first open step, risk/warning callouts from validator warnings, "connect Google/Slack first" notice linking to Connections; rehearsal (backend + Rehearse button, plain-words report, Turn it on only after a pass, activation gate); proposal + answers saved server-side (brain_drafts, migration 0007) so a refresh or another device restores it; four starter sentences (job tracker #1, invoice log, urgent email alert, bakery orders) and keyword retrieval of matching shapes into the brain prompt.
Decided against (see DECISIONS.md): LangGraph + Postgres checkpointer, vector RAG, React Flow canvas. Not built: companion chat calling propose/activate as tools (the Build screen is the one path); different questions/previews per profile (specs are identical by design because the brain does not see the profile).
Angel's check: run migration 0007, build the web + api images, build the four starters from their sentences against real Gmail/Sheets/Slack, rehearse, then turn one on.


## Workspace (Phase 3.5) status
Done: Lems catalog, full-screen Workspace (add, search, configure, reorder, remove, save as new version, rehearse), Ask Nora to fix, AI Agent Lem + Connect your own AI model, lightning links, run strip. Not done: webhook, schedule, branch and postgres Lems; email alerts (Phase 4); agent tools.

## Phase 4 progress (2026-12-01)
Done: item 1 in part (error taxonomy table with plain-words text, a test that bans technical words; no AI explain node yet), item 4 (notification center in the bell, one message per failed live run, email through SMTP when SMTP_* is set, at most one email per workflow per hour). Login on every endpoint and per-user data (Stage 2 blockers 1 and 2) are done.
Not done: remediation buttons that re-run or pause dependents (items 2), run_history recall (3), send-approval and trust ladder (5), observed tech-level updater (6), success-test protocol (7). Redis rate limit (blocker 3) still pending.
To turn on email: set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM in .env and restart api and worker. Use an app password, never your normal password.
