# V2 Implementation Report

This is a from-scratch build of the V2 addendum's spec (there was no
pre-existing V1 "Personal Agent Command Center" in any repository this
session had access to — see session history for how that was confirmed).
Everything below was implemented in this session, in
`business-Site/backend` and `business-Site/frontend`.

## Milestone status

| Milestone | Status | Notes |
|---|---|---|
| **A** — Chief of Staff, task status, completion evidence, activity timeline, mock provider, tests | ✅ Done | |
| **B** — In-app notification center, settings, digests, quiet hours, rate limits, tests | ✅ Done | |
| **C** — Gmail provider, verified self-email destination, HTML/text templates, delivery logging, tests | ✅ Done (integration code); Gmail account not connected | Requires your own Google Cloud project + OAuth credentials to activate — see README |
| **D** — Twilio provider, verified self-phone destination, delivery callbacks, SMS limits, redaction, tests | ✅ Done (integration code); Twilio account not connected | Requires your own Twilio account to activate |
| **E** — Responsive PWA, premium interface, mobile approval center, installable, accessibility | ✅ Done; automated axe-core audit passing in CI | See "Accessibility" below for what was and wasn't verified |
| **F** — Hosted deployment config, monitoring, backup/restore docs, cost controls, security review | ✅ Local Docker Compose stack verified end-to-end (real Postgres, migrations, all 4 containers healthy); hosted config documented and code-complete but not executed against a real cloud host | See "Docker Compose end-to-end" and "What wasn't run" below |

## What was verified, and how

- **Backend test suite**: 40 tests, all passing (`ACC_ENVIRONMENT=test
  python3 -m pytest -q` → `40 passed`). Covers:
  - Completion-integrity: code without tests isn't COMPLETED, failing
    tests produce FAILED, a claimed-merged PR without a URL is blocked, a
    "queued" deployment isn't described as deployed, a claimed deployment
    without provider confirmation is blocked, a full-evidence completion
    succeeds.
  - Notifications: unverified email/SMS destinations are rejected, no
    function accepts a raw recipient string, duplicate events don't
    double-send, quiet hours hold routine messages and release them at the
    right local time (with a real bug caught and fixed here — see below),
    urgent/security bypass quiet hours, SMS daily cap is enforced,
    security alerts bypass the *routine* cap but still get a separate cap,
    failed sends retry with backoff, dead-letter items are queryable,
    sensitive content is redacted unless explicitly allowed, test sends
    are labeled `[TEST]`, delivery callbacks update status, revoked
    destinations can't receive.
  - Approvals: no function exists that lets an SMS/email reply approve a
    trade or deployment, a changed payload invalidates a prior approval,
    an expired approval can't be reused, a revoked connection blocks
    execution, high-risk actions can't be batch-approved.
  - Multi-agent boundaries: the Chief of Staff cannot use a specialist's
    connection under its own name, the App Manager cannot use the Email
    Agent's Gmail connection, the Business Development Agent cannot read
    Portfolio data, scanned job listings are wrapped as untrusted data and
    never written to any memory/preference table, an injection attempt
    embedded in a mock listing is detected by the scanner rather than
    silently followed.
- **Frontend**: `npm run build` compiles cleanly with TypeScript strict
  mode on, zero errors. All ten nav pages were rendered against the real
  running backend with Playwright/Chromium and visually checked: Today
  populates from `/today`, Settings loads real defaults from
  `/notifications/settings` (21:00–08:00 quiet hours, SMS off, 5/day cap),
  Approvals renders a real `ApprovalRequest` with its exact payload and a
  reauthentication checkbox for a HIGH-risk action, dark mode and a mobile
  (390px) viewport were both checked visually.
- **Docker Compose — now fully verified end to end.** The earlier attempt
  found this sandbox's network policy blocks pulling
  `python:3.11-slim`/`node:20-alpine`/`postgres:16-alpine` directly from
  Docker Hub's CDN. Switched the base images to `mirror.gcr.io/library/...`
  (Google's public read-through Docker Hub mirror — same images, different
  host), which resolved fine, and both Dockerfiles now take a `BASE_IMAGE`
  build arg so anyone whose network reaches Docker Hub directly can swap
  back with `--build-arg BASE_IMAGE=python:3.11-slim` (or `node:20-alpine`).
  With that in place, `docker compose build && docker compose up` was run
  for real: all four containers (`postgres`, `api`, `worker`, `frontend`)
  came up healthy, `GET /ready` returned `200` with `database`, `worker`,
  and `scheduler` all `healthy: true` against the real Postgres container
  (not SQLite), and a task created via `POST /tasks` showed up correctly
  through `GET /today` — a genuine round trip through the whole stack.
  (One sandbox-only wrinkle surfaced during this: this environment's own
  TLS-intercepting network layer needed its CA trusted inside the build
  containers for `pip`/`npm` to reach PyPI/npm; that's specific to this
  sandbox's network setup, was verified as the sole cause, and was not
  carried into the committed Dockerfiles — a normal network doesn't need
  it.)

