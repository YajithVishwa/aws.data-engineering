"""Firehose delivery stream: Kinesis -> S3 (GZIP), all on LocalStack.

Usage:  .venv\\Scripts\\python.exe -m src.streaming.firehose.delivery setup | status | put-direct
"""
import argparse
import gzip
import json

from src.streaming.localstack import REGION, client
from src.streaming.kinesis.producer import STREAM, ensure_stream

BUCKET = "retailflow-local-firehose"
DELIVERY_STREAM = "retailflow-clickstream-to-s3"
ACCOUNT = "000000000000"  # LocalStack's fixed account; the role is not enforced locally


def setup(buffer_seconds, buffer_mb):
    s3 = client("s3")
    if BUCKET not in [b["Name"] for b in s3.list_buckets()["Buckets"]]:
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})

    kinesis = client("kinesis")
    ensure_stream(kinesis, 2)
    stream_arn = kinesis.describe_stream_summary(StreamName=STREAM)["StreamDescriptionSummary"]["StreamARN"]

    firehose = client("firehose")
    if DELIVERY_STREAM in firehose.list_delivery_streams()["DeliveryStreamNames"]:
        print(f"{DELIVERY_STREAM} already exists")
        return
    role_arn = f"arn:aws:iam::{ACCOUNT}:role/retailflow-firehose-role"
    firehose.create_delivery_stream(
        DeliveryStreamName=DELIVERY_STREAM,
        DeliveryStreamType="KinesisStreamAsSource",
        KinesisStreamSourceConfiguration={"KinesisStreamARN": stream_arn, "RoleARN": role_arn},
        ExtendedS3DestinationConfiguration={
            "RoleARN": role_arn,
            "BucketARN": f"arn:aws:s3:::{BUCKET}",
            "Prefix": "clickstream/",
            "ErrorOutputPrefix": "errors/",
            "BufferingHints": {"IntervalInSeconds": buffer_seconds, "SizeInMBs": buffer_mb},
            "CompressionFormat": "GZIP",
        },
    )
    print(
        f"created {DELIVERY_STREAM}: {STREAM} -> s3://{BUCKET}/clickstream/ "
        f"(buffer {buffer_seconds}s or {buffer_mb} MB)"
    )


def status():
    s3 = client("s3")
    objects = s3.list_objects_v2(Bucket=BUCKET).get("Contents", [])
    total_records = 0
    for obj in objects:
        body = s3.get_object(Bucket=BUCKET, Key=obj["Key"])["Body"].read()
        if obj["Key"].endswith(".gz") or body[:2] == b"\x1f\x8b":
            body = gzip.decompress(body)
        text = body.decode("utf-8")
        # Firehose concatenates records with no delimiter, so count the object boundaries.
        records = text.count("}{") + 1 if text.strip() else 0
        total_records += records
        print(f"{obj['Key']}  {obj['Size']} bytes  ~{records} records")
    print(f"objects={len(objects)} records~{total_records}")


def put_direct(count):
    firehose = client("firehose")
    batch = [
        {"Data": (json.dumps({"event_id": f"direct-{i}", "event_type": "page_view"}) + "\n").encode("utf-8")}
        for i in range(count)
    ]
    resp = firehose.put_record_batch(DeliveryStreamName=DELIVERY_STREAM, Records=batch)
    print(f"put_record_batch failed={resp['FailedPutCount']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["setup", "status", "put-direct"])
    parser.add_argument("--buffer-seconds", type=int, default=60)
    parser.add_argument("--buffer-mb", type=int, default=1)
    parser.add_argument("--count", type=int, default=10)
    args = parser.parse_args()

    if args.action == "setup":
        setup(args.buffer_seconds, args.buffer_mb)
    elif args.action == "status":
        status()
    else:
        put_direct(args.count)


if __name__ == "__main__":
    main()
