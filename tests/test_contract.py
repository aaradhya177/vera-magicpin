from datetime import datetime, timedelta, timezone


def push(client, scope, context_id, payload, version=1):
    return client.post("/v1/context", json={"scope": scope, "context_id": context_id, "version": version, "payload": payload, "delivered_at": datetime.now(timezone.utc).isoformat()})


def base_contexts(client, customer=False):
    category = {"slug": "dentists", "voice": {"tone": "peer_clinical"}, "digest": [], "offer_catalog": [], "peer_stats": {}}
    merchant = {"merchant_id": "m1", "category_slug": "dentists", "identity": {"name": "Meera Dental", "owner_first_name": "Meera", "locality": "Delhi", "languages": ["en", "hi"]}, "performance": {"views": 2410, "window_days": 30}, "offers": [], "signals": []}
    push(client, "category", "dentists", category)
    push(client, "merchant", "m1", merchant)
    customer_payload = None
    if customer:
        customer_payload = {"customer_id": "c1", "merchant_id": "m1", "identity": {"name": "Priya", "language_pref": "hi-en mix"}, "preferences": {"channel": "whatsapp", "reminder_opt_in": True}, "consent": {"opted_in_at": "2026-01-01", "scope": ["recall_reminders"]}}
        push(client, "customer", "c1", customer_payload)
    return category, merchant, customer_payload


def test_health_metadata_and_context_versioning(client):
    assert client.get("/v1/healthz").json()["contexts_loaded"] == {"category": 0, "merchant": 0, "customer": 0, "trigger": 0}
    response = push(client, "category", "dentists", {"slug": "dentists"})
    assert response.status_code == 200 and response.json()["accepted"]
    stale = push(client, "category", "dentists", {"slug": "dentists"})
    assert stale.status_code == 409 and stale.json()["current_version"] == 1
    updated = push(client, "category", "dentists", {"slug": "dentists", "digest": []}, version=2)
    assert updated.status_code == 200
    assert client.get("/v1/metadata").status_code == 200


def test_tick_deduplicates_and_builds_contract_action(client):
    base_contexts(client)
    trigger = {"id": "t1", "scope": "merchant", "kind": "perf_spike", "source": "internal", "merchant_id": "m1", "customer_id": None, "payload": {"metric": "views", "delta_pct": 0.28}, "urgency": 3, "suppression_key": "perf:m1", "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()}
    push(client, "trigger", "t1", trigger)
    body = {"now": datetime.now(timezone.utc).isoformat(), "available_triggers": ["t1"]}
    first = client.post("/v1/tick", json=body)
    assert first.status_code == 200 and len(first.json()["actions"]) == 1
    action = first.json()["actions"][0]
    assert {"conversation_id", "merchant_id", "send_as", "trigger_id", "template_name", "template_params", "body", "cta", "suppression_key", "rationale"}.issubset(action)
    assert client.post("/v1/tick", json=body).json() == {"actions": []}


def test_customer_consent_and_opt_out(client):
    base_contexts(client, customer=True)
    trigger = {"id": "t2", "scope": "customer", "kind": "recall_due", "source": "internal", "merchant_id": "m1", "customer_id": "c1", "payload": {"days_since_last_visit": 180}, "urgency": 3, "suppression_key": "recall:c1", "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()}
    push(client, "trigger", "t2", trigger)
    action = client.post("/v1/tick", json={"now": datetime.now(timezone.utc).isoformat(), "available_triggers": ["t2"]}).json()["actions"][0]
    assert action["send_as"] == "merchant_on_behalf"
    reply = client.post("/v1/reply", json={"conversation_id": action["conversation_id"], "merchant_id": "m1", "customer_id": "c1", "from_role": "customer", "message": "Stop messaging me", "received_at": datetime.now(timezone.utc).isoformat(), "turn_number": 2})
    assert reply.json()["action"] == "end"


def test_auto_reply_waits_then_ends(client):
    base_contexts(client)
    trigger = {"id": "t3", "scope": "merchant", "kind": "research_digest", "source": "external", "merchant_id": "m1", "payload": {"title": "Clinical update"}, "urgency": 2, "suppression_key": "research:m1", "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()}
    push(client, "trigger", "t3", trigger)
    action = client.post("/v1/tick", json={"now": datetime.now(timezone.utc).isoformat(), "available_triggers": ["t3"]}).json()["actions"][0]
    payload = {"conversation_id": action["conversation_id"], "merchant_id": "m1", "from_role": "merchant", "message": "Thank you for contacting Meera Dental. Our team will respond shortly.", "received_at": datetime.now(timezone.utc).isoformat(), "turn_number": 2}
    assert client.post("/v1/reply", json=payload).json()["action"] == "wait"
    payload["turn_number"] = 3
    assert client.post("/v1/reply", json=payload).json()["action"] == "end"

