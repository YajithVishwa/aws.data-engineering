# Plan Map — RetailFlow Data Platform (Free plan edition)

**Goal:** pass DEA-C01 by building one connected platform yourself, lab by lab.
**Account:** AWS Free plan, `ap-southeast-2` (Sydney). Some exam services are blocked on the Free
plan — those are practiced **locally in Docker** (same APIs / same concepts) or as **theory drills**.
**Duration:** ~10 weeks at 8–10 hrs/week.

## How this works

```mermaid
flowchart LR
    A[Read lab brief<br/>labs/phase-NN/README.md] --> B[Build it yourself<br/>code + IaC + notes]
    B --> C[Self-check<br/>run it, query it, tear it down]
    C --> D[Next lab]
```

- **Claude builds the platform** (data, tooling, briefs). **You build the solution.**
- Stuck? Ask for a *hint* — you get a nudge, not the answer.

**Legend:** ☁️ AWS hands-on (Free plan) · 💻 Local Docker substitute · 📘 Theory drill

## Exam domains → phases

| # | Domain | Weight | Phases |
|---|---|---|---|
| 1 | Data Ingestion and Transformation | 34% | 3, 4, 5, 7 |
| 2 | Data Store Management | 26% | 1, 2, 4, 6 |
| 3 | Data Operations and Support | 22% | 7, 9, 10 |
| 4 | Data Security and Governance | 18% | 0, 8 (+ inside every phase) |

## Roadmap

```mermaid
flowchart LR
    P0[0 Guardrails ✅] --> P1[1 S3 lake] --> P2[2 Catalog +<br/>Athena] --> P3[3 Batch ETL]
    P3 --> P4[4 Databases &<br/>ingestion] --> P5[5 Streaming] --> P6[6 Warehouse /<br/>lakehouse]
    P6 --> P7[7 Orchestration] --> P8[8 Security &<br/>governance] --> P9[9 Monitoring] --> P10[10 IaC, CI/CD, BI] --> P11[11 Exam review]
```

---

## Phase 0 — Guardrails ✅ (done 2026-11-21)
Budgets, anomaly detection, alert topic, CloudTrail. Your remaining manual steps: root MFA,
confirm SNS email. Details: [phases/phase-00-account-setup.md](phases/phase-00-account-setup.md).

## Phase 1 — S3 data lake (Week 1) → [lab brief](../labs/phase-01-s3-data-lake/README.md)
| You build | Mode |
|---|---|
| CloudFormation for 5 buckets (raw/curated/analytics/athena-results/scripts): encryption, versioning, block public access, TLS-only policy, lifecycle, access logs, EventBridge notifications | ☁️ |
| Python uploader → Hive-style partitions (`key=value/`), multipart, idempotent | ☁️ |
| Versioning experiment (overwrite, delete, restore) | ☁️ |
| Notes: storage classes, consistency, prefixes & request rates, formats | 📘 |

## Phase 2 — Glue Data Catalog + Athena (Week 2)
| You build | Mode |
|---|---|
| Glue crawler + database over raw; inspect schemas, classifiers, partitions | ☁️ |
| Athena workgroup with per-query scan limit, results bucket, encryption | ☁️ |
| CTAS CSV → Parquet (Snappy, partitioned); compare bytes scanned | ☁️ |
| Partition management: `MSCK REPAIR` vs `ALTER TABLE ADD PARTITION` vs partition projection | ☁️ |
| Iceberg table: `MERGE`, time travel, `OPTIMIZE`, `VACUUM` | ☁️ |
| Notes: federated query, Athena for Spark, Glue Schema Registry | 📘 |

## Phase 3 — Batch ETL (Weeks 3–4)
| You build | Mode |
|---|---|
| Develop PySpark transforms locally in the AWS Glue Docker image + pytest | 💻 |
| Glue job bronze → silver (dedupe, types, bad-record quarantine, Parquet, partitions, bookmarks) | ☁️ |
| Glue job silver → gold (daily sales, customer LTV, funnel) | ☁️ |
| Glue Data Quality ruleset (DQDL) + fail/warn behaviour | ☁️ |
| Glue Python shell job (cheap small task) | ☁️ |
| DataBrew profile job + recipe on products | ☁️ |
| EMR (EC2 node types, Spot, EMRFS, EMR Serverless, EMR on EKS), Hive/Presto/HBase | 📘 (EMR blocked) |

## Phase 4 — Databases & batch ingestion (Week 5)
| You build | Mode |
|---|---|
| RDS PostgreSQL `db.t4g.micro`, load orders; credentials in Secrets Manager | ☁️ |
| Glue JDBC connection + incremental extract using a watermark (`updated_at`) — your "CDC-lite" | ☁️ |
| DynamoDB `carts` table: PK/SK design, GSI, on-demand capacity, TTL | ☁️ |
| DynamoDB Streams → Lambda → S3 change log | ☁️ |
| DynamoDB export to S3 → Athena | ☁️ |
| DMS (instances, endpoints, full load / CDC, table mappings, SCT, DMS Serverless), AppFlow, DataSync, Transfer Family, Snow, Aurora zero-ETL | 📘 (DMS blocked) |

