from app.composer import fallback_compose, validate_generated
from app.policy import customer_consent


def test_fallback_is_grounded_and_has_single_cta():
    category = {"slug": "salons", "digest": []}
    merchant = {"category_slug": "salons", "identity": {"name": "Studio 11", "owner_first_name": "Lakshmi", "locality": "Kapra"}, "performance": {"views": 4980}, "offers": [{"title": "Haircut @ ₹99", "status": "active"}]}
    trigger = {"id": "t", "kind": "review_theme_emerged", "scope": "merchant", "payload": {"occurrences_30d": 4}, "suppression_key": "s"}
    result = fallback_compose(category, merchant, trigger)
    assert "4" in result["body"] and result["cta"] == "binary_yes_no"
    assert "http" not in result["body"]


def test_number_validator_rejects_hallucination():
    valid, reason = validate_generated("Your views rose 9999%", {"views": 42})
    assert not valid and "9999" in reason


def test_consent_rejects_missing_scope():
    trigger = {"scope": "customer", "kind": "recall_due"}
    customer = {"preferences": {"channel": "whatsapp", "reminder_opt_in": True}, "consent": {"opted_in_at": "2026-01-01", "scope": ["promotional_offers"]}}
    assert not customer_consent(trigger, customer).allowed

