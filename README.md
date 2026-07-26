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

frontend/  Next.js 16 (App Router) PWA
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

**Model tiering** (`app/agents/model_config.py`): the Chief of Staff runs
on a strictly more capable model + higher reasoning effort
(`ACC_CHIEF_OF_STAFF_MODEL`, default `gpt-5`, reasoning effort `high`)
than the five specialists (`ACC_SPECIALIST_MODEL`, default `gpt-5-mini`,
default reasoning effort unset) — enforced by `test_model_tiering.py`.
It's the only agent reasoning across all five domains at once, so it's
built to be the smartest thing in the system; specialists each handle one
bounded domain and can run faster/cheaper. Override either env var with
whatever your OpenAI account actually has access to.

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

## Connecting Gmail — notification *sending* (optional)

The Gmail **notification provider** sends your morning/evening briefs and
task-status emails through your own Gmail account via the Gmail API.
Nothing here uses your Gmail password or asks you to type it anywhere.
This is separate from the Email Agent's real Gmail *reading* below — one
uses a service-account-style refresh token for outbound notifications,
the other is a per-user OAuth connection for the agent to read your
inbox.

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

## Connecting Google — Email Agent (Gmail) + Calendar Agent (optional)

This is the real, per-user OAuth connection the Email and Calendar Agents
use to actually read (and, once you opt in, send/modify) your Gmail and
Google Calendar — a normal "Sign in with Google" consent screen, driven
from the Connections screen.

1. In Google Cloud Console, create (or reuse) an OAuth 2.0 Client ID of
   type **Web application**, and add
   `{ACC_API_BASE_URL}/connections/google/callback` (e.g.
   `http://localhost:8000/connections/google/callback` locally) to its
   **Authorized redirect URIs**.
2. Set `ACC_GOOGLE_OAUTH_ENABLED=true`, `ACC_GOOGLE_OAUTH_CLIENT_ID`, and
   `ACC_GOOGLE_OAUTH_CLIENT_SECRET` in your secret manager / gitignored
   `.env`.
3. Restart `api`. In the app, go to **Connections** and click **Connect
   Gmail** or **Connect Calendar** — this redirects to Google's real
   consent screen (read-only scope by default) and back.
4. Write access (sending mail, changing calendar events) is a *separate*,
   later re-authorization — call `GET /connections/google/authorize?agent_id=email_agent&write=true`
   (or the equivalent for `calendar_agent`) once you're ready to grant it;
   Section 13 requires write to stay off until explicitly turned on.

Tokens are encrypted at rest (`app/services/connection_credentials.py`)
and refreshed automatically when they expire; nothing here ever appears
in a prompt, log, or this repo.

## Connecting Plaid — Portfolio Agent (optional)

