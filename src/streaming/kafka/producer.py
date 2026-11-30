"""Send sample clickstream events to local Kafka (the MSK substitute).

Usage:  .venv\\Scripts\\python.exe -m src.streaming.kafka.producer --limit 2000 --partitions 3
"""
import argparse
import json
from collections import Counter

from kafka import KafkaProducer
from kafka.admin import KafkaAdminClient, NewTopic
from kafka.errors import TopicAlreadyExistsError

from src.streaming.sample_events import clickstream_events, partition_key

BOOTSTRAP = "localhost:9092"
TOPIC = "retailflow.clickstream"


def ensure_topic(partitions):
    admin = KafkaAdminClient(bootstrap_servers=BOOTSTRAP)
    try:
        admin.create_topics([NewTopic(name=TOPIC, num_partitions=partitions, replication_factor=1)])
        print(f"created topic {TOPIC} with {partitions} partitions")
    except TopicAlreadyExistsError:
        pass
    finally:
        admin.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=2000)
    parser.add_argument("--partitions", type=int, default=3)
    args = parser.parse_args()

    ensure_topic(args.partitions)
    producer = KafkaProducer(
        bootstrap_servers=BOOTSTRAP,
        acks="all",
        retries=5,
        linger_ms=20,
        compression_type="gzip",
        key_serializer=lambda k: k.encode("utf-8"),
        value_serializer=lambda v: json.dumps(v).encode("utf-8"),
    )

    futures = [producer.send(TOPIC, key=partition_key(event), value=event) for event in clickstream_events(args.limit)]
    producer.flush()

    partitions = Counter(f.get(timeout=30).partition for f in futures)
    producer.close()
    print(f"topic={TOPIC} sent={len(futures)}")
    for partition, n in sorted(partitions.items()):
        print(f"  partition {partition}: {n}")


if __name__ == "__main__":
    main()
