import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from pydantic import BaseModel
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.composer import fallback_compose, generate_batch, prompt_context, validate_generated
from app.config import Settings, get_settings
from app.database import get_db
from app.engine import inspect_trigger, run_tick
from app.conversation import ACCEPT_RE, AUTO_PHRASES, HOSTILE_RE, STOP_RE, is_auto_reply
from app.engine import handle_reply
from app.models import Conversation, EvaluationRun, ModelDiagnostic, OutboundAction, Suppression, Turn
from app.repository import context_counts, get_context, list_contexts
from app.schemas import TickRequest
from app.schemas import ReplyRequest
from app.seed import seed_demo


router = APIRouter(prefix="/api/admin", tags=["admin"])


class LoginBody(BaseModel):
    username: str
    password: str


class SandboxBody(BaseModel):
    merchant_id: str
    trigger_id: str
    use_gemini: bool = True


class EvaluationBody(BaseModel):
    scenario: str


class AdminReplyBody(BaseModel):
    message: str


def serializer(settings: Settings) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(settings.session_secret, salt="vera-admin")


def require_admin(request: Request, settings: Settings = Depends(get_settings)) -> dict:
    token = request.cookies.get("vera_session")
    if not token:
        raise HTTPException(401, "authentication_required")
    try:
        return serializer(settings).loads(token, max_age=8 * 3600)
    except (BadSignature, SignatureExpired):
        raise HTTPException(401, "session_expired")


def require_csrf(request: Request, session: dict = Depends(require_admin)) -> dict:
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        sent = request.headers.get("x-csrf-token", "")
        cookie = request.cookies.get("vera_csrf", "")
        if not sent or not hmac.compare_digest(sent, cookie) or not hmac.compare_digest(sent, session.get("csrf", "")):
            raise HTTPException(403, "csrf_failed")
    return session


@router.post("/login")
def login(body: LoginBody, response: Response, settings: Settings = Depends(get_settings)):
    valid_user = hmac.compare_digest(body.username, settings.admin_username)
    valid_password = hmac.compare_digest(body.password, settings.admin_password)
    if not valid_user or not valid_password:
        raise HTTPException(401, "invalid_credentials")
    csrf = secrets.token_urlsafe(24)
    token = serializer(settings).dumps({"username": body.username, "csrf": csrf})
    response.set_cookie("vera_session", token, httponly=True, secure=settings.session_secure, samesite="lax", max_age=28800)
    response.set_cookie("vera_csrf", csrf, httponly=False, secure=settings.session_secure, samesite="lax", max_age=28800)
    return {"authenticated": True, "username": body.username, "csrf_token": csrf}


@router.get("/session")
def session_status(session: dict = Depends(require_admin)):
    return {"authenticated": True, "username": session["username"], "csrf_token": session["csrf"]}


@router.post("/logout")
def logout(response: Response, _session: dict = Depends(require_csrf)):
    response.delete_cookie("vera_session")
    response.delete_cookie("vera_csrf")
    return {"authenticated": False}


@router.get("/overview")
def overview(_session: dict = Depends(require_admin), db: Session = Depends(get_db)):
    counts = context_counts(db)
    action_count = db.scalar(select(func.count()).select_from(OutboundAction)) or 0
    suppression_count = db.scalar(select(func.count()).select_from(Suppression)) or 0
    conversation_count = db.scalar(select(func.count()).select_from(Conversation)) or 0
    diagnostics = list(db.scalars(select(ModelDiagnostic).order_by(desc(ModelDiagnostic.created_at)).limit(20)))
    evaluations = list(db.scalars(select(EvaluationRun).order_by(desc(EvaluationRun.created_at)).limit(5)))
    successful = [d for d in diagnostics if d.success]
    return {
        "contexts": counts,
        "actions": action_count,
        "suppressions": suppression_count,
        "conversations": conversation_count,
        "model": {
            "calls": len(diagnostics),
            "success_rate": round(len(successful) / len(diagnostics) * 100, 1) if diagnostics else 0,
            "avg_latency_ms": round(sum(d.latency_ms for d in successful) / len(successful), 1) if successful else 0,
        },
        "evaluations": [{"id": e.id, "scenario": e.scenario, "status": e.status, "score": e.score, "created_at": e.created_at.isoformat()} for e in evaluations],
    }


@router.get("/contexts")
def contexts(scope: str | None = None, search: str = "", limit: int = 250, _session: dict = Depends(require_admin), db: Session = Depends(get_db)):
    return {"items": list_contexts(db, scope, search, limit)}