## Phase 5 — Streaming (Week 6)
| You build | Mode |
|---|---|
| **Kinesis Data Streams** producer/consumer with boto3 against LocalStack (identical API: shards, partition keys, sequence numbers, `GetRecords`, resharding) | 💻 |
| **Firehose** delivery stream → S3 with buffering on LocalStack | 💻 |
| **Kafka** in Docker: topics, partitions, consumer groups, offsets (= MSK concepts) | 💻 |
| Spark Structured Streaming windows + watermarks (= Flink / Glue streaming concepts) | 💻 |
| SQS → Lambda micro-batcher writing to S3 (batch size, batch window, DLQ, partial batch failure) | ☁️ |
| EventBridge Pipes: DynamoDB stream → filter → SQS | ☁️ |
| Kinesis limits & errors, enhanced fan-out, KCL, Firehose transforms/format conversion, MSK Serverless/Connect, Managed Flink | 📘 |

## Phase 6 — Warehouse & lakehouse (Week 7)
| You build | Mode |
|---|---|
| Gold **star schema** (fact_sales, dim_customer, dim_product, dim_date) as Iceberg tables queried by Athena | ☁️ |
| SCD Type 2 `dim_customer` with Iceberg `MERGE` | ☁️ |
| Same star schema in local Postgres using Redshift-style SQL: `COPY`-like loads, materialized views, `MERGE`, stored procedure | 💻 |
| Write Redshift DDL with DISTSTYLE/DISTKEY/SORTKEY choices + justification | 📘 |
| Redshift: RA3/Serverless, Spectrum, WLM, concurrency scaling, data sharing, federated query, streaming ingestion, zero-ETL, `VACUUM`/`ANALYZE` | 📘 (Redshift blocked) |

## Phase 7 — Orchestration (Week 8)
| You build | Mode |
|---|---|
| EventBridge rule: object created in raw → start pipeline | ☁️ |
| Step Functions: crawler → silver job → DQ → gold job → SNS, with Retry/Catch | ☁️ |
| EventBridge Scheduler nightly run | ☁️ |
| Glue Workflow + triggers version of the same pipeline | ☁️ |
| Airflow in Docker with an equivalent DAG (= MWAA) | 💻 |
| MWAA environment classes, DAGs in S3, requirements/plugins | 📘 |

## Phase 8 — Security & governance (Week 9)
| You build | Mode |
|---|---|
| Least-privilege IAM roles per component; review with IAM Access Analyzer | ☁️ |
| Customer-managed KMS key; SSE-KMS bucket defaults + bucket policy enforcement | ☁️ |
| Lake Formation: register lake, grants, LF-Tags, column + row filters, test as "analyst" role | ☁️ |
| PII detection + masking in Glue (Detect sensitive data transform) — Macie substitute | ☁️ |
| S3 gateway VPC endpoint + endpoint policy | ☁️ |
| Macie, Redshift RLS/DDM, AWS Config rules, data sharing/Data Exchange, GDPR/residency | 📘 |

## Phase 9 — Monitoring & troubleshooting (Week 9)
| You build | Mode |
|---|---|
| CloudWatch alarms (Glue failure, Lambda errors, SQS age, DQ score) → `retailflow-alerts` | ☁️ |
| CloudWatch dashboard + Logs Insights queries | ☁️ |
| Athena table over CloudTrail logs; investigate a "who deleted it?" incident | ☁️ |
| Break-and-fix drills (Claude breaks something, you fix it) | ☁️ |

## Phase 10 — IaC, CI/CD & BI (Week 10)
| You build | Mode |
|---|---|
| All stacks deployable from scratch (CloudFormation/SAM) | ☁️ |
| CodeBuild project that tests + uploads Glue scripts (or GitHub Actions) | ☁️ |
| Streamlit dashboard over Athena gold tables (QuickSight substitute) | 💻 |
| QuickSight (SPICE, RLS, datasets), CDK, OpenSearch, SageMaker data prep | 📘 |

## Phase 11 — Exam review (Week 11)
- Rebuild everything from IaC, run the pipeline end-to-end, tear down non-guardrail stacks.
- Theory drills for every 📘 item; official AWS practice question set.
- Whole-platform health check with `verify-platform.ps1`.

---

## Session routine
1. `aws login` (if expired) → `.\scripts\utils\check-costs.ps1`
2. Open the current lab brief; work; commit notes to `docs/service-notes/`.
3. Run the lab's self-check steps.
4. Stop RDS / Glue sessions / Docker containers you don't need.
5. Tick `docs/progress-tracker.md`.
