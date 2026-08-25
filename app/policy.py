from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class Eligibility:
    allowed: bool
    reason: str


CONSENT_BY_TRIGGER = {
    "recall_due": {"recall_reminders"},
    "customer_lapsed_soft": {"winback_offers", "promotional_offers"},
    "customer_lapsed_hard": {"winback_offers", "renewal_reminders"},
    "appointment_tomorrow": {"appointment_reminders"},
    "chronic_refill_due": {"refill_reminders"},
    "trial_followup": {"kids_program_updates", "appointment_reminders", "program_updates"},
    "wedding_package_followup": {"bridal_package_followup"},
}


def parse_time(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, AttributeError):
        return None


def customer_consent(trigger: dict, customer: dict | None) -> Eligibility:
    if trigger.get("scope") != "customer":
        return Eligibility(True, "merchant-scoped trigger")
    if not customer:
        return Eligibility(False, "missing customer context")
    preferences = customer.get("preferences", {})
    channel = str(preferences.get("channel", ""))
    if channel not in {"whatsapp", "whatsapp_via_parent", "whatsapp_via_son"}:
        return Eligibility(False, "customer has no WhatsApp channel")
    if preferences.get("reminder_opt_in") is False:
        return Eligibility(False, "customer reminders are disabled")
    consent = customer.get("consent", {})
    if not consent.get("opted_in_at"):
        return Eligibility(False, "customer has not opted in")
    required = CONSENT_BY_TRIGGER.get(trigger.get("kind"), {"promotional_offers"})
    granted = set(consent.get("scope", []))
    if not required.intersection(granted):
        return Eligibility(False, f"consent does not cover {trigger.get('kind', 'trigger')}")
    return Eligibility(True, "customer consent verified")


def trigger_eligibility(trigger: dict, merchant: dict | None, customer: dict | None, now: datetime) -> Eligibility:
    if not merchant:
        return Eligibility(False, "missing merchant context")
    expires_at = parse_time(trigger.get("expires_at", ""))
    if expires_at and expires_at <= now:
        return Eligibility(False, "trigger expired")
    if trigger.get("customer_id") and customer and customer.get("merchant_id") != merchant.get("merchant_id"):
        return Eligibility(False, "customer does not belong to merchant")
    return customer_consent(trigger, customer)


def trigger_rank(trigger: dict, now: datetime) -> tuple:
    expires_at = parse_time(trigger.get("expires_at", ""))
    seconds = (expires_at - now).total_seconds() if expires_at else float("inf")
    return (-int(trigger.get("urgency", 0)), seconds, str(trigger.get("id", "")))

