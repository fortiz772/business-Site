# Personal Agent Command Center — V2

A Chief of Staff coordinator, five specialist agents, a deterministic task
and notification system, and a responsive PWA dashboard — built to the V2
addendum's spec (Chief of Staff coordination, verified task status,
notifications with quiet hours/rate limits/dedup, approvals, PWA, cost
controls, and security boundaries).

See `REPORT.md` for the milestone-by-milestone completion report, test
results, and known limitations. See `DEPLOYMENT.md` for running this
continuously on a host instead of your laptop.

## Architecture

```
backend/   FastAPI + SQLAlchemy + OpenAI Agents SDK
  app/agents/         Chief of Staff (manager pattern) + 5 specialists (agents-as-tools)
  app/services/       task status, notifications, approvals, destinations, usage, audit
  app/providers/      Mock / InApp / Gmail / Twilio notification providers
  app/api/            REST endpoints the frontend calls
  app/worker.py       notification dispatch loop (retries, quiet hours, dedupe)
  tests/              pytest suite — see REPORT.md for what's covered

frontend/  Next.js 14 (App Router) PWA
  app/                Today, Chief of Staff, Agents, Projects, Approvals,
                       Notifications, Activity, Memory, Connections, Settings
  public/manifest.json, sw.js    installable PWA + offline app shell
```

Five specialists — Portfolio, Email, App Manager, Calendar, Business
Development (Fiverr/LinkedIn/Freelancer) — are attached to the Chief of
Staff as **tools** (`Agent.as_tool`), not handoffs, so the Chief of Staff
always retains control of the final response (Section 1 of the addendum).
Nothing about the Chief of Staff is a sixth autonomous agent: it has no
brokerage/Gmail/calendar/platform connections of its own, and every
consequential action any specialist proposes goes through
`ApprovalRequest` — never a direct tool call.

## Quickstart — Docker Compose (recommended)

```bash
docker compose build
docker compose up
```

- Frontend: http://localhost:3000
- API: http://localhost:8000 (docs at `/docs`)
- Everything runs with the **Mock notification provider** by default — no
  Gmail/Twilio account needed to see the full app work end to end.

> Base images are pulled from `mirror.gcr.io` (Google's public read-through
> Docker Hub mirror) by default, since some networks rate-limit or block
> Docker Hub directly — this was tested end to end (`docker compose build`
> + `up`, all four containers healthy, `/ready` green against real
> Postgres). If your network reaches Docker Hub directly and you'd rather
> use it as-is, pass `--build-arg BASE_IMAGE=python:3.11-slim` (backend)
> and `--build-arg BASE_IMAGE=node:20-alpine` (frontend) to `docker compose build`.

To try optional integrations, copy `backend/.env.example` to a `.env` file
next to `docker-compose.yml` and fill in only the variables you need (see
"Connecting Gmail" / "Connecting Twilio" below). **Never** put a real
secret in this repo, a commit message, a test file, or a chat prompt.

## Quickstart — without Docker

```bash
# Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
ACC_ENVIRONMENT=local uvicorn app.main:app --reload   # http://localhost:8000
# in a second terminal, the notification worker:
ACC_ENVIRONMENT=local python3 -m app.worker

# Frontend
cd frontend
npm install
npm run dev   # http://localhost:3000
```

By default the backend uses a local SQLite file (`backend/data/acc.db`),
created automatically on startup, so there's nothing else to install. If
you set `ACC_DATABASE_URL` to a Postgres URL instead (to match hosted mode
more closely), run migrations once before starting the API:

```bash
cd backend
source .venv/bin/activate
ACC_DATABASE_URL=postgresql+psycopg2://... alembic upgrade head
```

Docker Compose does this automatically — see "Migrations" below.

## Migrations

