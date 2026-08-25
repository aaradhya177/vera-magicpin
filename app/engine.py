import json
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.composer import fallback_compose, generate_batch, prompt_context, validate_generated
from app.conversation import respond
from app.models import Conversation, ModelDiagnostic, OutboundAction, Suppression, Turn
from app.policy import parse_time, trigger_eligibility, trigger_rank
from app.repository import already_sent, get_context, is_suppressed, recipient_for, suppress
from app.schemas import GeneratedAction, ReplyContent, ReplyRequest, TickRequest


def _now(value: str) -> datetime:
    return parse_time(value) or datetime.now(timezone.utc)


def _record_diagnostic(db: Session, operation: str, data: dict, model: str) -> None:
    db.add(ModelDiagnostic(operation=operation, model=model, latency_ms=data.get("latency_ms", 0), success=data.get("success", False), error=data.get("error")))


def inspect_trigger(db: Session, trigger_id: str, now: datetime) -> dict:
    trigger = get_context(db, "trigger", trigger_id)
    if not trigger:
        return {"trigger_id": trigger_id, "eligible": False, "reason": "trigger context not found"}
    merchant_id = trigger.get("merchant_id") or trigger.get("payload", {}).get("merchant_id")
    merchant = get_context(db, "merchant", merchant_id) if merchant_id else None
    customer_id = trigger.get("customer_id")
    customer = get_context(db, "customer", customer_id) if customer_id else None
    category = get_context(db, "category", merchant.get("category_slug")) if merchant else None
    if not category:
        return {"trigger_id": trigger_id, "eligible": False, "reason": "category context not found", "trigger": trigger}
    eligibility = trigger_eligibility(trigger, merchant, customer, now)
    recipient_id = recipient_for(merchant_id, customer_id)
    suppression_key = trigger.get("suppression_key", trigger_id)
    suppressed, reason = is_suppressed(db, suppression_key, recipient_id, now)
    if already_sent(db, suppression_key):
        suppressed, reason = True, "suppression key already sent"
    return {
        "trigger_id": trigger_id,
        "eligible": eligibility.allowed and not suppressed,
        "reason": reason if suppressed else eligibility.reason,
        "trigger": trigger,
        "merchant": merchant,
        "customer": customer,
        "category": category,
    }


async def run_tick(db: Session, request: TickRequest, model_name: str) -> list[dict]:
    now = _now(request.now)
    inspected = [inspect_trigger(db, trigger_id, now) for trigger_id in request.available_triggers]
    candidates = [item for item in inspected if item.get("eligible")]
    candidates.sort(key=lambda item: trigger_rank(item["trigger"], now))

    unique = []
    recipients = set()
    for item in candidates:
        recipient = recipient_for(item["merchant"]["merchant_id"], item["trigger"].get("customer_id"))
        if recipient in recipients:
            continue
        recipients.add(recipient)
        unique.append(item)
        if len(unique) == 20:
            break

    generation_items = [(x["category"], x["merchant"], x["trigger"], x["customer"]) for x in unique]
    generated, diagnostic = await generate_batch(generation_items) if generation_items else ({}, None)
    if diagnostic:
        _record_diagnostic(db, "compose_batch", diagnostic, model_name)

    actions = []
    for item in unique:
        trigger = item["trigger"]
        trigger_id = trigger.get("id", item["trigger_id"])
        fallback = fallback_compose(item["category"], item["merchant"], trigger, item["customer"])
        model_content = generated.get(trigger_id)
        source = "fallback"
        content = fallback
        if model_content:
            valid, _reason = validate_generated(model_content["body"], prompt_context(item["category"], item["merchant"], trigger, item["customer"]))
            if valid:
                content = {**fallback, **model_content}
                source = "gemini"

        conversation_id = f"conv_{uuid.uuid4().hex[:16]}"
        customer_id = trigger.get("customer_id")
        action = GeneratedAction(
            conversation_id=conversation_id,
            merchant_id=item["merchant"]["merchant_id"],
            customer_id=customer_id,
            send_as=content["send_as"],
            trigger_id=trigger_id,
            template_name=f"{'merchant' if customer_id else 'vera'}_{trigger.get('kind', 'update')}_v1",
            template_params=[
                str((item["customer"] or {}).get("identity", {}).get("name") or item["merchant"].get("identity", {}).get("owner_first_name", "Merchant")),
                content["body"][:160],
            ],
            body=content["body"],
            cta=content["cta"],
            suppression_key=content["suppression_key"],
            rationale=content["rationale"],
        )
        db.add(Conversation(id=conversation_id, merchant_id=action.merchant_id, customer_id=customer_id, trigger_id=trigger_id))
        db.add(Turn(conversation_id=conversation_id, role="vera", body=action.body, rationale=action.rationale, turn_number=1))
        db.add(OutboundAction(**action.model_dump(exclude={"template_name", "template_params"}), source=source))
        suppress(db, action.suppression_key, recipient_for(action.merchant_id, customer_id), "trigger sent", permanent=True)
        actions.append(action.model_dump())
    db.commit()
    return actions


