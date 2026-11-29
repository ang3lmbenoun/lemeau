# Lemeau architecture

## Components
- web: React + React Flow. Chat, canvas, companion overlay.
- api: FastAPI, REST + SSE. Hosts the LangGraph brain as a module. Auth, workflow CRUD, OAuth callbacks.
- worker: Celery. Executes runs. The only component that calls external apps.
- scheduler: Celery beat and pollers: cron triggers, Gmail history poller, OAuth refresh and health jobs, stuck-run reaper, missed-run watchdog.
- postgres: system of record (+ pgvector, + LangGraph checkpointer).
- redis: queue broker, locks, rate limits. No durable state.

## Invariants
- Every user-data table carries user_id. Single instance, multi-user schema from day one.
- The LLM emits only a validated WorkflowSpec. It never calls external apps.
- Brain side-effect tools: propose_workflow, activate_workflow, retry_run, request_reconnect, check_connection. Everything else read-only.
- Workflow versions are immutable. Runs pin to a version.
- Secrets never enter prompts, logs or vectors.
- LangGraph runs the companion. The deterministic runner runs user workflows.

## Schema
users(id, email unique, created_at)
user_profiles(user_id pk, profile jsonb, tech_level_declared, tech_level_observed, known_terms text[], version, updated_at)
companions(id, user_id unique, name, tone, tone_notes, avatar jsonb, created_at)
workflows(id, user_id, name, status[draft|active|paused|error], current_version_id, created_by, created_at)
workflow_versions(id, workflow_id, version, spec jsonb, plain_summary, spec_hash, created_at, unique(workflow_id, version))
trigger_events(id, workflow_id, event_key, payload jsonb, received_at, unique(workflow_id, event_key))
runs(id, workflow_id, version_id, trigger_event_id unique, mode[live|rehearsal], status[queued|running|succeeded|succeeded_with_warnings|failed|needs_user|cancelled], started_at, finished_at, lease_until, error_code, error_facts jsonb, explained_at)
run_steps(id, run_id, step_id, attempt, status, input jsonb, output jsonb, simulated bool, idempotency_key, error_code, error_raw jsonb, started_at, finished_at, next_retry_at, unique(run_id, step_id, attempt))
  unique index on run_steps(idempotency_key) where status='succeeded' and simulated=false
credentials(id, user_id, provider, account_label, scopes text[], secret_enc bytea, key_id, status[healthy|expiring|needs_reconnect|revoked], expires_at, refresh_token_issued_at, last_verified_at, last_error jsonb)
chunks(id, user_id null, collection[node_docs|templates|user_workflows|run_history|user_facts], source_id, content, metadata jsonb, embedding vector(1024), created_at) with hnsw cosine index and index on (user_id, collection)
messages(id, user_id, thread_id, role, content, payload jsonb, created_at)
notifications(id, user_id, run_id, kind, channel, delivered_at, acked_at)
audit_log(id, user_id, actor, action, target, detail jsonb, at)
Encryption: Fernet or AES-GCM, key from env/secret manager, key_id for rotation.

## Profile schema (user_profiles.profile)
preferred_name, work_summary, domain, pain_points[], tools[], first_goal, send_policy[ask_always|ask_first_time|never_ask], explain_depth[short|steps|full], known_terms[], signals{asked_what_is[], used_terms[]}.
Onboarding (9 questions): name; what you do all day; time you wish back; scenario question for tech level (spreadsheet stops updating: ask someone / look at settings / check the connection yourself); words you know (spreadsheet, API, webhook, JSON, SQL, OAuth, cron); tools you use; first thing off your plate; ask before sending to customers; how much detail on failure.
Vocabulary rules: novice uses only known_terms and describes causes by what the user sees. comfortable allows terms with a one-clause gloss. technical/expert uses exact terms, codes, timestamps.
Observed level: promote after 3 consistent signals, demote at once when the user asks "what does X mean" about a known term.

## Prompt assembly (per request)
[CORE] invariants; [PERSONA] name, tone, tone_notes; [USER] profile summary; [VOCAB] rules for the effective level; [CONTEXT] retrieved chunks with source labels; [STATE] current spec or run facts.

## Brain graph (LangGraph)
START -> load_profile -> understand -> retrieve -> route
build: plan_workflow -> validate (repair up to 2) -> preview_in_words -> rehearse -> INTERRUPT(confirm) -> save_version -> activate -> celebrate
fix: load_run_facts -> classify_error -> choose_remediation -> (auto_safe: act | needs_user: explain -> INTERRUPT(button) -> act) -> explain
explain, chat: read-only tools.
validate is deterministic: schema, node types exist, credentials exist and healthy, acyclic, send nodes carry an approval policy matching send_policy, expressions parse.
Stream astream_events over SSE and map graph node names to thinking labels.
Message payload: {text, state, focus_node_id, actions[]}. Overlay positions via React Flow flowToScreenPosition.

## RAG
Reuse CareBoard ingest(doc, metadata) and retrieve(query, filters, k) (interface assumed, adjust to the real code). Profile is injected deterministically, retrieval supplies history. Filter user_id in (null, current) and collection by intent. k=6, recency re-rank for run_history.

