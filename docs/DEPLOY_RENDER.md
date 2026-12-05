# Deploy the public demo on Render (free)

What you get: one web service at `https://<name>.onrender.com` serving the app and the API, plus one free Postgres. Guests only (`LEMEAU_DEMO=true`, sign-up closed). No Google, no Slack, no email, no AI keys.

Free-tier facts to expect (checked 2026-12-01 against Render's docs):
- The service sleeps after 15 minutes without traffic and takes about a minute to wake. The sign-in screen already says so.
- The free Postgres expires 30 days after creation, with 14 more days to upgrade before data is deleted. Demo data is disposable. Create a new free database and redeploy when it expires.
- Outbound email ports are blocked, so failure emails do not work there. In-app notifications do.

## Steps
1. Push the repo to GitHub (a private repo is fine). Confirm `.env` is not in it: `git ls-files | findstr /i "\.env$"` prints only `.env.example`... or nothing.
2. Make a key (stays on your computer): `docker compose exec api python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
3. Render dashboard: New, Blueprint, pick the repo. Render reads `render.yaml`. It asks for two values:
   - `SECRET_ENC_KEY`: paste the key from step 2.
   - `PUBLIC_BASE_URL`: the service address, `https://<name>.onrender.com` (set it after the first deploy shows the address, then redeploy).
4. Wait for the first deploy (the web build is the slow part, several minutes).
5. Open the address. First load can take a minute.

## Pass criteria
- `https://<name>.onrender.com/healthz` returns `{"status":"ok"}` and `/api/health/db` returns `{"status":"ok","db":"up"}`.
- The sign-in screen shows "Try the demo, no sign-up". Clicking it opens Overview with a Job tracker.
- Rehearsing the Job tracker ends with "Last rehearsal passed" and 4 rows.
- Publishing says the demo can rehearse but not run live.
- Settings, Delete my data, with the typed confirmation, returns you to sign-in.

## If something fails
- Build fails on the web step: read the last 30 lines of the build log; the usual cause is a type error, which `npm run build` shows locally.
- 502 after deploy: open the service Logs. A migration error shows first. Send me that error text.
- Demo button missing: `LEMEAU_DEMO` must be `true` in the service's Environment tab.

## Limits that stay in memory
Login throttle and the demo's per-address and rehearsal limits live in the process. That is correct for one free web service. Move them to Redis only when you run more than one instance.
