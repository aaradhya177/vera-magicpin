import asyncio
import json
import re
import time
from typing import Any

from app.config import get_settings
from app.schemas import GeminiBatch


URL_RE = re.compile(r"(?:https?://|www\.)", re.I)
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


def _name(merchant: dict) -> str:
    identity = merchant.get("identity", {})
    owner = identity.get("owner_first_name")
    if merchant.get("category_slug") == "dentists" and owner:
        return f"Dr. {str(owner).removeprefix('Dr. ').strip()}"
    return owner or identity.get("name", "there")


def _fact(trigger: dict, merchant: dict, category: dict) -> str:
    payload = trigger.get("payload", {})
    preferred = [
        "merchant_last_message", "title", "metric", "value_now", "delta_pct", "days_since_last_visit",
        "days_since_expiry", "occurrences_30d", "match", "molecule", "stock_runs_out_iso", "festival",
        "days_until", "distance_km", "competitor_name", "credits", "fee", "trial_date",
    ]
    parts = []
    for key in preferred:
        value = payload.get(key)
        if value not in (None, "", False):
            label = key.replace("_", " ")
            if key == "delta_pct" and isinstance(value, (int, float)):
                value = f"{abs(value) * 100:g}%"
            parts.append(f"{label}: {value}")
        if len(parts) == 2:
            break
    if not parts and payload.get("top_item_id"):
        item = next((d for d in category.get("digest", []) if d.get("id") == payload["top_item_id"]), None)
        if item:
            parts.append(f"{item.get('title')} ({item.get('source', 'category digest')})")
    if not parts:
        performance = merchant.get("performance", {})
        if performance.get("views") is not None:
            parts.append(f"{performance.get('views')} profile views in {performance.get('window_days', 30)} days")
    return "; ".join(str(part) for part in parts) or trigger.get("kind", "business update").replace("_", " ")


def _performance_fact(trigger: dict) -> str | None:
    payload = trigger.get("payload", {})
    if trigger.get("kind") not in {"perf_spike", "perf_dip", "seasonal_perf_dip"}:
        return None
    metric = str(payload.get("metric", "performance")).replace("_", " ")
    delta = payload.get("delta_pct")
    direction = "up" if isinstance(delta, (int, float)) and delta >= 0 else "down"
    percent = f"{abs(delta) * 100:g}%" if isinstance(delta, (int, float)) else "changed"
    window = payload.get("window", "this period")
    baseline = f" from a {payload['vs_baseline']} baseline" if payload.get("vs_baseline") is not None else ""
    driver = f", likely linked to {payload['likely_driver']}" if payload.get("likely_driver") else ""
    return f"{metric} are {direction} {percent} over {window}{baseline}{driver}"


def _active_offer(merchant: dict) -> str | None:
    return next((o.get("title") for o in merchant.get("offers", []) if o.get("status") == "active"), None)


