# Lab 5 — Streaming: Kinesis, Firehose, Kafka, SQS, EventBridge Pipes

**Domain focus:** Data Ingestion & Transformation (34%)
**Time:** 10–12 hours · **Cost:** under $1 of credits (SQS, Lambda and Pipes at this scale cost cents; Kinesis, Firehose and Kafka run locally)
**Prerequisites:** Lab 4 done (the cart table and its stream), Docker Desktop running, `aws login` active

## Scenario
RetailFlow's website emits a constant stream of clickstream events, and the order service publishes status changes as
messages. Analysts want both in the lake within minutes, not the next morning:
- **Clickstream** must keep per-session order, survive a traffic spike (resharding) and land in S3 compressed.
- **Order events** arrive one at a time but should land as a few large files, not thousands of tiny ones, and a single bad
  message must never block the good ones.
- **Cart checkouts** from DynamoDB need to reach a queue without writing a Lambda just to filter them.

Kinesis Data Streams, Firehose, MSK and Managed Flink are blocked on the Free plan, so they run locally with the same APIs
(LocalStack, Apache Kafka, Spark Structured Streaming). SQS, Lambda and EventBridge Pipes run on AWS.

## Architecture

```
data/sample/clickstream ──producer.py──► Kinesis retailflow-clickstream (LocalStack, 2→4 shards)
                                             ├── consumer.py (per-shard checkpoints, parents before children)
                                             └── Firehose retailflow-clickstream-to-s3 ──► s3://retailflow-local-firehose/clickstream/ (GZIP)

data/sample/clickstream ──kafka producer──► Kafka topic retailflow.clickstream (3 partitions) ──► consumer group (manual commits, lag)
data/sample/clickstream ──Spark Structured Streaming──► 15-min windows, 30-min watermark ──► local/output/clickstream_windows

send_order_events.py ──► SQS retailflow-order-events ──► Lambda retailflow-sqs-batcher ──► s3://<raw>/events/orders/dt=…/
                                  └── 3 failed receives ──► SQS retailflow-order-events-dlq

DynamoDB retailflow-carts ──Streams──► EventBridge Pipe (filter: OPEN→PAID, TTL REMOVE) ──► SQS retailflow-cart-events
```

## Cost rules
| Resource | Cost | Rule |
|---|---|---|
| LocalStack, Kafka, Spark | free (Docker) | Stop the containers when you finish (`run-streaming-local.ps1 -Step down`). |
| SQS, Lambda, EventBridge Pipes | cents | Fine to keep during the lab; delete with the teardown script after. |
| Real Kinesis / Firehose / MSK | blocked | Never needed. The boto3 code is identical; only the endpoint differs. |

---

## Task 1 — Kinesis producer, consumer and resharding (local)
- [x] `src/streaming/localstack.py` builds boto3 clients pointed at LocalStack; no code change is needed to target real Kinesis.
- [x] `src/streaming/kinesis/producer.py` sends events with `PutRecords` in batches of up to 500, using **`session_id` as the
      partition key** so one session's events stay ordered on one shard. Failed records (throttling) are retried on their own,
      with exponential backoff, because `PutRecords` is not all-or-nothing.
- [x] `src/streaming/kinesis/consumer.py` reads every shard, **parents before children**, and checkpoints the last sequence
      number per shard to `local/output/kinesis-checkpoint.json`. The next run starts `AFTER_SEQUENCE_NUMBER`.
- [x] `src/streaming/kinesis/reshard.py` calls `UpdateShardCount` (2 → 4) and prints the closed parents and open children.

## Task 2 — Firehose delivery to S3 (local)
- [x] `src/streaming/firehose/delivery.py setup` creates a delivery stream with **Kinesis as the source**, buffering hints
      (60 s or 1 MB), GZIP compression and an error prefix.
- [x] `status` lists the delivered objects and counts records. Firehose concatenates records with no delimiter, which is why
      producers add a newline.
- [x] `put-direct` shows that a delivery stream with a Kinesis source rejects direct `PutRecordBatch` calls.

## Task 3 — Kafka (the MSK substitute)
- [x] `src/streaming/kafka/producer.py` creates a 3-partition topic and produces with `acks=all`, retries, `linger_ms` batching
      and gzip. Keys are `session_id`, so ordering per session holds within a partition.