async def handle_reply(db: Session, request: ReplyRequest, model_name: str) -> ReplyContent:
    conversation = db.get(Conversation, request.conversation_id)
    if not conversation:
        if not request.merchant_id or not get_context(db, "merchant", request.merchant_id):
            raise LookupError("conversation_not_found")
        conversation = Conversation(
            id=request.conversation_id,
            merchant_id=request.merchant_id,
            customer_id=request.customer_id,
            trigger_id="",
        )
        db.add(conversation)
        db.flush()
    if conversation.status == "ended":
        return ReplyContent(action="end", rationale="Conversation already ended.")
    recipient_filter = Conversation.customer_id == conversation.customer_id if conversation.customer_id else Conversation.merchant_id == conversation.merchant_id
    previous_inbound = [
        row.body
        for row in db.scalars(
            select(Turn)
            .join(Conversation, Conversation.id == Turn.conversation_id)
            .where(recipient_filter, Turn.role.in_(["merchant", "customer"]))
            .order_by(Turn.created_at)
        )
    ]
    category = {}
    merchant = get_context(db, "merchant", conversation.merchant_id) or {}
    if merchant:
        category = get_context(db, "category", merchant.get("category_slug")) or {}
    trigger = get_context(db, "trigger", conversation.trigger_id) or {}
    customer = get_context(db, "customer", conversation.customer_id) if conversation.customer_id else None
    response, intent, diagnostic = await respond(request.message, category, merchant, trigger, customer, previous_inbound)
    db.add(Turn(conversation_id=conversation.id, role=request.from_role, body=request.message, intent=intent, turn_number=request.turn_number))
    if diagnostic:
        _record_diagnostic(db, "reply", diagnostic, model_name)
    if intent == "auto_reply":
        conversation.auto_reply_count += 1
        if previous_inbound or conversation.auto_reply_count >= 2:
            response = ReplyContent(action="end", rationale="Repeated automated replies detected; ending to avoid wasting turns.")
    if response.action == "send":
        conversation.status = "active"
        previous_bodies = {row.body for row in db.scalars(select(Turn).where(Turn.conversation_id == conversation.id, Turn.role == "vera"))}
        if response.body in previous_bodies:
            response.body = f"To move this forward, please share one preference: timing, audience, or offer focus."
        db.add(Turn(conversation_id=conversation.id, role="vera", body=response.body or "", intent=intent, rationale=response.rationale, turn_number=request.turn_number + 1))
    elif response.action == "end":
        conversation.status = "ended"
        if intent == "stop":
            recipient = recipient_for(conversation.merchant_id, conversation.customer_id)
            suppress(db, f"recipient:{recipient}", recipient, "explicit opt-out", permanent=True)
    elif response.action == "wait":
        conversation.status = "waiting"
        if response.wait_seconds:
            recipient = recipient_for(conversation.merchant_id, conversation.customer_id)
            suppress(db, f"recipient:{recipient}", recipient, "auto-reply backoff", until=datetime.now(timezone.utc) + timedelta(seconds=response.wait_seconds))
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    return response
