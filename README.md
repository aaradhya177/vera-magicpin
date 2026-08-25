# Vera Merchant AI

Vera is a stateful AI assistant for local merchants. It receives business context from magicpin, decides whether an outreach opportunity is worth acting on, composes a grounded WhatsApp message, and safely handles the recipient's reply.

This repository contains a complete magicpin AI Challenge submission and a usable internal operations product: the judge-compatible HTTP service, Gemini-powered composition, deterministic fallbacks, conversation safety controls, persistent storage, an administrator dashboard, Docker packaging, migrations, tests, and submission tooling.

## Product Overview

Vera combines four sources of context:

| Context | Purpose | Examples |
|---|---|---|
| Category | Vertical knowledge and voice | Dentist terminology, salon offers, restaurant benchmarks |
| Merchant | One business and its current state | Profile views, active offers, locality, subscription, conversation history |
| Trigger | Why Vera should consider messaging now | Performance spike, review theme, festival, recall due |
| Customer | Consented customer personalization | Visit history, preferred time, language, reminder permissions |

It uses these contexts to answer three questions:

1. Is this message allowed and useful right now?
2. What specific, verifiable fact should lead the message?
3. What is the safest next action after the recipient replies?

## Key Capabilities

### Proactive decisions

- Accepts versioned category, merchant, customer, and trigger contexts.
- Rejects stale or duplicate context updates.
- Validates trigger expiry and referenced entities.
- Checks customer channels and consent scopes.
- Applies permanent opt-outs, temporary backoffs, and suppression keys.
- Ranks triggers by urgency, expiry, and deterministic tie-breaking.
- Limits each tick to one message per recipient and 20 total actions.

### Grounded AI composition

- Uses Gemini 2.5 Flash through the official `google-genai` SDK.
- Requests schema-constrained JSON at temperature `0`.
- Builds compact prompts from relevant context rather than the entire database.
- Requires a concrete trigger, merchant personalization, category voice, and one CTA.
- Prohibits URLs because the challenge judge applies a URL penalty.
- Rejects unsupported numbers, prices, dates, and unverifiable claims.
- Uses deterministic category- and trigger-aware templates on timeout, quota failure, invalid JSON, or failed grounding checks.

### Safe conversations

- Persists every inbound and outbound turn.
- Prioritizes explicit stop requests before every other intent.
- Detects common WhatsApp Business auto-replies and repeated canned messages.
- Waits four hours after the first auto-reply and ends after a repeated reply.
- Switches immediately to action after `yes`, `go ahead`, or `let's do it`.
- Ends cleanly on hostility or rejection.
- Declines unrelated work such as tax filing and redirects to supported tasks.
- Never claims an external action was completed without a real integration.

### Operations dashboard

- Administrator login with signed HTTP-only session cookies.
- CSRF validation for administrative mutations.
- Overview with context counts, conversations, model success, and latency.
- Searchable context explorer with JSON inspection.
- Trigger eligibility and suppression explanations.
- Gemini-versus-fallback composer sandbox.
- Conversation history, intent rationale, and reply simulation.
- Warmup, proactive, auto-reply, intent-transition, and hostile-message evaluations.

## Architecture

```mermaid
flowchart LR
    J[Judge or Context Producer] -->|/v1/context, /v1/tick, /v1/reply| API[FastAPI]
    API --> POLICY[Eligibility and Suppression Policy]
    POLICY --> DB[(SQLite WAL)]
    POLICY --> COMPOSER[Composition Engine]
    COMPOSER --> GEMINI[Gemini 2.5 Flash]
    COMPOSER --> FALLBACK[Deterministic Fallback]
    GEMINI --> VALIDATOR[Grounding Validator]
    FALLBACK --> VALIDATOR
    VALIDATOR --> API
    DASH[React Operations Dashboard] -->|Authenticated /api/admin| API
```

### Data flow

```text
Context push
  -> validate schema
  -> compare version
  -> atomically store current version
  -> append version history

Tick
  -> resolve trigger, merchant, category, and optional customer
  -> check expiry, consent, suppression, and prior sends
  -> rank and limit candidates
  -> request one structured Gemini batch
  -> validate each message
  -> substitute fallback where required
  -> persist conversations and actions
  -> return actions[]

Reply
  -> resolve or bootstrap replay conversation
  -> check stop, auto-reply, acceptance, hostility, and rejection
  -> classify remaining intent with Gemini when needed
  -> persist the decision and response
  -> return send, wait, or end
```

## Technology Stack

| Layer | Technology |
|---|---|
| Backend | FastAPI and Pydantic |
| Persistence | SQLAlchemy 2, SQLite WAL, Alembic |
| AI | Gemini 2.5 Flash via `google-genai` |
| Frontend | React, TypeScript, Vite |
| UI | Lucide icons and Recharts |
| Testing | Pytest, FastAPI TestClient, supplied judge simulator |
| Deployment | Multi-stage Docker and Docker Compose |

