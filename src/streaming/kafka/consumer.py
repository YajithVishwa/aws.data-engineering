"""Consume the clickstream topic as a consumer group and report lag per partition.

Usage:  .venv\\Scripts\\python.exe -m src.streaming.kafka.consumer --from-beginning
"""
import argparse
import json
from collections import Counter

from kafka import KafkaConsumer

from src.streaming.kafka.producer import BOOTSTRAP, TOPIC


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--group", default="retailflow-analytics")
    parser.add_argument("--idle-seconds", type=int, default=10)
    parser.add_argument("--from-beginning", action="store_true")
    args = parser.parse_args()

    consumer = KafkaConsumer(
        TOPIC,
        bootstrap_servers=BOOTSTRAP,
        group_id=args.group,
        enable_auto_commit=False,  # commit after processing: a crash re-reads instead of skipping
        auto_offset_reset="earliest" if args.from_beginning else "latest",
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        consumer_timeout_ms=args.idle_seconds * 1000,
    )

    per_partition = Counter()
    event_types = Counter()
    for message in consumer:
        per_partition[message.partition] += 1
        event_types[message.value.get("event_type")] += 1
        if sum(per_partition.values()) % 200 == 0:
            consumer.commit()
    consumer.commit()

    assigned = consumer.assignment()
    end_offsets = consumer.end_offsets(list(assigned)) if assigned else {}
    print(f"group={args.group} consumed={sum(per_partition.values())}")
    for tp in sorted(assigned, key=lambda t: t.partition):
        lag = end_offsets[tp] - consumer.position(tp)
        print(f"  partition {tp.partition}: read={per_partition[tp.partition]} lag={lag}")
    for event_type, n in event_types.most_common():
        print(f"  {event_type}: {n}")
    consumer.close()


if __name__ == "__main__":
    main()
