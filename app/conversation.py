import asyncio
import json
import re
import time
from difflib import SequenceMatcher

from app.composer import _active_offer, _fact
from app.config import get_settings
from app.schemas import IntentResult, ReplyContent


STOP_RE = re.compile(r"\b(stop|unsubscribe|do not (?:message|contact)|don't (?:message|contact)|not interested|band karo)\b", re.I)
DECLINE_RE = re.compile(r"\b(no thanks|no thank you|not now|later|nahi|nahin)\b", re.I)
ACCEPT_RE = re.compile(r"\b(yes|yeah|yep|ok(?:ay)?|sure|do it|let'?s do it|start now|go ahead|please do|haan|ha)\b", re.I)
HOSTILE_RE = re.compile(r"\b(idiot|stupid|useless|shut up|fuck|bloody)\b", re.I)
OFF_TOPIC_RE = re.compile(r"\b(gst|tax filing|income tax|loan|passport|legal case)\b", re.I)
AUTO_PHRASES = (
    "thank you for contacting", "thanks for contacting", "we will get back to you",
    "our team will respond", "automated assistant", "business hours are",
    "leave a message after", "aapki jaankari ke liye",
)


def normalize(text: str) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def is_auto_reply(message: str, previous_inbound: list[str]) -> bool:
    normalized = normalize(message)
    if any(phrase in normalized for phrase in AUTO_PHRASES):
        return True
    return any(SequenceMatcher(None, normalized, normalize(item)).ratio() >= 0.92 for item in previous_inbound)


def acceptance_response(category: dict, merchant: dict, trigger: dict, customer: dict | None) -> ReplyContent:
    kind = trigger.get("kind", "request")
    fact = _fact(trigger, merchant, category)
    if customer:
        if kind in {"appointment_tomorrow", "recall_due", "trial_followup"}:
            body = "Thanks. Tell us your preferred day and time, and the clinic team can confirm an available slot."
        elif kind == "chronic_refill_due":
            body = "Thanks. Please confirm the required quantities; the pharmacy team can then verify stock and delivery timing."
        else:
            body = "Thanks. Tell us the option or timing you prefer, and the team can confirm availability."
        return ReplyContent(action="send", body=body, cta="open_ended", rationale="Accepted; moved directly to the next information needed without claiming completion.")
    offer = _active_offer(merchant)
    if kind == "active_planning_intent":
        body = f"Here is the working structure: lead with “{offer or fact}”, add one proof point from your profile, and close with “Reply YES to enquire.” I can refine the final wording around your preferred audience."
    else:
        body = f"Here is the concrete next step: use “{fact}” as the opening proof point, then one clear action. Which audience should I tailor the final draft for?"
    return ReplyContent(action="send", body=body, cta="open_ended", rationale="Accepted; delivered a concrete draft direction immediately without claiming an external action occurred.")


async def classify_with_gemini(message: str, context: dict) -> tuple[IntentResult | None, dict]:
    settings = get_settings()
    started = time.perf_counter()
    if not settings.gemini_api_key:
        return None, {"success": False, "latency_ms": 0, "error": "GEMINI_API_KEY not configured"}
    prompt = (
        "Classify this reply and write a concise, honest Vera response. Stay within merchant growth, profile, "
        "content, offer, booking, or customer-reminder support. Never claim an external action completed. "
        f"Context: {json.dumps(context, ensure_ascii=False)}\nReply: {message}"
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
                    response_schema=IntentResult,
                    max_output_tokens=500,
                    thinking_config=types.ThinkingConfig(thinking_budget=0),
                ),
            )

        task = asyncio.create_task(asyncio.to_thread(call))
        done, _pending = await asyncio.wait({task}, timeout=settings.gemini_timeout_seconds)
        if not done:
            return None, {"success": False, "latency_ms": (time.perf_counter() - started) * 1000, "error": "Gemini classification timed out"}
        response = task.result()
        result = IntentResult.model_validate_json(response.text)
        return result, {"success": True, "latency_ms": (time.perf_counter() - started) * 1000, "error": None}
    except Exception as exc:
        return None, {"success": False, "latency_ms": (time.perf_counter() - started) * 1000, "error": str(exc)[:500]}


async def respond(
    message: str,
    category: dict,
    merchant: dict,
    trigger: dict,
    customer: dict | None,
    previous_inbound: list[str],
) -> tuple[ReplyContent, str, dict | None]:
    if STOP_RE.search(message):
        return ReplyContent(action="end", rationale="Recipient explicitly opted out; ending and suppressing future outreach."), "stop", None
    if is_auto_reply(message, previous_inbound):
        return ReplyContent(action="wait", wait_seconds=14400, rationale="Detected a likely WhatsApp Business auto-reply; backing off for four hours."), "auto_reply", None
    if ACCEPT_RE.search(message):
        return acceptance_response(category, merchant, trigger, customer), "accept", None
    if HOSTILE_RE.search(message):
        return ReplyContent(action="end", rationale="Hostile response detected; ending without escalating."), "hostile", None
    if OFF_TOPIC_RE.search(message):
        return ReplyContent(
            action="send",
            body="That is outside what I can handle; a qualified professional is the right person for it. I can help with your profile, offers, content, or customer follow-ups.",
            cta="open_ended",
            rationale="Declined an out-of-scope request and redirected to supported work.",
        ), "off_topic", None
    if DECLINE_RE.search(message):
        return ReplyContent(action="end", rationale="Recipient declined; closing the conversation without another sales turn."), "decline", None

    result, diagnostic = await classify_with_gemini(message, {"category": category.get("slug"), "merchant": merchant, "trigger": trigger, "customer": customer})
    if result:
        if result.intent == "decline":
            return ReplyContent(action="end", rationale=result.rationale), result.intent, diagnostic
        if result.intent == "hostile":
            return ReplyContent(action="end", rationale=result.rationale), result.intent, diagnostic
        return ReplyContent(action="send", body=result.response, cta=result.cta, rationale=result.rationale), result.intent, diagnostic

    fact = _fact(trigger, merchant, category)
    return ReplyContent(
        action="send",
        body=f"The relevant detail I have is: {fact}. What would you like me to clarify or draft from that?",
        cta="open_ended",
        rationale="Model unavailable; answered with a context-grounded clarification prompt.",
    ), "question", diagnostic