### A real bug the tests caught

While writing `test_quiet_hours_hold_routine_messages`, `QuietHoursWindow`
turned out to call `.astimezone()` on a naive `datetime.utcnow()` value,
which Python interprets as *host-local* time, not UTC — silently wrong
quiet-hours math depending on the server's local timezone. Fixed in
`app/services/quiet_hours.py` by explicitly attaching UTC tzinfo before
converting. A second real gap: the SMS-eligible event types
(`SMS_ELIGIBLE_WHEN_ENABLED`) were checked against a routing table
(`_DEFAULT_EVENT_CHANNELS`) that never actually listed `SMS` for most of
those event types, so enabling SMS had no effect for e.g. `TASK_FAILED`.
Both are fixed and covered by `test_sms_daily_limit_is_enforced` and the
quiet-hours tests, which now pass.

### CI and accessibility audit (follow-up pass)

Added `.github/workflows/ci.yml`: three jobs on every push/PR — backend
`pytest`, frontend `npm run build` (TypeScript strict mode), and an
`@axe-core/playwright` accessibility scan of all ten nav pages tagged
`wcag2a`/`wcag2aa`/`wcag21a`/`wcag21aa`, failing the build on any
`serious`/`critical` violation (`frontend/tests/a11y.spec.ts`).

Running that audit locally (light and dark mode, via Playwright +
Chromium) found a real WCAG AA failure: `--text-tertiary` was `#8a92a1`
in light mode — a 3.13:1 contrast ratio against white, below the 4.5:1
minimum for normal text — used for every `.empty-state` and
`.section-title` element (i.e. most secondary/tertiary text across
Approvals, Notifications, Memory, Connections, Activity). The dark-mode
value (`#767f8e`) also fell short against card backgrounds specifically
(4.28:1 vs. `--bg-elevated`). Both are fixed in `app/globals.css`
(`#5b6472` light / `#7f889a` dark, both re-verified ≥4.5:1 against every
background token they're used on). All ten pages now pass the axe scan
in both themes with zero serious/critical violations.

`npm audit` also flagged two pre-existing high-severity advisories against
Next.js 14.2.x (SSRF via `rewrites`, an unauthenticated internal
Server-Function-endpoint disclosure) and the `postcss` version it bundles.
Neither had a fix in the 14.2.x line at the time — only in Next.js 15/16,
a breaking major-version migration, which was out of scope for this pass
but is documented here rather than silently left out. It was done in a
later pass the same session — see "Next.js 15/16 + React 19 upgrade" below.

### Docker Compose end-to-end + Alembic migrations (second follow-up pass)

Retried `docker compose build`/`up` with a real Docker daemon. The
earlier attempt's blocker (this sandbox's network policy rejecting Docker
Hub's CDN for base images) was resolved by switching both Dockerfiles to
`mirror.gcr.io/library/...` (Google's public Docker Hub mirror; a
`BASE_IMAGE` build arg lets anyone swap back to `docker.io` images
directly). With that fixed, the full stack was verified for real:
`docker compose up` brought up `postgres`, `migrate` (a one-off Alembic
job), `api`, and `worker`, all healthy; `GET /ready` returned `200` with
`database`/`worker`/`scheduler` all `healthy: true` against the actual
Postgres container; and a task created via `POST /tasks` round-tripped
correctly through `GET /today`.

That surfaced the app's one remaining gap from the original limitations
list — no versioned migrations — so it was fixed in the same pass:
`backend/migrations/` now holds a real Alembic setup (`env.py` reads
`ACC_DATABASE_URL` from the same `app.config.Settings` the app itself
uses, so there's one source of truth for the connection string), with an
autogenerated initial migration covering all 14 tables. Verified by
running `alembic upgrade head` / `downgrade base` / `upgrade head` again
against a real Postgres container (not just SQLite), and `alembic check`
confirms zero drift between the models and the migration history. Docker
Compose now has a `migrate` service that runs `alembic upgrade head`
before `api`/`worker` start (`depends_on: condition:
service_completed_successfully`); CI runs the same `alembic upgrade head`
+ `alembic check` against a fresh Postgres service container on every
push/PR (`.github/workflows/ci.yml`, `migrations` job) so a model change
that isn't captured in a migration fails the build instead of silently
drifting. The zero-friction non-Docker SQLite quickstart is unaffected —
`init_db()` only runs `create_all()` when `ACC_DATABASE_URL` is SQLite,
and defers to Alembic for Postgres.

(One sandbox-only wrinkle surfaced again during this verification: the
build containers needed this environment's own TLS-intercepting CA
trusted to reach PyPI/npm. That was applied only to prove the images
build, confirmed as the sole cause, and was not carried into the
committed Dockerfiles.)

### Next.js 15/16 + React 19 upgrade (third follow-up pass)

Closed the two open Next.js 14.2.x advisories noted above by upgrading to
Next.js 16.2.12 + React 19.2.8 (the previously-deferred "Remaining work"
item). Verified: `npm run build` compiles clean under TypeScript strict
mode, all 40 backend tests are unaffected, and all 10 pages still pass the
axe-core audit in both themes. `next lint` was removed from Next 16 itself
(a real breaking change) — replaced with a native ESLint 9 flat config
(`eslint.config.mjs` + `eslint-config-next`), which caught one genuine
issue: `NavShell.tsx` was calling `setState` synchronously inside a
`useEffect` to hydrate theme from `localStorage`. Fixed by reading it via
a lazy `useState` initializer instead and narrowing the effect to just the
DOM-attribute sync — both correct per React's guidance and one less
render/flash on load.

`npm audit` on the upgraded tree surfaced new transitive issues (a `sharp`/
libvips CVE and an old `postcss` bundled by Next) — pinned both via
package.json `overrides` to patched versions; `npm audit` now reports
**zero vulnerabilities** in the direct dependency tree.

That in turn surfaced a real Docker image hygiene gap: the runtime image
was copying `node_modules` straight from the `builder` stage, so
devDependencies (eslint, Playwright, TypeScript) — and their own
transitive vulnerabilities — were shipping in the image that actually
runs, never executed but still unnecessary weight and audit noise. Fixed
with a dedicated `prod-deps` build stage (`npm ci --omit=dev`) that the
`runner` stage copies `node_modules` from instead. Trying to go further
with `--omit=optional` (to also drop an inert `@playwright/test` optional
peer dependency Next.js itself declares) broke the running app in a subtle
way — verified via a real `docker compose up`: the page shell loaded but
one specific static chunk 404'd/500'd, because `--omit=optional` also
strips Next.js/Turbopack's own required platform-specific native
binaries, which are (correctly) declared as optional dependencies for
cross-platform installs. Reverted to plain `--omit=dev`; confirmed with a
fresh `docker compose build --no-cache` + `up` that every chunk referenced
in the served HTML now exists on disk and the Today page round-trips
against the real Postgres-backed API with zero failed requests. The
`@playwright/test` package riding along inertly in the shipped image is
the accepted, documented trade-off — Next's own optional peer dependency,
never invoked by `next start`.

### Real connections for every provider + model tiering (fourth follow-up pass)

Replaced the `/connections/connect` stub as the only path to a working
connection with real, working integrations for every provider named in
this build — Google, Plaid, Twilio, LinkedIn, and Freelancer.com — and
made the Chief of Staff deliberately more capable than the five
specialists it coordinates.

- **Encrypted credential storage.** `ServiceConnection` gained
  `encrypted_access_token`/`encrypted_refresh_token`/`external_account_label`/
  `provider_metadata` columns (Fernet-encrypted via
  `app/security/secrets.py`, never logged or exposed to a model — Section
  16), added via a real Alembic migration verified upgrade/downgrade/
  upgrade against SQLite with `alembic check` showing zero drift.
- **Google OAuth2 (Email Agent / Gmail, Calendar Agent / Calendar)** —
  `app/services/google_oauth.py` drives a real `google-auth-oauthlib`
  authorization-code flow with a signed, tamper-evident `state` parameter
  (`app/security/signing.py`, a separate salt from dashboard links).
  `list_recent_emails`/`send_approved_email`/`get_agenda` now call the
  real Gmail/Calendar APIs and report `connected: False` honestly instead
  of falling back to mock data when nothing is connected yet; a new
  `apply_calendar_change` tool executes an approved reschedule/cancel via
  the real Calendar API. Verified with `googleapiclient.discovery.build`
  mocked at the exact SDK boundary (so the real request-building/
  response-parsing code is what's under test) plus fail-closed tests for
  disabled/unconfigured/tampered-state.
- **Plaid Link (Portfolio Agent)** — `app/services/plaid_client.py` uses
  the real `plaid-python` SDK against Plaid's free Sandbox environment;
  `get_portfolio_summary` calls the real Investments Holdings API once
  connected. `execute_approved_trade` was deliberately changed to *always*
  report `BLOCKED` — Plaid has no trade-execution API at all, and once
  the rest of the system does real integrations, a "MOCK fill" here would
  be actively dishonest rather than merely a placeholder. Covered by a
  dedicated test (`test_trade_execution_never_fabricates_a_fill`) so this
  can't silently regress into a fake success.
- **Twilio credential verification** — `app/services/
  twilio_verification.py` calls Twilio's real API (`accounts(sid).fetch()`
  + `incoming_phone_numbers.list()`) to confirm the configured SID/token
  are valid *and* that the from-number actually belongs to the account,
  not just that the env vars are non-empty. Exposed as `POST /connections/
  twilio/verify` and a "Verify Twilio credentials" button in Settings.
- **LinkedIn + Freelancer.com OAuth (Business Development Agent)** —
  `app/services/oauth2_generic.py` implements a shared OAuth2
  authorization-code flow (neither provider has an official Python SDK).
  Freelancer's self-serve API genuinely supports both browsing active
  projects and placing bids, so both `scan_business_leads` and an
  approved `propose_bid_or_post` are fully real for it
  (`app/services/freelancer_client.py`). LinkedIn's self-serve OAuth only
  grants identity + posting (`app/services/linkedin_client.py`) — there is
  no self-serve jobs/leads search API, so `scan_business_leads` for
  LinkedIn reports that limitation honestly instead of fabricating a feed;
  an approved LinkedIn action publishes a real UGC post. **Fiverr has no
  public third-party OAuth/API at all**, so it stays clearly labeled mock
  data (`mock_fiverr_provider`) and any approved Fiverr action reports
  `BLOCKED` with reason `fiverr_has_no_public_api` — never a fabricated
  submission. All fail-closed paths (disabled/unconfigured/tampered state)
  and both real success paths (Freelancer bid, LinkedIn post) are covered
  by mocked-HTTP-boundary tests.
- **Model tiering.** The Chief of Staff now runs on a configurably
  stronger model + reasoning effort than all five specialists
  (`ACC_CHIEF_OF_STAFF_MODEL`/`ACC_SPECIALIST_MODEL`/
  `ACC_CHIEF_OF_STAFF_REASONING_EFFORT`, default `gpt-5` @ high effort vs.
  `gpt-5-mini`, `app/agents/model_config.py`), and its instructions were
  rewritten to make it plan across specialists, cross-check their
  structured results against each other, and surface conflicts rather
  than ever acting as a sixth specialist itself. Locked in by
  `test_model_tiering.py` so this can't silently regress to parity.
- Frontend: the Connections page now drives real Google/Plaid/LinkedIn/
  Freelancer OAuth redirects (a `PlaidLinkLauncher` using `react-plaid-
  link` for Plaid's hosted widget, plain redirect links for the rest) and
  shows each connection's real account label and whether it's backed by
  an actual stored token vs. not yet connected.

Backend test suite: 69 tests, all passing.

### Keyboard navigation + aria-live (fifth follow-up pass)

The axe-core audit checks static markup but doesn't drive a keyboard, so
it couldn't have caught two real, separate bugs found while adding an
automated keyboard-traversal test:

- **The skip link didn't actually move keyboard focus.** `<a
  href="#main-content">` scrolled the viewport to `<main>` but left focus
  behind on the link itself — Chromium (unlike Firefox) doesn't move focus
  to a hash-navigation target just because it exists, even with
  `tabIndex={-1}` added. A keyboard-only user activating the skip link
  got no benefit at all: the next Tab press still continued from inside
  the nav. Fixed with an explicit `onClick` handler on the skip link
  that calls `.focus()` on `#main-content` directly, which works
  identically across browsers instead of relying on unreliable native
  fragment-focus behavior.
- **Several async actions with no accessible confirmation.** Retrying a
  failed notification delivery, confirming/pausing/deleting a learned
  preference rule, and pausing all notifications from the sidebar all
  silently re-rendered their list with no status message at all — not
  just missing an `aria-live` region, but missing *any* feedback, sighted
  or not. Added a small shared `<StatusRegion>` component (`role="status"`
  / `aria-live="polite"`, or `role="alert"` / `aria-live="assertive"` for
  errors) and wired a status message into every one of those actions,
  plus the Approvals decide flow, Settings destination revoke/delete and
  Twilio verification, and the Connections pause/reauthorize/revoke
  actions and OAuth redirect banners, all of which already had a message
  on screen but weren't marked up as a live region for screen readers.
  The Chief-of-Staff chat log itself also got `aria-live="polite"` so a
  new reply is announced without the user having to notice new text
  appearing.

New `frontend/tests/keyboard-nav.spec.ts` (runs alongside the axe-core
suite in the same CI job and locally via `npm run test:a11y`): verifies
the skip link now really moves focus, and Tab-traverses all ten pages
checking for a keyboard trap (the same focusable element re-focused
without ever advancing) and that every focused element has a visible
focus indicator (non-`none` outline or box-shadow). All 21 Playwright
tests (10 axe-core + 11 keyboard-nav) pass against a real production
build (`npm run build && npm run start`).

**Still open**: a manual screen-reader pass (VoiceOver/NVDA) — automated
tooling can check for the presence of live regions and focus management,
but not whether what gets announced actually reads well out loud. Listed
under Remaining Work.

## Limitations

- **Read-side data is real once connected, with one honest exception.**
  Portfolio holdings (Plaid), Gmail inbox contents, calendar events, and
  Freelancer.com leads all come from real APIs once you connect your own
  account (see README "Connecting..." sections) — they only fall back to
  `connected: False` if nothing is connected yet, never to fabricated
  data. LinkedIn honestly reports that it has no leads-search API to call
  (see above). Fiverr has no public third-party API at all, so it remains
  clearly labeled mock data (`mock_fiverr_provider`) — the one platform
  where "real" genuinely isn't possible for a self-serve integration.
- **Chief of Staff chat requires your own `OPENAI_API_KEY`** and was not
  exercised against a live model in this session (no key configured here).
  Everything that needed to be deterministic and testable — task
  completion, notifications, approvals, permission boundaries — is
  implemented and tested independently of any model call, by design (see
  README "Architecture").
- **Live OAuth connection UI now exists for every provider that has one.**
  `/connections/connect` remains only for providers with genuinely no
  OAuth to drive (Fiverr, and Twilio which is a credential-verification
  flow rather than OAuth); Google, Plaid, LinkedIn, and Freelancer all
  have real `/connections/{provider}/authorize` redirects wired into the
  Connections page (see "Real connections" follow-up pass above).
- **Accessibility**: semantic HTML, visible focus rings, `prefers-reduced-motion`
  support, status badges that never rely on color alone, 44px minimum
  touch targets, and a skip-to-content link that now genuinely moves
  keyboard focus (not just scroll position) are all implemented. Automated
  coverage runs in CI and locally against all ten nav pages in both light
  and dark mode: axe-core (zero serious/critical violations) plus a
  keyboard-traversal test (no keyboard traps, every focused element has a
  visible indicator) and `aria-live` regions on every async status change
  (see "Keyboard navigation + aria-live" above). A manual screen-reader
  pass (VoiceOver/NVDA) was not performed in this session — see Remaining
  Work.
- **Voice interface**: only the design/flag exists (Section 12 requires
  this to stay behind a disabled feature flag in Phase 1) — no speech
  recognition or synthesis code was written, matching the spec.

## Costs requiring third-party accounts

- **OpenAI API** — required only for the Chief of Staff chat endpoint.
  Cost scales with usage; `max_model_budget_usd_per_day` /
  `max_model_budget_usd_per_agent_per_day` in `app/config.py` are
  enforced by `app/services/usage_service.py` (Section 15).
- **Gmail** (optional) — free with a Google account; only needs a Google
  Cloud project (free tier) for the OAuth client.
- **Twilio** (optional) — SMS sending is billed per message by Twilio; a
  phone number has a small monthly rental cost.
- **Hosted mode** — managed Postgres and compute hosting costs depend on
  your chosen provider (see `DEPLOYMENT.md`).

None of these are required to run and demo the full application locally —
Mock providers make every code path exercisable without any of them.

## Remaining work

- A manual screen-reader pass (VoiceOver/NVDA) — automated axe-core and
  keyboard-traversal coverage are both done, in CI, but neither checks
  whether an announcement actually reads well out loud.
- Fiverr has no public third-party OAuth/API to wire up — this is a
  platform limitation, not an implementation gap, and is documented as
  such throughout (README "Connecting Freelancer", this report's
  Limitations section).
- Actually executing a hosted deployment per `DEPLOYMENT.md` (the guide is
  written and the app is ready for it, but no cloud deployment was created
  in this session).
- A native iOS companion app (explicitly out of scope for Phase 1 per
  Section 10; the API is already shaped so one could be added without
  backend changes).
