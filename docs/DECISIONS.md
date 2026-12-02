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
- Migration 0002 adds runs.lease_owner, runs.claim_count, runs.available_at and credentials.ref (+ unique(user_id, ref)). lease_owner fences out slow workers, claim_count stops crash loops, available_at schedules retries, ref lets spec credential names (cred_google_main) resolve to rows.
- Engine rules: retries are scheduled by re-queueing the run (never by sleeping in a worker); effects must be idempotent at the target as well as keyed in run_steps; a run whose workers keep dying fails with engine.crash_loop after max_claims; paused workflows keep their queued runs but nothing executes until they are active again.
- ai.extract takes params.defaults, used when on_error is continue_with_defaults. Workflow #1 now carries defaults (company/role "(unknown)", status "other").
- DB password is now written once (POSTGRES_PASSWORD) and the URL is built from parts. Cause: a password with $ % ! @ broke the single DATABASE_URL.
- Google OAuth: External audience, Testing status, Angel is the only test user. Scopes: gmail.readonly + spreadsheets (+ openid email for the account label). No send/modify scopes. Refresh tokens expire after 7 days in Testing (confirmed by Google support replies); credentials.expires_at stores issued+7d so the UI can warn. Plan: switch to In production (unverified, personal use) after the acceptance checks.
- Single-user dev mode: connections belong to the user whose email is LEMEAU_OWNER_EMAIL. Real login comes later. No PKCE yet (confidential web client with state + secret).

## 2026-11-29 (real nodes, Celery, workflow API)
- Gmail trigger polls a time window `({query}) after:{cursor-600s}` instead of using history ids. The engine's unique (workflow_id, event_key) absorbs the overlap, so a missed poll or Gmail's search delay costs nothing and there is no history id to expire. Cursor lives in `trigger_state` (migration 0003). No backfill: the cursor starts at activation time.
- One Google credential (`cred_google_main`) covers Gmail and Sheets.
- Sheets writes use `valueInputOption=RAW` so a value like `=HYPERLINK(...)` is stored as text. The key value must equal the value written in the key column, or the row could never be found again.
- Compose publishes API and Postgres on 127.0.0.1 only. The API has no auth yet.
- Celery beat: `lemeau.work_runs` every 5s, `lemeau.poll_triggers` every 30s (each workflow polls on its own `poll_interval_s`).
- The workflow API refuses node types without a real handler (`IMPLEMENTED_NODES`), so a workflow cannot be activated and then fail on its first run.
- Slack: bot token from .env is verified with auth.test and stored encrypted as `cred_slack_main` (POST /credentials/slack/connect). Posts carry metadata with the idempotency key; before posting we read the last 24h / 200 messages of the channel and skip if the key is there. If the history cannot be read (missing scope, bot not in channel) the step stops with needs_user rather than posting blind. Needs scopes chat:write, channels:read, channels:history. The auth-refresh hook only acts on Google credentials.
- Auth failures: the refresh hook now raises its own error. A 401 followed by a failed refresh ends the run needs_user with the refresh's code (google.invalid_grant) and marks the credential needs_reconnect. A transient refresh failure is retried like any transient error. The Gmail poller refreshes once on a 401 and retries before recording the failure.
- Test-only switches (all default 0, never leave on): LEMEAU_DEBUG_STEP_DELAY_S (pause after a step acts, before it saves), LEMEAU_DEBUG_BEFORE_STEP_DELAY_S (pause before a step runs), LEMEAU_DEBUG_SHEETS_429_COUNT (first N Sheets requests get a fake 429).
- ai.extract: Anthropic Messages API through httpx, answer forced through one tool whose schema is the workflow's `schema`; email text is wrapped as untrusted data, truncated to 4000 chars, and the result is validated (types, enum members) before use. Bad output gets one retry, then the step's on_error policy (workflow #1 uses continue_with_defaults). Key comes from ANTHROPIC_API_KEY in .env; a bad key or empty credit balance stops the run as needs_user. "claude-haiku" in a spec resolves to ANTHROPIC_MODEL (default claude-haiku-5-5). `cache_key` is accepted but unused: finished steps are never re-run, so there is nothing to cache yet.
- Slack text is escaped (& < >) and link_names is off, so text built from emails cannot ping @channel or mention people.
- AI providers: ai.extract runs through Anthropic or any OpenAI-style endpoint, chosen by AI_PROVIDER (anthropic | nvidia). NVIDIA's free hosted tier is for prototyping (NVIDIA's FAQ says production needs an AI Enterprise licence), so it is the development default only. Model names on build.nvidia.com get retired, so NVIDIA_MODEL is a setting and a 404 stops the run as needs_user with the setting's name. A spec's model "claude-haiku" means "use the configured default". AI calls time out at 40s, under the 60s run lease.

## Phase 2, slice 1: login, companion, profile (2026-11-29)
- Passwords: scrypt from the standard library (no new dependency); minimum 10 characters. Sessions are server-side rows; only the SHA-256 of the token is stored. Cookie is HttpOnly + SameSite=Lax; a Bearer header is also accepted for curl and PowerShell.
- Login throttle: 5 failures per email per 15 minutes, in memory (resets on restart). Fine for one local instance; move to Redis before hosting.
- Registering with an email whose row already exists without a password (created by the Google connect flow) claims that row, so existing Google/Slack connections stay with the same user.
- Phase 1 endpoints (/workflows, /runs, /credentials, OAuth) are NOT behind login yet. They stay localhost-only until the web app exists; locking them is a tracked gap.
- Profile text fields are flattened to one line and length-limited on the way in, because they are later placed inside prompts. Prompt assembler (slice 2) will still quote them as data.
- Defaults: send_policy=ask_always, explain_depth=short, effective tech level with no signal = novice (safest vocabulary).
- Not done yet: profanity filter on the companion name (UI slice).