def fallback_compose(category: dict, merchant: dict, trigger: dict, customer: dict | None = None) -> dict:
    kind = trigger.get("kind", "update")
    payload = trigger.get("payload", {})
    merchant_name = merchant.get("identity", {}).get("name", "the business")
    if customer:
        customer_name = customer.get("identity", {}).get("name", "there")
        language = customer.get("identity", {}).get("language_pref", "en")
        fact = _fact(trigger, merchant, category)
        offer = _active_offer(merchant)
        if kind == "appointment_tomorrow":
            body = f"Hi {customer_name}, {merchant_name} here. Your appointment is tomorrow. Please reply YES to confirm or tell us if you need another time."
        elif kind == "chronic_refill_due":
            medicines = ", ".join(payload.get("molecule_list", []))
            date = str(payload.get("stock_runs_out_iso", "soon")).split("T")[0]
            body = f"Namaste {customer_name}, {merchant_name} se reminder: {medicines} ka stock {date} tak due hai. Refill ready rakh dein? Reply YES or STOP."
        elif kind in {"recall_due", "customer_lapsed_soft", "customer_lapsed_hard"}:
            days = payload.get("days_since_last_visit")
            since = f"It has been {days} days since your last visit" if days else fact
            body = f"Hi {customer_name}, {merchant_name} here. {since}. Would you like us to suggest a suitable appointment slot? Reply YES or STOP."
        else:
            body = f"Hi {customer_name}, {merchant_name} here. {fact}. Would you like the next available option? Reply YES or STOP."
        if "hi" in str(language).lower() and "Namaste" not in body:
            body = body.replace("Would you like", "Kya aap")
        if offer and kind not in {"appointment_tomorrow", "chronic_refill_due"}:
            body = body.replace(" Reply", f" {offer}. Reply")
        return {
            "body": body,
            "cta": "binary_yes_no",
            "send_as": "merchant_on_behalf",
            "suppression_key": trigger.get("suppression_key", trigger.get("id", "")),
            "rationale": f"Customer-scoped {kind}; uses consented relationship data and a single low-friction response.",
        }

    name = _name(merchant)
    fact = _fact(trigger, merchant, category)
    performance_fact = _performance_fact(trigger)
    offer = _active_offer(merchant)
    if kind == "active_planning_intent":
        topic = str(payload.get("intent_topic", "campaign idea")).replace("_", " ")
        body = f"{name}, yes. Here is a first draft for the {topic}: lead with {offer or 'one clear service and price'}, add availability, then one reply CTA. Shall I write the final WhatsApp copy now?"
        cta = "binary_yes_no"
    elif kind in {"research_digest", "cde_opportunity", "regulation_change", "supply_alert"}:
        body = f"{name}, worth a look: {fact}. This may affect {merchant.get('identity', {}).get('locality', 'your business')}. Want a concise action checklist?"
        cta = "binary_yes_no"
    elif kind == "curious_ask_due":
        body = f"{name}, quick operator check: which service has surprised you with the most demand this week? I’ll compare it with your {merchant.get('performance', {}).get('views', 0)} profile views."
        cta = "open_ended"
    elif performance_fact:
        direction = "keep the momentum" if kind == "perf_spike" else "recover demand"
        business = merchant.get("identity", {}).get("name", "your business")
        locality = merchant.get("identity", {}).get("locality", "your area")
        body = f"{name}, quick read for {business} in {locality}: {performance_fact}. Want me to draft one practical follow-up post around that exact signal to {direction}?"
        cta = "binary_yes_no"
    elif kind == "review_theme_emerged":
        quote = payload.get("common_quote")
        quote_text = f' One customer wrote: “{quote}”.' if quote else ""
        body = f"{name}, {payload.get('occurrences_30d', 'several')} recent reviews mention {str(payload.get('theme', 'one theme')).replace('_', ' ')}.{quote_text} Want a concise response and one operational fix?"
        cta = "binary_yes_no"
    elif kind == "competitor_opened":
        body = f"{name}, {payload.get('competitor_name', 'a new competitor')} opened {payload.get('distance_km', 'nearby')} km away with {payload.get('their_offer', 'a new offer')}. Want a differentiated post using your current strengths?"
        cta = "binary_yes_no"
    elif kind == "milestone_reached":
        body = f"{name}, you are at {payload.get('value_now')} {str(payload.get('metric', 'reviews')).replace('_', ' ')} and close to {payload.get('milestone_value')}. Want a simple customer ask to cross the milestone?"
        cta = "binary_yes_no"
    elif kind in {"renewal_due", "winback_eligible"}:
        days = payload.get("days_remaining", payload.get("days_since_expiry", merchant.get("subscription", {}).get("days_remaining")))
        body = f"{name}, your plan timing is now at {days} days, while the profile shows {merchant.get('performance', {}).get('views', 0)} views in {merchant.get('performance', {}).get('window_days', 30)} days. Want a concise renewal impact check?"
        cta = "binary_yes_no"
    else:
        body = f"{name}, quick update for {merchant.get('identity', {}).get('name', 'your business')}: {fact}. Want me to turn this into one concrete action for today?"
        cta = "binary_yes_no"
    return {
        "body": body,
        "cta": cta,
        "send_as": "vera",
        "suppression_key": trigger.get("suppression_key", trigger.get("id", "")),
        "rationale": f"Merchant-scoped {kind}; anchored on current trigger and merchant data with one primary CTA.",
    }


