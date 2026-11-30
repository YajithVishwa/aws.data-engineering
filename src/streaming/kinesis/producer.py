"""Send sample clickstream events to the LocalStack Kinesis stream (Lab 5, Task 1).

Usage:  .venv\\Scripts\\python.exe -m src.streaming.kinesis.producer --limit 2000 --shards 2
"""
import argparse
import json
import time
from collections import Counter

from src.streaming.localstack import client
from src.streaming.sample_events import clickstream_events, partition_key

STREAM = "retailflow-clickstream"


def ensure_stream(kinesis, shards):
    if STREAM not in kinesis.list_streams()["StreamNames"]:
        kinesis.create_stream(StreamName=STREAM, ShardCount=shards)
    kinesis.get_waiter("stream_exists").wait(StreamName=STREAM)


def put_batch(kinesis, records, shard_counts, attempts=5):
    """PutRecords is not all-or-nothing: retry only the failed records, with backoff."""
    pending = records
    for attempt in range(attempts):
        resp = kinesis.put_records(StreamName=STREAM, Records=pending)
        retry = []
        for record, result in zip(pending, resp["Records"]):
            if "ErrorCode" in result:
                retry.append(record)
            else:
                shard_counts[result["ShardId"]] += 1
        if not retry:
            return 0
        pending = retry
        time.sleep(0.2 * 2**attempt)
    return len(pending)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=2000)
    parser.add_argument("--shards", type=int, default=2)
    parser.add_argument("--batch", type=int, default=500)
    args = parser.parse_args()

    kinesis = client("kinesis")
    ensure_stream(kinesis, args.shards)

    shard_counts = Counter()
    batch, sent, failed = [], 0, 0
    for event in clickstream_events(args.limit):
        batch.append({"Data": json.dumps(event).encode("utf-8"), "PartitionKey": partition_key(event)})
        if len(batch) == args.batch:
            failed += put_batch(kinesis, batch, shard_counts)
            sent += len(batch)
            batch = []
    if batch:
        failed += put_batch(kinesis, batch, shard_counts)
        sent += len(batch)

    print(f"stream={STREAM} sent={sent} failed={failed}")
    for shard_id, n in sorted(shard_counts.items()):
        print(f"  {shard_id}: {n}")


if __name__ == "__main__":
    main()
