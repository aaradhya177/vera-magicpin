import json
import logging
import time
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app.admin import router as admin_router
from app.config import Settings, get_settings
from app.database import SessionLocal, get_db, init_db
from app.engine import handle_reply, run_tick
from app.repository import cleanup_expired, context_counts, store_context
from app.schemas import ContextPush, ReplyRequest, TickRequest
from app.seed import seed_demo


STARTED = time.monotonic()
logging.basicConfig(level=logging.INFO, format='{"time":"%(asctime)s","level":"%(levelname)s","message":"%(message)s"}')
logger = logging.getLogger("vera")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    settings = get_settings()
    with SessionLocal() as db:
        cleanup_expired(db, settings.data_retention_hours)
        if settings.seed_demo_data and not any(context_counts(db).values()):
            logger.info("Seeding demo dataset")
            seed_demo(db)
    yield


app = FastAPI(title="Vera Merchant AI", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(admin_router)


class PublicRateLimiter:
    def __init__(self):
        self.buckets: dict[str, tuple[float, float]] = {}

    def allowed(self, key: str, maximum: int) -> bool:
        now = time.monotonic()
        capacity = max(maximum * 2, 1)
        tokens, updated = self.buckets.get(key, (float(capacity), now))
        tokens = min(float(capacity), tokens + (now - updated) * maximum)
        if tokens < 1:
            self.buckets[key] = (tokens, now)
            return False
        self.buckets[key] = (tokens - 1, now)
        return True


rate_limiter = PublicRateLimiter()


@app.middleware("http")
async def public_contract_guards(request: Request, call_next):
    if request.url.path.startswith("/v1/"):
        size = request.headers.get("content-length")
        if size and int(size) > 500 * 1024:
            return JSONResponse({"detail": "payload_too_large"}, status_code=413)
        client = request.client.host if request.client else "unknown"
        if not rate_limiter.allowed(client, get_settings().request_limit_per_second):
            return JSONResponse({"detail": "rate_limit_exceeded"}, status_code=429)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@app.get("/v1/healthz")
def healthz(db: Session = Depends(get_db)):
    return {"status": "ok", "uptime_seconds": int(time.monotonic() - STARTED), "contexts_loaded": context_counts(db)}


@app.get("/v1/metadata")
def metadata(settings: Settings = Depends(get_settings)):
    return {
        "team_name": settings.team_name,
        "team_members": [member.strip() for member in settings.team_members.split(",") if member.strip()],
        "model": settings.gemini_model,
        "approach": "context-grounded Gemini composition with deterministic policy and fallback",
        "contact_email": settings.contact_email,
        "version": settings.app_version,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }


@app.post("/v1/context")
def push_context(body: ContextPush, db: Session = Depends(get_db)):
    accepted, current = store_context(db, body.scope, body.context_id, body.version, body.payload, body.delivered_at)
    if not accepted:
        return JSONResponse({"accepted": False, "reason": "stale_version", "current_version": current}, status_code=409)
    return {
        "accepted": True,
        "ack_id": f"ack_{body.context_id}_v{body.version}",
        "stored_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


@app.post("/v1/tick")
async def tick(body: TickRequest, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    return {"actions": await run_tick(db, body, settings.gemini_model)}


@app.post("/v1/reply")
async def reply(body: ReplyRequest, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    try:
        result = await handle_reply(db, body, settings.gemini_model)
    except LookupError:
        raise HTTPException(404, "conversation_not_found")
    return result.model_dump(exclude_none=True)


frontend_dist = get_settings().frontend_dist
if frontend_dist.exists():
    assets = frontend_dist / "assets"
    if assets.exists():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        requested = frontend_dist / path
        if path and requested.is_file():
            return FileResponse(requested)
        return FileResponse(frontend_dist / "index.html")