- [x] `src/streaming/kafka/consumer.py` joins a consumer group with **auto-commit off**, commits after processing and prints
      the lag per partition. Run two consumers in the same group to watch partitions rebalance.

## Task 4 — Windowed aggregation with Spark Structured Streaming (the Flink substitute)
- [x] `src/streaming/spark/clickstream_windows.py` reads the clickstream folder as a stream, parses `event_ts`, applies a
      **30-minute watermark**, deduplicates on `event_id`, and counts events and distinct sessions per **15-minute tumbling
      window** and event type.
- [x] Output is written per micro-batch with `foreachBatch`; the query runs with `trigger(availableNow=True)` so it processes
      what exists and stops.

## Task 5 — SQS → Lambda micro-batcher with a DLQ (AWS)
**`infrastructure/cloudformation/05-streaming.yaml`** → stack **`retailflow-05-streaming`**, deployed by
**`scripts/setup/deploy-phase05.ps1`** (zips the handler and uploads it under a content hash, so code changes redeploy).
- [x] Queue `retailflow-order-events`: visibility timeout 180 s (6× the Lambda timeout), SSE, redrive to
      `retailflow-order-events-dlq` after **3 receives**.
- [x] Lambda `retailflow-sqs-batcher` (`src/streaming/lambdas/sqs_batcher/handler.py`): validates each message, writes all valid
      ones as **one JSONL object per batch** to `events/orders/dt=YYYY-MM-DD/<first messageId>.jsonl` (deterministic key, so a
      retried batch overwrites), and returns only the bad messages in **`batchItemFailures`**.
- [x] Event source mapping: batch size 100, batching window 20 s, `ReportBatchItemFailures`, **maximum concurrency 2**.
- [x] `tests/unit/test_sqs_batcher.py` covers parsing, splitting good from bad, the object key and the handler with a fake S3.
- [x] `scripts/ingest/send_order_events.py` sends 500 events plus a few poison messages to prove the DLQ path.

## Task 6 — EventBridge Pipes from DynamoDB Streams (AWS)
- [x] Pipe `retailflow-cart-events-pipe`: source is the cart table's stream, target the `retailflow-cart-events` queue.
- [x] **Filters** pass only checkouts (`MODIFY` where the old status is `OPEN` and the new one `PAID`) and **TTL expiries**
      (`REMOVE` by the `dynamodb.amazonaws.com` service principal). Everything else is dropped before it costs anything.
- [x] Retries are capped at 3 with a DLQ.

## How to run
```powershell
.\scripts\setup\run-streaming-local.ps1 -Step up
.\scripts\setup\run-streaming-local.ps1 -Step kinesis
.\scripts\setup\run-streaming-local.ps1 -Step reshard
.\scripts\setup\run-streaming-local.ps1 -Step firehose
.\scripts\setup\run-streaming-local.ps1 -Step kafka
.\scripts\setup\run-streaming-local.ps1 -Step spark
.\scripts\setup\deploy-phase05.ps1
.\.venv\Scripts\python.exe scripts\ingest\send_order_events.py --count 500 --poison 5
```

## Exam notes
1. Kinesis shard limits (1 MB/s or 1,000 records/s in, 2 MB/s out), hot shards, partition key choice, resharding and why
   consumers must read parent shards first.
2. Enhanced fan-out vs shared throughput; KCL checkpoints in DynamoDB; on-demand vs provisioned streams.
3. Firehose buffering (size vs interval), format conversion to Parquet with a Glue schema, dynamic partitioning, error prefixes.
4. MSK vs Kinesis: retention, ordering, consumer groups vs shards, MSK Serverless, MSK Connect.
5. Managed Flink windows (tumbling, sliding, session), watermarks and late data; how Spark's watermark behaves the same way.
6. SQS standard vs FIFO, visibility timeout, DLQ and redrive, Lambda partial batch responses, maximum concurrency.
7. EventBridge Pipes: source → filter → enrichment → target, and when a Pipe replaces a "glue" Lambda.

## Cleanup
```powershell
.\scripts\setup\run-streaming-local.ps1 -Step down
.\scripts\teardown\teardown-phase05.ps1
```
