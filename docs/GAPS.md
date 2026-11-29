# Gaps in n8n, Zapier, Make (research, 2026-11-28)

Sources are community posts, vendor docs and blogs. Several authors sell monitoring tools. Treat severity claims with care.

| # | Gap | Evidence | Lemeau answer |
|---|-----|----------|---------------|
| 1 | Runs report success while nothing happened | n8n community: green runs that did nothing. Zapier community: alerting fires only on errors, a Zap that never ran looks like a quiet day, apps silently drop webhook subscriptions | Verify the effect of each run. Dead-man watchdog for expected runs |
| 2 | OAuth expiry with no warning | n8n community: refresh token dies quietly, run marked success, reconnect works ~30 days. Users build their own credential watcher | Proactive credential probes, pause and queue on failure, one-tap reconnect |
| 3 | Debugging and error visibility | n8n: UI good for building, weak for debugging. Execution history gone fast at volume | ErrorFacts, adapted explanation, failures never auto-purged |
| 4 | No safe test, staging or version flow | n8n has no built-in staging mode or full unit-test system. JSON exports are not diff-friendly | Rehearsal mode |
| 5 | Auto-disable and lost state | Zapier turns a Zap off at 95% errors with 20+ runs in 7 days. Make stores no incomplete execution if the first module errors or storage is full | Failed events queue and replay through dedupe, never dropped |
| 6 | Plain-language builders still need technical knowledge | Practitioner reports on APIs, JSON, error handling. Activepieces calls output a draft to review, configure and test | Companion handles setup, credentials and testing in the user's words (hypothesis, validate with 3 users) |

## Differentiators
1. Failure as conversation at the user's vocabulary level (ErrorFacts, adapter, banned-term lint).
2. Vocabulary ledger: known_terms per user.
3. Trust ladder: autonomy per action type, widened by approval history.
4. Never-silent runs with credential health and missed-run watchdog.
5. Rehearsal mode.

## Rehearsal mode (spec)
- runs.mode = live | rehearsal.
- Every node executor implements execute(ctx) and preview(ctx). In rehearsal, reads are real and read-only, writes and sends return a would_do record (simulated: true).
- Event source: last N real events (default 5), fetched read-only.
- Companion reports in plain words: "This would have added 3 rows and pinged #job-search twice. Want it live?"
- Activation requires one successful rehearsal unless the user skips it.
- Open risk: Sheets and Slack previews need accurate idempotency simulation. Test against the Phase 1 duplicate checks.