def validate_generated(body: str, source_context: dict) -> tuple[bool, str]:
    if not body.strip():
        return False, "empty body"
    if URL_RE.search(body):
        return False, "URLs are prohibited by the judge contract"
    context_text = json.dumps(source_context, ensure_ascii=False).lower()
    numeric_values: list[float] = []

    def collect(value: Any) -> None:
        if isinstance(value, bool):
            return
        if isinstance(value, (int, float)):
            numeric_values.append(float(value))
        elif isinstance(value, dict):
            for nested in value.values():
                collect(nested)
        elif isinstance(value, list):
            for nested in value:
                collect(nested)

    collect(source_context)
    for number in NUMBER_RE.findall(body):
        normalized = number.replace(",", "")
        if len(normalized) == 1 or normalized in {"24", "48", "100"}:
            continue
        output_value = float(normalized)
        numeric_match = any(abs(output_value - value) < 0.001 or abs(output_value - value * 100) < 0.001 for value in numeric_values)
        if not numeric_match and number.lower() not in context_text and normalized not in context_text.replace(",", ""):
            return False, f"unsupported number: {number}"
    return True, "valid"


def prompt_context(category: dict, merchant: dict, trigger: dict, customer: dict | None) -> dict:
    payload = trigger.get("payload", {})
    digest = category.get("digest", [])
    linked = [item for item in digest if item.get("id") in {payload.get("top_item_id"), payload.get("digest_item_id")}]
    return {
        "category": {"slug": category.get("slug"), "voice": category.get("voice"), "peer_stats": category.get("peer_stats"), "linked_digest": linked},
        "merchant": {
            "merchant_id": merchant.get("merchant_id"), "identity": merchant.get("identity"),
            "subscription": merchant.get("subscription"), "performance": merchant.get("performance"),
            "offers": merchant.get("offers"), "signals": merchant.get("signals"),
            "recent_history": merchant.get("conversation_history", [])[-4:],
        },
        "trigger": trigger,
        "customer": customer,
    }


async def generate_batch(items: list[tuple[dict, dict, dict, dict | None]]) -> tuple[dict[str, dict], dict]:
    settings = get_settings()
    started = time.perf_counter()
    if not settings.gemini_api_key:
        return {}, {"success": False, "latency_ms": 0, "error": "GEMINI_API_KEY not configured"}
    contexts = [prompt_context(*item) for item in items]
    prompt = (
        "Compose one concise WhatsApp message per context. Use only facts present in that context. "
        "Match category voice and recipient language, name the merchant or owner, and connect the trigger to one concrete next action. "
        "Use a specific low-friction action CTA rather than asking whether the fact feels true. Never use hype. Never include URLs, "
        "never claim an external action was completed, and never invent a number, offer, date, source, or name. "
        "Return every trigger_id exactly once. Contexts:\n" + json.dumps(contexts, ensure_ascii=False)
    )
    try:
        from google import genai
        from google.genai import types

        def call():
            client = genai.Client(api_key=settings.gemini_api_key)
            return client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0,
                    response_mime_type="application/json",
                    response_schema=GeminiBatch,
                    max_output_tokens=5000,
                    thinking_config=types.ThinkingConfig(thinking_budget=0),
                ),
            )

        task = asyncio.create_task(asyncio.to_thread(call))
        done, _pending = await asyncio.wait({task}, timeout=settings.gemini_timeout_seconds)
        if not done:
            return {}, {"success": False, "latency_ms": (time.perf_counter() - started) * 1000, "error": "Gemini generation timed out"}
        response = task.result()
        parsed = GeminiBatch.model_validate_json(response.text)
        output = {}
        for item in parsed.messages:
            value = item.model_dump(exclude={"trigger_id"})
            value["body"] = value["body"].replace("\\n", " ").replace("\r", " ").strip()
            output[item.trigger_id] = value
        return output, {"success": True, "latency_ms": (time.perf_counter() - started) * 1000, "error": None}
    except Exception as exc:
        return {}, {"success": False, "latency_ms": (time.perf_counter() - started) * 1000, "error": str(exc)[:500]}


def compose(category: dict, merchant: dict, trigger: dict, customer: dict | None = None) -> dict:
    """Deterministic pure composer used when no asynchronous model call is available."""
    return fallback_compose(category, merchant, trigger, customer)