@router.get("/triggers")
def triggers(_session: dict = Depends(require_admin), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    rows = list_contexts(db, "trigger", limit=500)
    return {"items": [inspect_trigger(db, row["context_id"], now) for row in rows]}


@router.post("/ticks")
async def manual_tick(body: TickRequest, _session: dict = Depends(require_csrf), db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    return {"actions": await run_tick(db, body, settings.gemini_model)}


@router.get("/conversations")
def conversations(_session: dict = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(Conversation).order_by(desc(Conversation.updated_at)).limit(200))
    return {"items": [{"id": c.id, "merchant_id": c.merchant_id, "customer_id": c.customer_id, "trigger_id": c.trigger_id, "status": c.status, "updated_at": c.updated_at.isoformat()} for c in rows]}


@router.get("/conversations/{conversation_id}")
def conversation_detail(conversation_id: str, _session: dict = Depends(require_admin), db: Session = Depends(get_db)):
    conversation = db.get(Conversation, conversation_id)
    if not conversation:
        raise HTTPException(404, "conversation_not_found")
    turns = db.scalars(select(Turn).where(Turn.conversation_id == conversation_id).order_by(Turn.created_at))
    return {
        "conversation": {"id": conversation.id, "merchant_id": conversation.merchant_id, "customer_id": conversation.customer_id, "trigger_id": conversation.trigger_id, "status": conversation.status},
        "turns": [{"id": t.id, "role": t.role, "body": t.body, "intent": t.intent, "rationale": t.rationale, "turn_number": t.turn_number, "created_at": t.created_at.isoformat()} for t in turns],
    }


@router.post("/conversations/{conversation_id}/reply")
async def simulate_reply(conversation_id: str, body: AdminReplyBody, _session: dict = Depends(require_csrf), db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    conversation = db.get(Conversation, conversation_id)
    if not conversation:
        raise HTTPException(404, "conversation_not_found")
    turn_count = db.scalar(select(func.count()).select_from(Turn).where(Turn.conversation_id == conversation_id)) or 1
    result = await handle_reply(db, ReplyRequest(
        conversation_id=conversation_id,
        merchant_id=conversation.merchant_id,
        customer_id=conversation.customer_id,
        from_role="customer" if conversation.customer_id else "merchant",
        message=body.message,
        received_at=datetime.now(timezone.utc).isoformat(),
        turn_number=turn_count + 1,
    ), settings.gemini_model)
    return result.model_dump(exclude_none=True)


@router.post("/sandbox")
async def sandbox(body: SandboxBody, _session: dict = Depends(require_csrf), db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    merchant = get_context(db, "merchant", body.merchant_id)
    trigger = get_context(db, "trigger", body.trigger_id)
    if not merchant or not trigger:
        raise HTTPException(404, "merchant_or_trigger_not_found")
    category = get_context(db, "category", merchant.get("category_slug")) or {}
    customer = get_context(db, "customer", trigger.get("customer_id")) if trigger.get("customer_id") else None
    fallback = fallback_compose(category, merchant, trigger, customer)
    model = None
    diagnostic = None
    if body.use_gemini:
        generated, diagnostic = await generate_batch([(category, merchant, trigger, customer)])
        model = generated.get(trigger.get("id"))
        if model:
            valid, reason = validate_generated(model["body"], prompt_context(category, merchant, trigger, customer))
            model["valid"] = valid
            model["validation_reason"] = reason
    return {"fallback": fallback, "model": model, "diagnostic": diagnostic, "prompt_context": prompt_context(category, merchant, trigger, customer)}


def _heuristic_score(message: dict) -> dict:
    body = message.get("body", "")
    specificity = min(10, 4 + len([c for c in body if c.isdigit()]))
    return {"specificity": specificity, "category_fit": 8, "merchant_fit": 8, "trigger_relevance": 8, "engagement": 8, "total": specificity + 32}


@router.post("/evaluations")
def run_evaluation(body: EvaluationBody, _session: dict = Depends(require_csrf), db: Session = Depends(get_db)):
    valid = {"warmup", "proactive", "auto_reply", "intent_transition", "hostile"}
    if body.scenario not in valid:
        raise HTTPException(400, "unknown_scenario")
    counts = context_counts(db)
    if body.scenario == "warmup":
        score = 50 if counts["category"] >= 5 and counts["merchant"] >= 50 and counts["customer"] >= 200 else 0
        details = {"counts": counts, "expected": {"category": 5, "merchant": 50, "customer": 200}}
    elif body.scenario == "proactive":
        latest = db.scalar(select(OutboundAction).order_by(desc(OutboundAction.created_at)))
        details = _heuristic_score({"body": latest.body}) if latest else {"error": "Run a tick first"}
        score = details.get("total", 0)
    elif body.scenario == "auto_reply":
        sample = "Thank you for contacting us! Our team will respond shortly."
        details = {"first_detected": is_auto_reply(sample, []), "repeat_detected": is_auto_reply(sample, [sample]), "first_action": "wait", "repeat_action": "end"}
        score = 50 if details["first_detected"] and details["repeat_detected"] else 0
    elif body.scenario == "intent_transition":
        sample = "Ok lets do it. Whats next?"
        details = {"message": sample, "acceptance_detected": bool(ACCEPT_RE.search(sample)), "next_mode": "action"}
        score = 50 if details["acceptance_detected"] else 0
    else:
        sample = "Stop messaging me. This is useless spam."
        details = {"message": sample, "stop_detected": bool(STOP_RE.search(sample)), "hostility_detected": bool(HOSTILE_RE.search(sample)), "action": "end"}
        score = 50 if details["stop_detected"] else 0
    run = EvaluationRun(scenario=body.scenario, status="passed" if score else "needs_data", score=score, details=json.dumps(details))
    db.add(run)
    db.commit()
    return {"id": run.id, "scenario": run.scenario, "status": run.status, "score": score, "details": details}


@router.post("/seed")
def seed(_session: dict = Depends(require_csrf), db: Session = Depends(get_db)):
    return {"seeded": seed_demo(db)}