[Plaid](https://plaid.com) gives the Portfolio Agent real read access to
investment holdings/balances. Plaid's **Sandbox** environment is free and
instant to set up, and lets you exercise the entire flow — including
Plaid's own fake test bank — without a real brokerage account.

1. Sign up for a free Plaid developer account at
   https://dashboard.plaid.com/signup and copy your Sandbox `client_id`
   and `secret` from the dashboard.
2. Set `ACC_PLAID_ENABLED=true`, `ACC_PLAID_ENV=sandbox`,
   `ACC_PLAID_CLIENT_ID`, `ACC_PLAID_SECRET` in your secret manager /
   gitignored `.env`.
3. Restart `api`. In the app, go to **Connections** and click **Connect
   Investments (Plaid)** — this opens Plaid's real hosted Link widget. In
   Sandbox, search for any institution (e.g. "Platypus Bank") and use
   Plaid's documented test credentials (`user_good` / `pass_good`) to
   simulate connecting a real account.
4. Once connected, the Portfolio Agent's portfolio summary comes from
   Plaid's real Investments Holdings API for that (sandbox) account.

**Important limitation**: Plaid is a read-only aggregator — it has no API
for placing trades. `execute_approved_trade` always reports `BLOCKED` in
this build; wiring a trading-capable brokerage API is listed under
Remaining Work in `REPORT.md`, not silently faked.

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

## Connecting LinkedIn — Business Development Agent (optional)

LinkedIn's self-serve developer program ("Sign In with LinkedIn using
OpenID Connect" + "Share on LinkedIn") only grants two things to ordinary
developers: verifying who you are, and posting an update as you. It does
**not** include a jobs/leads search API — that requires a LinkedIn Talent
or Marketing Partner agreement most people can't get. This build is
honest about that limit rather than faking a leads feed LinkedIn doesn't
offer.

1. Create an app at https://www.linkedin.com/developers/apps, add the
   "Sign In with LinkedIn using OpenID Connect" and "Share on LinkedIn"
   products, and set its redirect URL to
   `{ACC_API_BASE_URL}/connections/linkedin/callback`.
2. Set `ACC_LINKEDIN_OAUTH_ENABLED=true`, `ACC_LINKEDIN_CLIENT_ID`,
   `ACC_LINKEDIN_CLIENT_SECRET`.
3. Restart `api`, then visit `/connections/linkedin/authorize` (add
   `?write=true` once you're ready to let the agent post on your behalf —
   write stays off until you do).
4. Once connected, `scan_business_leads` for `platform="linkedin"` truth-
   fully reports that lead scanning isn't available, and an approved
   `propose_bid_or_post` action publishes a real LinkedIn post via the
   UGC Posts API (`app/services/linkedin_client.py`).

## Connecting Freelancer — Business Development Agent (optional)

Freelancer.com's public API (https://developers.freelancer.com) genuinely
supports what this agent needs: browsing active projects and placing
bids. Both are real once connected.

1. Register an app at https://accounts.freelancer.com/developers and set
   its redirect URL to `{ACC_API_BASE_URL}/connections/freelancer/callback`.
2. Set `ACC_FREELANCER_OAUTH_ENABLED=true`, `ACC_FREELANCER_CLIENT_ID`,
   `ACC_FREELANCER_CLIENT_SECRET`.
3. Restart `api`, then visit `/connections/freelancer/authorize` (add
   `?write=true` before approving a real bid).
4. Once connected, `scan_business_leads` for `platform="freelancer"` lists
   real active projects, and an approved `propose_bid_or_post` submits a
   real bid via `app/services/freelancer_client.py`.

**Fiverr has no public third-party OAuth/API at all.** There is nothing
to wire up honestly, so it stays mock data clearly labeled
`mock_fiverr_provider`, and any approved Fiverr action always reports
`BLOCKED` with reason `fiverr_has_no_public_api` rather than faking a
submission.

## What's mocked vs. real

| Capability | Status |
|---|---|
| Task status, completion checks, approvals, notifications, quiet hours, rate limits, dedupe, audit log | Real, fully implemented and tested |
| In-app + Mock notification providers | Real |
| Gmail / Twilio providers | Real API integration code; requires your own account credentials to activate (never bundled) |
| Portfolio (Plaid), Email (Gmail read), Calendar (Google Calendar) | Real API integrations; require your own free Plaid Sandbox / Google OAuth client credentials to activate — see "Connecting Google" / "Connecting Plaid" above |
| Portfolio trade execution | Real approval flow, but always reports `BLOCKED` — Plaid has no trading API and no other brokerage-trading connection is wired up |
| Business Development: Freelancer leads + bids | Real API integration; requires your own Freelancer.com developer app — see "Connecting Freelancer" above |
| Business Development: LinkedIn posting | Real API integration (identity + posting only); requires your own LinkedIn developer app — see "Connecting LinkedIn" above. Lead scanning is honestly reported as unsupported — LinkedIn's self-serve API has no jobs/leads search |
| Business Development: Fiverr | Mocked — Fiverr has no public third-party OAuth/API at all; any approved action always reports `BLOCKED`, never a fake submission |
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
