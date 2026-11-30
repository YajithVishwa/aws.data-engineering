"""Read every shard of the Kinesis stream and checkpoint the last sequence number per shard.

Re-runnable: the next run starts AFTER the checkpoint. --reset reads from TRIM_HORIZON again.

Usage:  .venv\\Scripts\\python.exe -m src.streaming.kinesis.consumer [--reset]
"""
import argparse
import json
from collections import Counter
from pathlib import Path

from src.streaming.localstack import client
from src.streaming.kinesis.producer import STREAM

CHECKPOINT = Path(__file__).resolve().parents[3] / "local" / "output" / "kinesis-checkpoint.json"


def load_checkpoint(reset):
    if reset or not CHECKPOINT.exists():
        return {}
    return json.loads(CHECKPOINT.read_text(encoding="utf-8"))


def save_checkpoint(state):
    CHECKPOINT.parent.mkdir(parents=True, exist_ok=True)
    CHECKPOINT.write_text(json.dumps(state, indent=2), encoding="utf-8")


def shard_iterator(kinesis, shard_id, checkpoint):
    if shard_id in checkpoint:
        return kinesis.get_shard_iterator(
            StreamName=STREAM,
            ShardId=shard_id,
            ShardIteratorType="AFTER_SEQUENCE_NUMBER",
            StartingSequenceNumber=checkpoint[shard_id],
        )["ShardIterator"]
    return kinesis.get_shard_iterator(StreamName=STREAM, ShardId=shard_id, ShardIteratorType="TRIM_HORIZON")[
        "ShardIterator"
    ]


def read_shard(kinesis, shard_id, checkpoint, limit, event_types):
    iterator = shard_iterator(kinesis, shard_id, checkpoint)
    read = 0
    while iterator:
        resp = kinesis.get_records(ShardIterator=iterator, Limit=limit)
        for record in resp["Records"]:
            event = json.loads(record["Data"])
            event_types[event.get("event_type")] += 1
            checkpoint[shard_id] = record["SequenceNumber"]
            read += 1
        # Caught up on an open shard. A closed shard ends on its own when NextShardIterator is None.
        if not resp["Records"] and resp.get("MillisBehindLatest", 0) == 0:
            break
        iterator = resp.get("NextShardIterator")
    return read


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=500)
    parser.add_argument("--reset", action="store_true")
    args = parser.parse_args()

    kinesis = client("kinesis")
    checkpoint = load_checkpoint(args.reset)
    shards = kinesis.list_shards(StreamName=STREAM)["Shards"]
    # Parents first: after a reshard the closed parent still holds older records for the same keys.
    ordered = sorted(shards, key=lambda s: (s.get("ParentShardId") is not None, s["ShardId"]))

    event_types = Counter()
    total = 0
    for shard in ordered:
        n = read_shard(kinesis, shard["ShardId"], checkpoint, args.limit, event_types)
        state = "closed" if shard["SequenceNumberRange"].get("EndingSequenceNumber") else "open"
        print(f"{shard['ShardId']} ({state}, parent={shard.get('ParentShardId')}): {n} records")
        total += n
    save_checkpoint(checkpoint)

    print(f"total={total}")
    for event_type, n in event_types.most_common():
        print(f"  {event_type}: {n}")


if __name__ == "__main__":
    main()
