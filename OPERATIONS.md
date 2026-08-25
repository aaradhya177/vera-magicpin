# Vera Operations Guide

## Configuration

Copy `.env.example` to `.env`. Set a strong `ADMIN_PASSWORD` and a random `SESSION_SECRET` of at least 32 characters. Set `SESSION_SECURE=true` behind HTTPS. `GEMINI_API_KEY` is optional; without it, every operation remains functional through deterministic fallback composition.

`SEED_DEMO_DATA=false` is the safe judge default. Set it to `true` for a standalone demo, or sign in and use the seed endpoint from an API client. The generated demo contains 5 categories, 50 merchants, 200 customers, and 100 triggers.

## Deployment

Run `docker compose up --build`. The container listens on port 8080, persists SQLite at `/app/data/vera.db`, enables WAL mode, and exposes a health check at `/v1/healthz`. The image runs as an unprivileged user.

The five `/v1/*` challenge endpoints are intentionally public because the judge sends no credentials. Put the service behind TLS and network or edge rate controls for any non-challenge deployment. All `/api/admin/*` routes except login require an eight-hour signed session; mutations additionally require the CSRF token supplied by the session endpoint.

## Dashboard Workflow

Use Overview for context counts and model health. Contexts exposes current payload versions. Triggers explains eligibility and can execute a manual tick. Composer compares Gemini output against fallback output without sending. Conversations shows persisted turns, intents, and rationale. Evaluations runs local contract and heuristic quality checks.

## Data And Recovery

Current contexts and version history are stored separately. `DATA_RETENTION_HOURS` controls cleanup of old version history at process startup. Back up the mounted SQLite volume before schema or platform changes. Run `alembic upgrade head` when applying explicit migrations; the application also creates missing tables on startup for portable first-run behavior.

Use `python scripts/generate_submission.py --output submission.jsonl` for the static challenge file. Use `pytest` for service checks and `npm run build` from `frontend/` for frontend validation.