Postgres deployments (Docker Compose, hosted) are schema-managed by
[Alembic](https://alembic.sqlalchemy.org/) (`backend/migrations/`); the
zero-friction SQLite quickstart above creates tables directly on startup
instead and never touches Alembic. In Docker Compose, a one-off `migrate`
service runs `alembic upgrade head` before `api`/`worker` start
(`depends_on: condition: service_completed_successfully`), so `docker
compose up` always leaves the schema current.

After changing a model in `app/models/`, generate a new migration and
commit it:

```bash
cd backend
source .venv/bin/activate
ACC_DATABASE_URL=postgresql+psycopg2://acc:acc_dev_password@localhost:5432/acc \
  alembic revision --autogenerate -m "describe the change"
```

Review the generated file in `migrations/versions/` before committing —
autogenerate is a strong starting point, not a guarantee (it doesn't
always catch every index/constraint rename, for example). CI
(`.github/workflows/ci.yml`, `migrations` job) applies every migration to
a fresh Postgres instance and then runs `alembic check`, which fails the
build if the models and the migration history have drifted apart.

## Running the tests

```bash
cd backend
source .venv/bin/activate
ACC_ENVIRONMENT=test python3 -m pytest -q
```

40 tests, covering the notification, completion-integrity, approval, and
multi-agent-boundary properties from Section 17 of the addendum — see
`REPORT.md` for the full breakdown.

## Connecting Gmail (optional)

The Gmail provider sends notification emails through your own Gmail
account via the Gmail API. Nothing here uses your Gmail password or asks
you to type it anywhere.

1. In Google Cloud Console, create (or reuse) a project, enable the
   **Gmail API**, and create an OAuth 2.0 Client ID (type: Desktop app).
2. Run a one-time local OAuth flow (outside this repo, e.g. with
   `google-auth-oauthlib`'s `InstalledAppFlow`) requesting the
   `https://www.googleapis.com/auth/gmail.send` scope. This opens a browser,
   you sign in and approve, and it produces a JSON credentials blob
   containing a refresh token.
3. Put that JSON blob in your **secret manager** (or a local `.env` file
   that's gitignored) as `ACC_GMAIL_CREDENTIALS_JSON`, and set
   `ACC_GMAIL_ENABLED=true` and `ACC_NOTIFICATION_PROVIDER=live`.
4. Restart the `api` and `worker` services. `/ready` will report the Gmail
   provider's health once it's configured correctly.

At no point does the credentials JSON pass through an LLM prompt, a log
line, or this repository — `app/providers/gmail_provider.py` reads it
directly from the environment at send time.

## Connecting Twilio (optional)

1. Create a Twilio account and a phone number capable of sending SMS.
2. Put your Account SID, Auth Token, and the from-number into your secret
   manager (or gitignored `.env`) as `ACC_TWILIO_ACCOUNT_SID`,
   `ACC_TWILIO_AUTH_TOKEN`, `ACC_TWILIO_FROM_NUMBER`.
3. Set `ACC_TWILIO_ENABLED=true` and `ACC_NOTIFICATION_PROVIDER=live`.
4. Restart `api` and `worker`. SMS stays **off** for you personally until
   you also enable it in Settings (`sms_enabled`) — Twilio being connected
   doesn't by itself turn on SMS notifications.
5. For delivery-status callbacks, point your Twilio number's status
   callback URL at `POST /notifications/delivery-callback` on your
   publicly-reachable API host.

## What's mocked vs. real

| Capability | Status |
|---|---|
| Task status, completion checks, approvals, notifications, quiet hours, rate limits, dedupe, audit log | Real, fully implemented and tested |
| In-app + Mock notification providers | Real |
| Gmail / Twilio providers | Real API integration code; requires your own account credentials to activate (never bundled) |
| Portfolio / Email / Calendar / Business-Dev *read* data (brokerage holdings, inbox, agenda, leads) | Mocked — Phase 1 ships without live brokerage/Gmail-read/calendar/Fiverr-Freelancer-LinkedIn integrations. The connection, permission, and approval plumbing is real; only the read-side data source is a stand-in, clearly marked `MOCK DATA` in code |
| Chief of Staff chat (natural-language routing) | Requires your own `OPENAI_API_KEY` |
| Voice interface | Interface stubs only, behind a disabled feature flag (Section 12) |

## Security notes

- Secrets never appear in prompts, tests, logs, or Git history — see
  `app/security/secrets.py` and `app/security/redaction.py`.
- Every notification link is short-lived, signed, and only *identifies* a
  pending item — it never performs the action (`app/security/signing.py`).
- Cross-agent access is enforced in `app/agents/permissions.py`, in plain
  code, independent of anything a model decides.
- Untrusted external content (emails, job listings, webpages) is wrapped
  before reaching a model — `app/agents/guardrails.py`.
