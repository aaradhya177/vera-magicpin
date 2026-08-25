# Vera Merchant AI

Vera is a stateful merchant-engagement assistant for the magicpin AI Challenge. It composes WhatsApp messages from category, merchant, trigger, and optional customer contexts, then safely handles multi-turn replies.

## Approach

The bot first applies deterministic eligibility rules: contexts must exist, triggers must be active, customers must have a suitable WhatsApp channel and matching consent, recipients must not be opted out, and suppression keys must be new. Eligible triggers are ranked by urgency and expiry, limited to one per recipient, and capped at 20 actions per tick.

Gemini 2.5 Flash receives a compact context-specific prompt and returns schema-constrained JSON at temperature zero. Copy must match category voice, personalize the merchant, explain why the trigger matters now, and contain one CTA. A validator rejects URLs and numbers unsupported by context. Timeouts, model errors, malformed responses, and grounding failures use deterministic category- and trigger-aware fallback templates.

The conversation engine handles safety-critical intents before model classification. Explicit stops end outreach and permanently suppress the recipient. The first WhatsApp Business auto-reply causes a four-hour wait; a repeated reply ends the conversation. Acceptance switches directly to action. Hostility and rejection end cleanly, while unrelated requests are declined and redirected to merchant-growth work.

## Run

```bash
python -m pip install -r requirements.txt
cp .env.example .env
# Configure GEMINI_API_KEY, ADMIN_PASSWORD, and SESSION_SECRET.
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

Required endpoints: `POST /v1/context`, `POST /v1/tick`, `POST /v1/reply`, `GET /v1/healthz`, and `GET /v1/metadata`.

Generate and verify artifacts:

```bash
python scripts/generate_submission.py --output submission.jsonl
python -m pytest -q
```

## Tradeoffs

The product does not claim to publish Google Business Profile updates, place bookings, send files, or contact real WhatsApp recipients because those integrations are outside the challenge contract. It generates honest, ready-to-review actions and copy. The most useful additional production context would be Meta session state, approved templates, integration capability flags, merchant-level frequency limits, and real action results.

