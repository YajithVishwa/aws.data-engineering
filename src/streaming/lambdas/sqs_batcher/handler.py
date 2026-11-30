"""SQS -> S3 micro-batcher (Lab 5, Task 4).

Valid messages are written as ONE JSONL object per batch. Bad messages are returned as
batchItemFailures, so only they are retried and, after 3 receives, moved to the DLQ.
"""
import json
import os
from datetime import datetime, timezone

import boto3

REQUIRED = ("order_id", "customer_id", "status", "event_ts")

s3 = boto3.client("s3")  # created once per container and reused across invocations


def parse(record):
    body = json.loads(record["body"])
    if not isinstance(body, dict):
        raise ValueError("body is not a JSON object")
    missing = [k for k in REQUIRED if not body.get(k)]
    if missing:
        raise ValueError(f"missing fields: {missing}")
    body["message_id"] = record["messageId"]
    return body


def split(records):
    good, failures = [], []
    for record in records:
        try:
            good.append(parse(record))
        except (ValueError, json.JSONDecodeError):
            failures.append({"itemIdentifier": record["messageId"]})
    return good, failures


def object_key(prefix, records, now):
    """The first messageId makes the key deterministic: a retried batch overwrites instead of duplicating."""
    return f"{prefix}/dt={now:%Y-%m-%d}/{records[0]['messageId']}.jsonl"


def to_jsonl(rows):
    return "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)


def handler(event, context):
    records = event.get("Records", [])
    good, failures = split(records)
    if good:
        s3.put_object(
            Bucket=os.environ["RAW_BUCKET"],
            Key=object_key(os.environ.get("PREFIX", "events/orders"), records, datetime.now(timezone.utc)),
            Body=to_jsonl(good).encode("utf-8"),
            ContentType="application/x-ndjson",
        )
    print(json.dumps({"received": len(records), "written": len(good), "failed": len(failures)}))
    return {"batchItemFailures": failures}
