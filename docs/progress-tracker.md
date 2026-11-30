# Progress Tracker

Tick items as you complete them.

## Phase 0 — Guardrails (set up for you)
- [x] Budgets $10/month + $1.50/day (credits excluded), anomaly detection, alerts topic, CloudTrail — 2026-11-21
- [x] Decision: stay on Free plan — 2026-11-21
- [x] Platform: venv, data generator, Docker stack — 2026-11-21
- [ ] **You:** confirm SNS subscription email
- [ ] **You:** enable root MFA
- [ ] **You:** start Docker Desktop once to check it works (needed from Phase 3)

## Phase 1 — S3 data lake ([lab](../labs/phase-01-s3-data-lake/README.md))
- [ ] Task 1: `01-data-lake.yaml` deployed (5 buckets, security, lifecycle, logging, EventBridge)
- [ ] Task 2: `upload.py` + tests, data in raw with partitions
- [ ] Task 3: versioning experiment + notes
- [ ] Task 4: `docs/service-notes/s3.md`
- [x] Follow-up fixes done 2026-11-24: analytics expiry removed · upload.py rerun exits 0 + ContentType via `Path.suffix` + tests pass · experiments/products.csv restored · s3.md Q6/Q7 corrected
- [ ] Optional leftovers: deploy-phase01.ps1 → `cloudformation deploy`; s3-versioning-lab.md still shows the old wrong commands; existing .jsonl objects still labelled text/csv

## Phase 2 — Catalog + Athena
- [ ] Crawler + database · [ ] Workgroup with scan limit · [ ] CTAS → Parquet · [ ] Partition projection · [ ] Iceberg MERGE + time travel

## Phase 3 — Batch ETL
- [ ] Local Spark dev + tests · [ ] Glue bronze → silver · [ ] Glue silver → gold · [ ] Data Quality · [ ] Python shell job · [ ] DataBrew · [ ] EMR theory notes

## Phase 4 — Databases & ingestion
- [ ] RDS + Secrets Manager · [ ] Glue JDBC incremental · [ ] DynamoDB + GSI · [ ] Streams → Lambda → S3 · [ ] DDB export → Athena · [ ] DMS theory notes

## Phase 5 — Streaming
- [ ] Kinesis on LocalStack · [ ] Firehose on LocalStack · [ ] Kafka · [ ] Spark Structured Streaming · [ ] SQS → Lambda micro-batch · [ ] EventBridge Pipes

## Phase 6 — Warehouse & lakehouse
- [ ] Iceberg star schema · [ ] SCD2 MERGE · [ ] Postgres star schema · [ ] Redshift DDL + design notes

## Phase 7 — Orchestration
- [ ] EventBridge rule · [ ] Step Functions pipeline · [ ] Scheduler · [ ] Glue Workflow · [ ] Airflow DAG

## Phase 8 — Security & governance
- [ ] Least-privilege roles · [ ] KMS + SSE-KMS · [ ] Lake Formation tags + filters · [ ] PII detection · [ ] S3 gateway endpoint

## Phase 9 — Monitoring
- [ ] Alarms · [ ] Dashboard · [ ] Logs Insights · [ ] CloudTrail investigation · [ ] Break-and-fix drills

## Phase 10 — IaC, CI/CD, BI
- [ ] Full rebuild from IaC · [ ] CodeBuild pipeline · [ ] Streamlit dashboard

## Phase 11 — Review
- [ ] Theory drills done · [ ] Practice exam 1 · [ ] Practice exam 2 · [ ] Exam booked: ____
