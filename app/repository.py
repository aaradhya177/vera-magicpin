import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import Context, ContextVersion, OutboundAction, Suppression


def json_dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def json_load(value: str) -> dict:
    return json.loads(value)


def store_context(
    db: Session, scope: str, context_id: str, version: int, payload: dict, delivered_at: str
) -> tuple[bool, int]:
    current = db.scalar(select(Context).where(Context.scope == scope, Context.context_id == context_id))
    if current and current.version >= version:
        return False, current.version

    encoded = json_dump(payload)
    db.add(ContextVersion(scope=scope, context_id=context_id, version=version, payload=encoded, delivered_at=delivered_at))
    if current:
        current.version = version
        current.payload = encoded
        current.delivered_at = delivered_at
        current.stored_at = datetime.now(timezone.utc)
    else:
        db.add(Context(scope=scope, context_id=context_id, version=version, payload=encoded, delivered_at=delivered_at))
    db.commit()
    return True, version


def get_context(db: Session, scope: str, context_id: str) -> dict | None:
    record = db.scalar(select(Context).where(Context.scope == scope, Context.context_id == context_id))
    return json_load(record.payload) if record else None


def list_contexts(db: Session, scope: str | None = None, search: str = "", limit: int = 250) -> list[dict]:
    query = select(Context).order_by(Context.scope, Context.context_id).limit(min(limit, 500))
    if scope:
        query = query.where(Context.scope == scope)
    if search:
        query = query.where(Context.context_id.contains(search))
    return [
        {
            "scope": row.scope,
            "context_id": row.context_id,
            "version": row.version,
            "payload": json_load(row.payload),
            "stored_at": row.stored_at.isoformat(),
        }
        for row in db.scalars(query)
    ]


def context_counts(db: Session) -> dict[str, int]:
    counts = {scope: 0 for scope in ("category", "merchant", "customer", "trigger")}
    for scope, count in db.execute(select(Context.scope, func.count()).group_by(Context.scope)):
        counts[scope] = count
    return counts


def recipient_for(merchant_id: str, customer_id: str | None) -> str:
    return customer_id or merchant_id


def is_suppressed(db: Session, suppression_key: str, recipient_id: str, now: datetime) -> tuple[bool, str]:
    rows = db.scalars(
        select(Suppression).where(
            (Suppression.key == suppression_key) | (Suppression.key == f"recipient:{recipient_id}")
        )
    )
    for row in rows:
        until = row.until
        if until and until.tzinfo is None:
            until = until.replace(tzinfo=timezone.utc)
        if row.permanent or until is None or until > now:
            return True, row.reason
    return False, ""


def suppress(
    db: Session,
    key: str,
    recipient_id: str,
    reason: str,
    permanent: bool = False,
    until: datetime | None = None,
) -> None:
    existing = db.scalar(select(Suppression).where(Suppression.key == key))
    if existing:
        existing.reason = reason
        existing.permanent = permanent
        existing.until = until
    else:
        db.add(Suppression(key=key, recipient_id=recipient_id, reason=reason, permanent=permanent, until=until))
    db.commit()


def already_sent(db: Session, suppression_key: str) -> bool:
    return db.scalar(select(func.count()).select_from(OutboundAction).where(OutboundAction.suppression_key == suppression_key)) > 0


def cleanup_expired(db: Session, retention_hours: int) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=retention_hours)
    result = db.execute(delete(ContextVersion).where(ContextVersion.stored_at < cutoff))
    db.commit()
    return result.rowcount or 0