## Error adapter
1. Rule table maps raw error to error_code (google.invalid_grant, google.401, http.429, http.5xx, sheets.not_found, sheets.permission_denied, slack.channel_not_found, slack.token_revoked, pg.connection_refused, timeout, unknown).
2. ErrorFacts built without an LLM: {code, app, cause_plain, auto_fixable, safe_to_retry, user_action, technical_detail, occurred_at, retried, dedupe_held, outcome}.
3. explain renders ErrorFacts for the profile and may not add facts.
4. Novice lint: banned terms (OAuth, 401, JSON, webhook, API, token, endpoint, status code, payload) minus known_terms. On a hit regenerate once, then fall back to a template.
Explain prompt: "You are {name}. Tone: {tone}. Use ONLY the facts in ERROR_FACTS. Reader: {profile_summary}. Allowed vocabulary: {vocab_rules}. Always say whether anything was lost or duplicated, what you already did, and offer exactly one next action as a button label."

## Workflow spec (workflow #1)
```json
{
  "schema_version": "1.0",
  "meta": {"name": "Job replies to Sheet and Slack", "created_by": "companion",
           "plain_summary": "When a job-related email arrives, add a row to your Job Tracker sheet and post a short note in #job-search."},
  "trigger": {"id": "t_gmail", "type": "gmail.new_message", "credential": "cred_google_main",
              "params": {"query": "label:jobs OR subject:(application OR interview OR offer)", "poll_interval_s": 120},
              "event_key": "{{ message.id }}"},
  "steps": [
    {"id": "extract", "type": "ai.extract",
     "params": {"model": "claude-haiku", "input": "{{ trigger.message.subject }}\n{{ trigger.message.snippet }}",
                "schema": {"company": "string", "role": "string", "status": "enum[applied, interview, rejected, offer, other]"},
                "cache_key": "{{ trigger.message.id }}",
                "defaults": {"company": "(unknown)", "role": "(unknown)", "status": "other"}},
     "retry": {"max": 2, "backoff": "exp", "base_s": 5}, "on_error": "continue_with_defaults"},
    {"id": "sheet_append", "type": "sheets.upsert_row", "credential": "cred_google_main",
     "params": {"spreadsheet_id": "SHEET_ID", "range": "Tracker!A:G", "key_column": "G", "key": "{{ trigger.message.id }}",
                "values": ["{{ trigger.message.date }}", "{{ trigger.message.sender }}", "{{ extract.company }}", "{{ extract.role }}",
                           "{{ extract.status }}", "{{ trigger.message.subject }}", "{{ trigger.message.id }}"]},
     "idempotency_key": "{{ run.workflow_version_id }}:{{ trigger.message.id }}:sheet_append",
     "retry": {"max": 5, "backoff": "exp_jitter", "base_s": 2, "honor_retry_after": true}, "on_error": "fail_run"},
    {"id": "slack_ping", "type": "slack.post_message", "credential": "cred_slack_main",
     "params": {"channel": "#job-search", "text": "{{ extract.status }}: {{ extract.company }} ({{ extract.role }}) - {{ trigger.message.subject }}"},
     "idempotency_key": "{{ run.workflow_version_id }}:{{ trigger.message.id }}:slack_ping",
     "retry": {"max": 5, "backoff": "exp_jitter", "base_s": 2, "honor_retry_after": true}, "on_error": "fail_run",
     "risk": {"sends_to_third_party": false}}
  ],
  "edges": [{"from": "t_gmail", "to": "extract"}, {"from": "extract", "to": "sheet_append"},
            {"from": "sheet_append", "to": "slack_ping", "when": "{{ sheet_append.ok }}"}],
  "ui": {"t_gmail": {"x": 80, "y": 160}, "extract": {"x": 360, "y": 160}, "sheet_append": {"x": 640, "y": 160}, "slack_ping": {"x": 920, "y": 160}}
}
```
Logic and layout are separate (ui holds positions only). sheets.upsert_row reads the key column and updates in place when the key exists, so retries are safe. ai.extract is cached by cache_key.

## Reliability
Step states: queued -> running -> succeeded | retrying | failed | needs_user | skipped.
Retry by class: transient (429, 5xx, timeout) exp backoff with jitter, max 5, honor Retry-After. Auth (401, invalid_grant): refresh once, then credential needs_reconnect and run needs_user, no retry loops. Permission (403, not shared, channel not found): needs_user with a specific action. Permanent (400, 404): failed, explain. Unknown: one retry, then failed with raw error stored.
Dedupe: trigger unique(workflow_id, event_key); step idempotency_key reuse of succeeded output; effect-level upsert (Sheets) and ts/metadata check (Slack).
Crash safety: run lease with 15s heartbeat, reaper requeues expired leases, step output written before next step enqueues, Gmail 404 on stale history_id falls back to bounded resync absorbed by dedupe.
OAuth health: refresh tokens 10 min before expiry, daily cheap probe (Gmail getProfile, Drive about, Slack auth.test), on needs_reconnect pause dependents and queue events, replay through dedupe after reconnect. While Google OAuth stays in Testing status, refresh tokens may expire after 7 days (verify against current Google docs): warn testers on day 5.
Never silent: every run reaches a terminal status; every failed or needs_user run creates a notification (in-app, then email, never Slack for Slack workflows); missed-run watchdog fires at 2x the expected interval; scheduler heartbeat watched by a separate check; undelivered notifications stay unacked and show a banner.
