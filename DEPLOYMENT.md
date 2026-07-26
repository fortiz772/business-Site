# Hosted Deployment Guide

This describes running the Personal Agent Command Center continuously on a
private cloud host (Section 14, "Hosted Mode"). It intentionally does not
prescribe one cloud provider — the app is three plain containers (`api`,
`worker`, `frontend`) plus a managed Postgres instance, so it fits any host
that can run `docker-compose.yml`-equivalent services (Fly.io, Render,
Railway, a single VM with Docker, ECS, etc.).

## What "hosted" changes vs. local

| Concern | Local (Docker Compose) | Hosted |
|---|---|---|
| Database | Postgres container, ephemeral volume | Managed Postgres (e.g. RDS, Fly Postgres, Neon) with automated backups |
| Secrets | `.env` file (gitignored) | Host's secret manager (e.g. Fly secrets, AWS Secrets Manager, Render env groups) |
| Notification providers | Mock | Gmail + Twilio (see README.md) |
| TLS | none (localhost) | Required — put the API and frontend behind HTTPS (host-provided or a reverse proxy/load balancer) |
| Worker | One `docker compose` service | A long-running process/service (not a cron job) — see "Why the worker must be continuous" below |

## Steps

1. **Provision Postgres.** Create a managed instance, note the connection
   string, and set `ACC_DATABASE_URL` to it (`postgresql+psycopg2://...`).
2. **Generate real secrets** (do this once, store only in the host's secret
   manager, never in a repo or a prompt):
   - `ACC_LINK_SIGNING_SECRET`: `openssl rand -hex 32`
   - `ACC_ENCRYPTION_KEY`: a base64-urlsafe 32-byte Fernet key —
     `python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
3. **Build and push images** for `backend/Dockerfile` and
   `frontend/Dockerfile` (set `NEXT_PUBLIC_API_BASE_URL` to the real public
   API URL as a build arg for the frontend image).
4. **Run migrations, then three services.** Run `alembic upgrade head`
   once per deploy (as a release step / one-off job — most hosts have a
   "pre-deploy command" or "release phase" hook for exactly this) before
   starting `api`. Then run `api` (`uvicorn app.main:app --host 0.0.0.0
   --port 8000`), `worker` (`python3 -m app.worker`), `frontend` (`npm run
   start`). All three need the database URL; `api`/`worker` additionally
   need whichever of the optional secrets above are configured. See
   README.md "Migrations" for how this is wired locally in Docker Compose
   (a `migrate` one-off service `api`/`worker` depend on).
5. **Put TLS in front of `api` and `frontend`** — most hosts do this
   automatically when you attach a domain.
6. **Point health checks** at `GET /health` (liveness) and `GET /ready`
   (readiness — this only returns 200 once the worker has a heartbeat and
   the database is reachable; see Section 14).
7. **Set up the scheduled briefs.** The worker process only dispatches
   already-queued notifications; morning/evening/weekly briefs are created
   by calling the Chief of Staff's `create_daily_brief` tool (or the
   equivalent internal call) on a schedule — wire that to your host's cron/
   scheduled-task feature, pointed at a small script that calls
   `app.agents.chief_of_staff.create_daily_brief_impl` for each configured
   time in `NotificationSettings`.

### Deploying the frontend to Netlify (backend elsewhere)

Netlify is a good fit for the frontend specifically — it doesn't run
persistent processes, so `api` (FastAPI), `worker` (the notification poll
loop), and Postgres still need one of the hosts above (Fly.io, Render,
Railway, a VM, etc.). This is a two-host split, not a Netlify-only
deployment.

1. **Deploy the backend first** (`api` + `worker` + Postgres) to whichever
   host you picked, following the steps above, and note its public HTTPS
   URL (e.g. `https://acc-api.example.com`).
2. **Connect the frontend on Netlify**: from the Netlify dashboard, "Add
   new site" → "Import an existing project" → point it at this repo with
   **Base directory** set to `frontend`. Netlify auto-detects Next.js via
   `@netlify/plugin-nextjs` (declared in `frontend/netlify.toml` in this
   repo — no manual build configuration needed).
