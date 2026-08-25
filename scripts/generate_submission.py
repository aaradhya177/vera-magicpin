#!/usr/bin/env python3
import argparse
import json
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.composer import compose
from dataset.generate_dataset import SEED, expand_customers, expand_merchants, expand_triggers, load_seeds, write_test_pairs


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate and validate the 30-line Vera challenge submission")
    parser.add_argument("--dataset", type=Path, default=Path("dataset"))
    parser.add_argument("--output", type=Path, default=Path("submission.jsonl"))
    args = parser.parse_args()

    rnd = random.Random(SEED)
    categories, m_seeds, c_seeds, t_seeds = load_seeds(args.dataset.resolve())
    merchants = expand_merchants(m_seeds, rnd)
    customers = expand_customers(c_seeds, merchants, rnd)
    triggers = expand_triggers(t_seeds, merchants, customers, rnd)
    merchant_map = {m["merchant_id"]: m for m in merchants}
    customer_map = {c["customer_id"]: c for c in customers}
    trigger_map = {t["id"]: t for t in triggers}

    with tempfile.TemporaryDirectory() as temp:
        temp_path = Path(temp)
        write_test_pairs(temp_path, triggers, rnd)
        pairs = json.loads((temp_path / "test_pairs.json").read_text())["pairs"]

    lines = []
    for pair in pairs:
        merchant = merchant_map[pair["merchant_id"]]
        trigger = trigger_map[pair["trigger_id"]]
        customer = customer_map.get(pair.get("customer_id"))
        result = compose(categories[merchant["category_slug"]], merchant, trigger, customer)
        line = {"test_id": pair["test_id"], **result}
        required = {"body", "cta", "send_as", "suppression_key", "rationale"}
        if not required.issubset(line) or not line["body"]:
            raise ValueError(f"Invalid result for {pair['test_id']}")
        lines.append(json.dumps(line, ensure_ascii=False))

    if len(lines) != 30:
        raise ValueError(f"Expected 30 lines, got {len(lines)}")
    args.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(lines)} validated messages to {args.output}")


if __name__ == "__main__":
    main()
