"""Send order events (plus a few poison messages) to the retailflow-order-events queue (Lab 5).

Usage:  .venv\\Scripts\\python.exe scripts\\ingest\\send_order_events.py --count 500 --poison 5
"""
import argparse
import csv
import json
import random
import uuid
from datetime import datetime, timezone
from pathlib import Path

import boto3

QUEUE = "retailflow-order-events"
ORDERS_DIR = Path(__file__).resolve().parents[2] / "data" / "sample" / "orders"
STATUSES = ["PLACED", "SHIPPED", "DELIVERED", "CANCELLED", "RETURNED"]


def sample_orders(limit):
    rows = []
    for path in sorted(ORDERS_DIR.rglob("*.csv")):
        with path.open(encoding="utf-8") as f:
            rows.extend(csv.DictReader(f))
        if len(rows) >= limit:
            break
    return rows[:limit]


def order_event(row):
    return {
        "event_id": str(uuid.uuid4()),
        "order_id": row["order_id"],
        "customer_id": row["customer_id"],
        "status": random.choice(STATUSES),
        "order_total": row["order_total"],
        "event_ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def poison_body(i):
    return "not-json" if i % 2 == 0 else json.dumps({"order_id": f"BAD{i}", "status": "PLACED"})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--poison", type=int, default=5)
    args = parser.parse_args()

    sqs = boto3.client("sqs")
    queue_url = sqs.get_queue_url(QueueName=QUEUE)["QueueUrl"]

    bodies = [json.dumps(order_event(r)) for r in sample_orders(args.count)]
    bodies += [poison_body(i) for i in range(args.poison)]
    random.shuffle(bodies)

    sent, failed = 0, 0
    for start in range(0, len(bodies), 10):
        entries = [{"Id": str(i), "MessageBody": b} for i, b in enumerate(bodies[start : start + 10])]
        resp = sqs.send_message_batch(QueueUrl=queue_url, Entries=entries)
        sent += len(resp.get("Successful", []))
        failed += len(resp.get("Failed", []))

    print(f"queue={QUEUE} sent={sent} failed={failed} (including {args.poison} poison messages)")


if __name__ == "__main__":
    main()