3. **Set the frontend's env var** in Netlify's site settings:
   `NEXT_PUBLIC_API_BASE_URL=https://acc-api.example.com` (your backend's
   real URL from step 1). This is a build-time value baked into the
   bundle — changing it requires a redeploy, not just a restart.
4. **Point the backend back at the frontend.** On the backend host, set
   `ACC_DASHBOARD_BASE_URL` to your Netlify production URL (Netlify gives
   you something like `https://your-site.netlify.app`, or your custom
   domain) — this is what OAuth callbacks and notification links redirect
   to. If you also want Netlify's deploy-preview URLs to work against the
   same backend, add them to `ACC_EXTRA_CORS_ORIGINS` (comma-separated;
   see `.env.example`) — CORS otherwise only allows `ACC_DASHBOARD_BASE_URL`
   and will silently reject requests from any other origin, which shows
   up as a generic "Failed to fetch" in the browser, not a clear error.
5. **Update each provider's OAuth redirect URI** (Google Cloud Console,
   LinkedIn app, Freelancer.com app) to point at your real backend's
   `/connections/{provider}/callback` — these were previously
   `http://localhost:8000/...` for local dev and won't work against a
   hosted backend until updated.

### Why the worker must be continuous

The worker (`app/worker.py`) is what actually dispatches queued
notifications, retries failures, and writes the heartbeat `/ready` checks
for (Section 14: "Do not report the system healthy if required workers or
the queue are down"). It must run as a long-lived service, not a
periodically-invoked function — a 5-second poll loop is cheap to run
continuously and is what makes retries/backoff and quiet-hours release
timing work correctly.

## Monitoring

- `GET /health` — process liveness.
- `GET /ready` — composite: database reachability, worker heartbeat
  freshness (stale after 120s), and (in live-provider mode) Gmail/Twilio
  credential health. Wire your host's alerting to a sustained non-200 on
  this endpoint.
- Application-level signal: `/usage/summary` exposes daily model spend,
  notification counts, and any `LimitBreach` rows — alert on repeated
  breaches, since that usually means a runaway agent loop or a
  misconfigured limit.
- Audit trail: every permission check, task transition, and notification
  dispatch is in `audit_log` (hash-chained) — a SIEM/log pipeline can tail
  this table for security monitoring.

## Backup and restore

**Backup**: rely on your managed Postgres provider's automated
point-in-time backups (this is why Section 14 calls for *managed*
Postgres in hosted mode rather than a self-run container). If you must
self-manage backups, run a nightly `pg_dump` to encrypted object storage:

```bash
pg_dump "$ACC_DATABASE_URL" --format=custom --file=acc-backup-$(date +%F).dump
```

**Restore** (documented procedure):

1. Provision a fresh Postgres instance (or use your provider's
   point-in-time-restore feature directly, which is preferred — it doesn't
   require step 2-4).
2. `pg_restore --clean --if-exists --format=custom --dbname="$NEW_DATABASE_URL" acc-backup-<date>.dump`
3. Point `ACC_DATABASE_URL` at the restored instance and restart `api` and
   `worker`.
4. Verify `/ready` returns 200 and spot-check a few rows in `tasks` and
   `notification_events` against the backup date.
5. Rotate `ACC_LINK_SIGNING_SECRET` after any restore from a backup older
   than your normal approval TTL, so no stale signed dashboard links from
   before the restore point remain valid.

Practice this restore procedure at least once against a staging database
before you need it for real — a documented-but-never-run runbook is a
common source of surprises during an actual incident.

## Security checklist before going live

- [ ] `ACC_LINK_SIGNING_SECRET` and `ACC_ENCRYPTION_KEY` are host-secret-manager
      values, not the `.env.example` defaults.
- [ ] Postgres is not publicly reachable — only `api`/`worker` can connect.
- [ ] `OPENAI_API_KEY`, Gmail credentials, and Twilio credentials are set as
      host secrets, never committed, never pasted into a chat prompt.
- [ ] TLS is enforced on both the `api` and `frontend` public endpoints.
- [ ] `/ready` is wired to real alerting, not just a dashboard nobody watches.
