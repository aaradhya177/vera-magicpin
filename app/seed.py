import json
import random
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.repository import store_context
from dataset.generate_dataset import SEED, expand_customers, expand_merchants, expand_triggers, load_seeds


def seed_demo(db: Session, seed_dir: Path = Path("dataset")) -> dict[str, int]:
    categories, merchant_seeds, customer_seeds, trigger_seeds = load_seeds(seed_dir.resolve())
    rnd = random.Random(SEED)
    merchants = expand_merchants(merchant_seeds, rnd)
    customers = expand_customers(customer_seeds, merchants, rnd)
    triggers = expand_triggers(trigger_seeds, merchants, customers, rnd)
    delivered = datetime.now(timezone.utc).isoformat()
    for slug, payload in categories.items():
        store_context(db, "category", slug, 1, payload, delivered)
    for scope, rows, key in (("merchant", merchants, "merchant_id"), ("customer", customers, "customer_id"), ("trigger", triggers, "id")):
        for payload in rows:
            store_context(db, scope, payload[key], 1, payload, delivered)
    return {"category": len(categories), "merchant": len(merchants), "customer": len(customers), "trigger": len(triggers)}