## Phase 3 slice 1: rehearsal mode (2026-11-30)
- Rehearsal runs reuse the real engine with `runs.mode='rehearsal'`. Nodes with an effect (sheets, slack) run a pure PREVIEW from `app/previews.py`; nodes without an effect (ai.extract) run for real; an effect node with no preview aborts with `rehearsal.no_preview`.
- Events: recent real events (max 5) or supplied payloads, copied as trigger events keyed `rehearsal:{id}:{i}` so live dedupe is untouched.
- Report is plain words ("N rows would be added", "none were sent"). A rehearsal passes only if every run succeeded.
- Activation requires a passed rehearsal for the current version (`LEMEAU_REQUIRE_REHEARSAL`, default true). A new version resets the gate.

## AI provider: Gemini (Google AI Studio) added (2026-11-30)
NVIDIA's free model list kept changing (model_not_found). `AI_PROVIDER=gemini` uses Google's OpenAI-compatible endpoint for chat and ai.extract with GEMINI_API_KEY / GEMINI_MODEL (default gemini-3.5-flash-lite for chat and the brain (gemini-3.8-flash returned 5xx twice on the brain call, 2026-11-30) (2.5 was shut down 2026-10-16; check ai.google.dev/gemini-api/docs/deprecations when a model_not_found appears)). Same code path as NVIDIA; native tool calling is expected to work. Free-tier limits apply and may use data for training, so dev only.

## Phase 3 slice 2: the brain (2026-11-30)
`POST /brain/propose {message}` (login required, rate limited): the model returns a WorkflowSpec as JSON (response_format json_object, no tool calling), Lemeau parses and validates it with the normal validator, and sends exact problems back for up to 2 repairs. Unknown details come back as `<ASK: ...>` and are listed in `needs`. Credential-missing/unhealthy errors are not repaired by the model (the user must connect). Nothing is saved: the app shows the proposal, the user confirms, then POST /workflows creates it. Needs AI_PROVIDER gemini or nvidia (Anthropic path not wired for this yet).

## Phase 3 scope decisions (2026-11-30)
- No LangGraph / Postgres checkpointer. The only thing it was for is "confirmation survives refresh", and a brain_drafts row does that with one table and no new dependency. Revisit if the companion gets multi-step tool use in chat.
- No vector RAG. With four starter templates and a handful of node cards, keyword overlap picks the right shape hint and cannot drift. Revisit when templates pass ~30.
- No React Flow canvas. v1 skips drag-to-wire editing, so a card row that renders the spec, points at the open step and shows risks does the job without a graph library.
- Workflows #2 and #3 were not defined in the docs; I picked "invoice log" and "urgent email alert" as stand-ins using only built node types. Replace the sentences in backend/app/templates.py if you meant others.

## Workspace and Lems (Phase 3.5)
- A workflow node is called a **Lem** in the UI. The spec and API keep the word "node".
- The Workspace is a linear editor (trigger, then steps in a line). No React Flow and no free-form canvas: edges are rebuilt from step order, preserving any `when` on an unchanged link. Branching Lems come later.
- Editing a saved workflow writes a new `workflow_versions` row via `PUT /workflows/{id}`. A running workflow must be paused first (409), and a new version needs a fresh rehearsal before it can be turned on.
- "Ask Nora to fix this Lem" calls `POST /brain/fix`: it returns a proposal, saves nothing, and the person applies or dismisses it.
- App marks are one-colour (currentColor) so they take Lemeau purple. Gmail, Sheets, Google, Claude, Gemini and PostgreSQL use CC0 Simple Icons paths. Slack and ChatGPT marks are hand-drawn here, not the official logos.
- AI Agent Lem uses the person's own key (Claude, ChatGPT, Gemini or any public https OpenAI-style service). Single model call, no tools yet.
- Email on failure is Phase 4. The Workspace shows it as coming soon.

## Login on every endpoint (2026-12-01)
- Every data route (workflows, runs, nodes, credentials, rehearse, activate, pause, Google connect, Slack connect) needs a signed-in session. Workflows, runs and connections are scoped to that user. Another person's workflow id returns 404.
- LEMEAU_OWNER_EMAIL no longer decides whose data is used. Data created before this change belongs to the user with that email: sign in with the same email to keep seeing it.
- Google connect now needs to be started while signed in (the browser sends the session cookie on the redirect back).

## Notifications and email (2026-12-01)
- Failed live runs (not rehearsals) become one message each. A scheduled task scans every 30 seconds, so the worker needs no change and a crash loses nothing.
- Email uses plain SMTP so any free service works. The Gmail connection stays read-only (no send scope on purpose). One email per workflow per hour.
- Error text lives in a lookup table (app/explain.py), not in an AI call: it is predictable, free and testable. Unknown codes get a safe fallback.


## 2026-12-01: public demo is a guest session, not real Gmail
Google caps unverified apps at 100 new users for life, and Gmail needs a security assessment before public use. So strangers try Lemeau through a guest session with sample data. Guests are real users rows (`is_guest`), so every route stays scoped by `user_id` and nothing needs a special code path except four guards (activate, connect, live AI, chat). The engine runs inside the API process for guests, so the demo needs no Celery worker on a free host. Real accounts stay invite-only until verification is worth the effort.