## Repository Structure

```text
magicpin-ai-challenge/
|-- app/
|   |-- main.py              # FastAPI application and public endpoints
|   |-- admin.py             # Authentication and dashboard APIs
|   |-- composer.py          # Gemini and fallback composition
|   |-- conversation.py      # Reply classification and replay behavior
|   |-- engine.py            # Tick and conversation orchestration
|   |-- policy.py            # Consent, expiry, and trigger ranking
|   |-- repository.py        # Context and suppression persistence
|   |-- models.py            # SQLAlchemy tables
|   |-- schemas.py           # API and model-output schemas
|   `-- seed.py              # Optional deterministic demo loading
|-- frontend/src/            # React dashboard
|-- dataset/                 # Synthetic contexts and generator
|-- migrations/              # Alembic migration
|-- scripts/generate_submission.py
|-- tests/                   # Contract, composer, replay, and admin tests
|-- bot.py                   # Pure challenge compose entry point
|-- submission.jsonl         # Generated 30-case submission
|-- judge_simulator.py
|-- Dockerfile
|-- docker-compose.yml
|-- requirements.txt
|-- .env.example
|-- CHALLENGE_README.md       # One-page challenge README
`-- OPERATIONS.md
```

## Quick Start on Windows

### 1. Open the project

```powershell
cd C:\Users\aarad\Downloads\magicpin-ai-challenge
```

### 2. Create and configure `.env`

```powershell
Copy-Item .env.example .env
notepad .env
```

Set at least:

```env
GEMINI_API_KEY=your_actual_gemini_api_key
ADMIN_USERNAME=admin
ADMIN_PASSWORD=create_a_strong_password
SESSION_SECRET=create_a_random_secret_longer_than_32_characters
```

Do not add quotes. Never commit or share `.env`.

### 3. Install and build

```powershell
python -m pip install -r requirements.txt
Set-Location frontend
npm ci
npm run build
Set-Location ..
```

### 4. Start Vera

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8080
```

Open [http://127.0.0.1:8080](http://127.0.0.1:8080) and sign in with the administrator values from `.env`.

## macOS or Linux

```bash
cp .env.example .env
# Configure the required values in .env.
python -m pip install -r requirements.txt
(cd frontend && npm ci && npm run build)
uvicorn app.main:app --host 127.0.0.1 --port 8080
```

## Docker Deployment

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/aaradhya177/vera-magicpin)

The Render button creates a free Docker web service and a free Render PostgreSQL database from `render.yaml`, requests secret values during setup, and configures `/v1/healthz` as the deployment health check. Render's free web service sleeps after inactivity, and its free PostgreSQL database expires after 30 days, so this configuration is intended for challenge evaluation and demonstrations rather than permanent production use.

Start Docker Desktop or another Docker daemon, then run:

```bash
docker compose up --build
```

The container runs as an unprivileged user, exposes port `8080`, persists SQLite in the `vera-data` volume, includes a health check, and builds React in a separate Node stage. `.env` is not copied into the image.

For HTTPS deployments set:

```env
SESSION_SECURE=true
```

## Production VPS Deployment

The production Compose stack runs Vera behind Caddy, keeps SQLite and TLS state in named Docker volumes, waits for the API health check before starting the proxy, rotates container logs, and does not expose port `8080` publicly.

### 1. Prepare an Ubuntu server

Point the DNS `A` record for your chosen hostname, such as `vera.example.com`, to the VPS public IP. Connect over SSH and install Docker:

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-v2 git
sudo systemctl enable --now docker
git clone YOUR_REPOSITORY_URL vera
cd vera
```

### 2. Configure production secrets

```bash
cp .env.example .env
nano .env
```

At minimum, set these values:

```env
ADMIN_USERNAME=admin
ADMIN_PASSWORD=replace-with-a-unique-strong-password
SESSION_SECRET=replace-with-output-from-openssl
SESSION_SECURE=true
GEMINI_API_KEY=your-gemini-api-key
DOMAIN=vera.example.com
SEED_DEMO_DATA=false
```

Generate the session secret on the server:

```bash
openssl rand -hex 32
```

Do not commit `.env`. Use `DOMAIN=:80` and `SESSION_SECURE=false` only for temporary IP-based HTTP testing. A real hostname enables Caddy to obtain and renew HTTPS certificates automatically.

### 3. Open the web ports and deploy

```bash
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw allow 443/udp
sudo ufw --force enable
sudo docker compose -f compose.production.yml up --build -d
```

Verify the deployment:

```bash
sudo docker compose -f compose.production.yml ps
sudo docker compose -f compose.production.yml logs --tail=100 vera caddy
curl https://vera.example.com/v1/healthz
```

The dashboard and public API now share the configured HTTPS origin. The challenge endpoints remain unauthenticated; only `/api/admin/*` and the dashboard session require the configured administrator credentials.

### Updates and backups

```bash
git pull
sudo docker compose -f compose.production.yml up --build -d
```

Create a consistent SQLite backup without stopping the service:

```bash
sudo docker compose -f compose.production.yml exec vera \
  python -c "import sqlite3; source=sqlite3.connect('/app/data/vera.db'); backup=sqlite3.connect('/app/data/vera-backup.db'); source.backup(backup); backup.close(); source.close()"
```

Never run `docker compose down -v` in production because `-v` deletes the named database and Caddy volumes.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./data/vera.db` | SQLite or PostgreSQL SQLAlchemy connection URL |
| `GEMINI_API_KEY` | Empty | Gemini key; fallback remains available without it |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Composition and classification model |
| `GEMINI_TIMEOUT_SECONDS` | `6` | Model budget before fallback |
| `ADMIN_USERNAME` | `admin` | Dashboard username |
| `ADMIN_PASSWORD` | `change-me` | Dashboard password; change before deployment |
| `SESSION_SECRET` | Development placeholder | Session signing secret |
| `SESSION_SECURE` | `false` | Restricts session cookies to HTTPS |
| `DATA_RETENTION_HOURS` | `24` | Historical context retention |
| `SEED_DEMO_DATA` | `false` | Seeds an empty database with synthetic demo data |
| `TEAM_NAME` | `Vera AI Team` | Team returned by metadata |
| `TEAM_MEMBERS` | Empty | Comma-separated member names |
| `CONTACT_EMAIL` | Empty | Submission contact |
| `REQUEST_LIMIT_PER_SECOND` | `10` | Public API refill rate |
| `DOMAIN` | `:80` | Caddy hostname for the production Compose stack |

Keep `SEED_DEMO_DATA=false` for judge warmup. Set it to `true` for a standalone demonstration containing 5 categories, 50 merchants, 200 customers, and 100 triggers.

## Public Challenge API

The judge-facing endpoints are intentionally unauthenticated because the supplied judge sends no credentials.

### `GET /v1/healthz`

Returns liveness, uptime, and context counts.

```json
{
  "status": "ok",
  "uptime_seconds": 120,
  "contexts_loaded": {
    "category": 5,
    "merchant": 50,
    "customer": 200,
    "trigger": 100
  }
}
```

### `GET /v1/metadata`

Returns team identity, model, approach, version, and contact details.

### `POST /v1/context`

Stores a complete context by scope, identifier, and version.

```json
{
  "scope": "merchant",
  "context_id": "m_001_drmeera_dentist_delhi",
  "version": 1,
  "payload": {},
  "delivered_at": "2026-04-26T10:00:00Z"
}
```

Equal or older versions return `409 stale_version`. Higher versions atomically replace the current payload while retaining history.

### `POST /v1/tick`

Inspects active triggers and returns zero or more proactive actions.

```json
{
  "now": "2026-04-26T10:30:00Z",
  "available_triggers": ["trg_001_research_digest_dentists"]
}
```

Each action contains conversation and recipient IDs, send mode, trigger, template information, body, CTA, suppression key, and rationale.

### `POST /v1/reply`

Continues a conversation after a merchant or customer response.

```json
{
  "conversation_id": "conv_example",
  "merchant_id": "m_001_drmeera_dentist_delhi",
  "customer_id": null,
  "from_role": "merchant",
  "message": "Yes, please draft it",
  "received_at": "2026-04-26T10:45:00Z",
  "turn_number": 2
}
```

The result is `send`, `wait`, or `end`. Interactive OpenAPI documentation is available at [http://127.0.0.1:8080/docs](http://127.0.0.1:8080/docs).

## Dashboard Guide

### Overview

Shows context inventory, outbound actions, conversation totals, suppressions, model health, latency, and recent evaluations.

### Contexts

Search and filter category, merchant, customer, and trigger contexts. Open a row to inspect its complete current JSON payload.

### Triggers

Review urgency, associated merchant, eligibility, and the exact reason a trigger was suppressed. Eligible triggers can be executed manually.

### Composer

Select a merchant and trigger to compare Gemini with deterministic fallback output, including validation status and diagnostics.

### Conversations

Inspect stored turns, detected intents, and rationale. Active conversations support simulated merchant or customer replies.

### Evaluations

Run focused checks for warmup, proactive composition, repeated auto-replies, acceptance-to-action transition, and hostile opt-out handling.

## Persistence

SQLite uses WAL mode, foreign keys, and a busy timeout.

| Table | Purpose |
|---|---|
| `contexts` | Latest context versions |
| `context_versions` | Immutable context history |
| `conversations` | Conversation lifecycle |
| `turns` | Messages, intents, and rationales |
| `outbound_actions` | Proactive sends and generation source |
| `suppressions` | Deduplication, backoff, and opt-outs |
| `model_diagnostics` | Model latency, success, and sanitized errors |
| `evaluation_runs` | Internal evaluation results |

Apply migrations with:

```bash
alembic upgrade head
```

The service also creates missing tables on first startup for portable local use.

## Testing

### Backend

```bash
python -m pytest -q
```

Tests cover API contracts, versioning, trigger deduplication, consent, opt-outs, auto-replies, replay bootstrapping, intent transition, grounding validation, authentication, CSRF, and context exploration.

### Frontend

```bash
cd frontend
npm ci
npm run build
```

### Supplied judge

PowerShell:

```powershell
$env:BOT_URL='http://127.0.0.1:8080'
$env:LLM_PROVIDER='gemini'
$env:LLM_API_KEY='your_gemini_api_key'
$env:LLM_MODEL='gemini-2.5-flash'
$env:TEST_SCENARIO='all'
python judge_simulator.py
```

The `all` scenario validates warmup, repeated auto-reply behavior, intent transition, and hostile-response handling.

## Generate the Submission

```bash
python scripts/generate_submission.py --output submission.jsonl
```

The generator expands the fixed seed dataset, creates 30 canonical pairs, invokes the pure `compose` function, validates every result, and writes exactly 30 JSONL records.

The strict submission contains:

```text
bot.py
submission.jsonl
README.md
```

Use `CHALLENGE_README.md` as the one-page `README.md` when uploading only those three files. This root README is intentionally detailed for product demonstration and engineering review.

## Security

- `.env`, databases, caches, frontend build output, and `node_modules` are ignored.
- Archives include `.env.example`, never `.env`.
- Administrator sessions expire after eight hours.
- Cookies are HTTP-only and `SameSite=Lax`.
- Administrative mutations require CSRF validation.
- Public payloads are capped at 500 KB.
- Public endpoints use token-bucket rate limiting.
- Docker runs as a non-root user.
- Gemini prompts contain only relevant synthetic context subsets.

For production, add external identity management, HTTPS, centralized secrets, PostgreSQL, distributed rate limiting, and authenticated integration channels.

## Failure Handling

| Failure | Vera behavior |
|---|---|
| Missing Gemini key | Use deterministic fallback |
| Model timeout or quota error | Record diagnostic and use fallback |
| Invalid structured output | Reject and use fallback |
| Unsupported number or URL | Reject and use fallback |
| Missing merchant or category | Suppress with explanation |
| Missing customer consent | Do not send |
| Expired trigger | Do not send |
| Duplicate suppression key | Do not send again |
| Explicit stop | End and permanently suppress recipient |
| First auto-reply | Wait four hours |
| Repeated auto-reply | End conversation |

## Troubleshooting

### Invalid environment file

`SESSION_SECRET` must have at least 16 characters; 32 or more is recommended. Do not use `12345`.

### Port 8080 is busy

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8082
```

