"""Clickstream events from data/sample/clickstream/*.jsonl, shared by the Kinesis and Kafka producers."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLICKSTREAM_DIR = ROOT / "data" / "sample" / "clickstream"


def clickstream_events(limit=None):
    count = 0
    for path in sorted(CLICKSTREAM_DIR.glob("*.jsonl")):
        with path.open(encoding="utf-8") as f:
            for line in f:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not event.get("event_id"):
                    continue
                yield event
                count += 1
                if limit and count >= limit:
                    return


def partition_key(event):
    """session_id keeps one session's events on one shard/partition, in order."""
    return event.get("session_id") or event["event_id"]
