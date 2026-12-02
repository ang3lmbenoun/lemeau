# Plan: from dev build to real users (Colaberry and LinkedIn connections)

Status: planned, not started. Decided 2026-11-30. Goal: real people use Lemeau and give feedback. Public LinkedIn page = product page + demo.

## Stage 1: showcase (no real user data)
- Screenshots, short screen recording, the story (reliability + rehearsal before go-live).
- Demo mode: sample emails, no Gmail connection, so anyone can try it safely.
- Pass: a stranger can try the demo in under 2 minutes without signing in to Google.

## Stage 2: invite-only alpha (5 to 20 people you know)
Blockers to fix first, in this order:
1. Login on every endpoint (workflows, runs, credentials, rehearse). Today they use the single configured owner.
2. Per-user data: credentials, workflows, runs, triggers scoped to the signed-in user (schema already has user_id).
3. Redis-backed rate limit and login throttle (in-memory resets on restart).
4. AI provider decision: free Google AI Studio prompts may be used by Google. Use fake or own data only on free tier; move to a paid key before other people's email goes through it. (Conflicts with the free-tiers-only rule: decide which wins.)
5. Privacy policy + terms page (we handle Gmail data); one-click disconnect and delete-my-data.
6. Hosting on Render with HTTPS; check current free-tier limits (free database expiry, sleeping web service).
7. Google consent: app is In production but unverified, so users see an "unverified app" warning and a 100-user cap. Companion pre-briefs the warning screen.
8. Feedback loop: in-app "tell me what confused you" box; log every "what does X mean" as a bug.
- Pass: 3 non-developers finish the first workflow from signup to a successful run with only the chat (the Phase 4 success test).

## Stage 3: public signup (only if people ask for it)
- Gmail is a restricted Google scope: public use beyond 100 users needs Google verification and likely a paid security assessment. Verify against Google's current OAuth verification page before committing.
- Billing, teams, support: out of scope until Stage 2 shows demand.

## Order of work
Canvas + rehearsal UI (Phase 3) -> blockers 1-3 -> Stage 1 demo -> blockers 4-8 -> invite people.


## Progress (2026-12-01)
- Demo mode built: `LEMEAU_DEMO=true` shows "Try the demo" on the sign-in screen. A guest gets Nora, a ready job tracker and 4 sample emails; rehearsal only (no activate, no Google/Slack connect, no live AI). The AI reading step answers from a fixed table. Guests expire after `LEMEAU_GUEST_HOURS` and cascade-delete; capped by `LEMEAU_MAX_GUESTS` and 10 sessions per address per hour.
- Privacy and terms pages (`#privacy`, `#terms`), in-app feedback box (stored in the `feedback` table), and Delete my data (Settings, `DELETE /auth/me`) are in. Set `VITE_CONTACT_EMAIL` at build time to show a contact line. The texts are plain-language drafts; read them before a public launch.
- Still open: Redis-backed rate limits (current limits reset on restart and are per process), hosting on Render with HTTPS, Google consent screen out of Testing, an email path that works on Render (SMTP ports are blocked there).