### Dashboard has no contexts

The judge normally pushes them during warmup. For a standalone demo, set `SEED_DEMO_DATA=true` and restart with an empty database.

### Gemini uses fallback

Verify the API key, model availability, quota, and outbound HTTPS access. Sanitized diagnostics appear in Overview and Composer.

### Docker cannot connect

Start Docker Desktop and wait for the engine before running `docker compose up --build`.

## Scope and Future Work

This version generates decisions and message copy but does not connect to Meta WhatsApp, Google Business Profile, booking systems, or billing. It therefore never reports an external action as complete without an integration.

Production extensions could add:

- Meta WhatsApp Cloud API and approved templates.
- Google Business Profile publishing.
- Booking and inventory integrations.
- Merchant-specific schedules and frequency caps.
- PostgreSQL and Redis for multi-instance deployment.
- Role-based access and corporate SSO.
- Human approval for regulated messages.
- Centralized observability, alerts, and cost controls.

## Additional Documentation

- `challenge-brief.md`: product requirements and rubric.
- `challenge-testing-brief.md`: HTTP contract and judge lifecycle.
- `engagement-design.md`: four-context design.
- `engagement-research.md`: operational research.
- `examples/`: API examples and case studies.
- `OPERATIONS.md`: concise deployment guide.
- `CHALLENGE_README.md`: one-page submission explanation.

## Data Notice

The merchant, customer, and trigger records are synthetic challenge data. Do not treat them as real customer records. Follow the challenge organizer's terms for submission and evaluation.
