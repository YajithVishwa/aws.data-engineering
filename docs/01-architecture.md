# Target Architecture — RetailFlow

## Free plan note
The diagram below is the *target* design the exam thinks in. On this Free-plan account:
DMS → Glue JDBC incremental extract · Kinesis/Firehose → LocalStack (+ SQS/Lambda on AWS) ·
EMR → Glue / local Spark · Redshift → Iceberg star schema in Athena + local Postgres ·
QuickSight → Streamlit. See [03-exam-coverage.md](03-exam-coverage.md).

## End-to-end data flow

```mermaid
flowchart LR
    subgraph Sources
        GEN[Python data<br/>generator]
        RDS[(RDS PostgreSQL<br/>orders DB)]
        DDB[(DynamoDB<br/>carts)]
        WEB[Clickstream<br/>producer]
    end

    subgraph Ingestion
        DMS[DMS<br/>full load + CDC]
        STR[DynamoDB Streams<br/>+ Lambda]
        KDS[Kinesis Data<br/>Streams]
        FH[Firehose<br/>→ Parquet]
        LAM[Lambda<br/>consumer]
    end

    subgraph Lake["S3 Data Lake (SSE-KMS)"]
        RAW[(raw / bronze)]
        CUR[(curated / silver)]
        GOLD[(analytics / gold)]
    end

    subgraph Processing
        CRAWL[Glue Crawlers<br/>+ Data Catalog]
        GJ[Glue ETL jobs<br/>+ Data Quality]
        EMR[EMR Serverless]
    end

    subgraph Consumption
        ATH[Athena]
        RS[Redshift Serverless<br/>+ Spectrum]
        QS[QuickSight]
    end

    GEN -->|batch CSV| RAW
    RDS --> DMS --> RAW
    DDB --> STR --> RAW
    WEB --> KDS --> FH --> RAW
    KDS --> LAM

    RAW --> CRAWL
    RAW --> GJ --> CUR --> GJ --> GOLD
    CUR --> EMR --> GOLD

    GOLD --> ATH --> QS
    GOLD -->|COPY| RS --> QS
    CRAWL -.catalog.-> ATH
    CRAWL -.catalog.-> RS
```

## Cross-cutting layers

```mermaid
flowchart TB
    ORCH["Orchestration: EventBridge (rules + Scheduler) → Step Functions → Glue / Lambda / Redshift Data API · SNS alerts · SQS DLQs · Airflow (local) / MWAA (theory)"]
    SEC["Security & governance: IAM roles · KMS · Secrets Manager · Lake Formation (LF-Tags, row/column filters) · Macie · VPC endpoints"]
    OPS["Operations: CloudWatch metrics/alarms/dashboards/Logs Insights · CloudTrail · Glue DQ results · Cost Budgets"]
    IAC["Delivery: CloudFormation / SAM · GitHub · CodeBuild / CodePipeline"]
```

## S3 layout

```
s3://retailflow-<acct>-raw/            # bronze: as-received, immutable
    orders/ingest_date=YYYY-MM-DD/
    customers/  products/  order_items/
    clickstream/year=/month=/day=/hour=/    (Firehose)
    dms/public/orders/                      (DMS full load + CDC)
    carts_changes/                          (DynamoDB Streams)
s3://retailflow-<acct>-curated/        # silver: cleaned, typed, deduped Parquet
s3://retailflow-<acct>-analytics/      # gold: aggregates & star schema, Parquet/Iceberg
s3://retailflow-<acct>-athena-results/
s3://retailflow-<acct>-scripts/        # Glue scripts, Lambda zips, DQ rules
s3://retailflow-<acct>-logs/           # S3 access logs, CloudTrail
```

## Datasets

| Dataset | Format | Volume | Key fields |
|---|---|---|---|
| customers | CSV | 5k rows | customer_id, name, email (PII), phone (PII), city, signup_date |
| products | CSV | 500 rows | product_id, name, category, price |
| orders | CSV / RDS | 50k rows | order_id, customer_id, order_ts, status, total |
| order_items | CSV / RDS | ~150k rows | order_id, product_id, qty, unit_price |
| clickstream | JSON (nested) | streamed | event_id, session_id, customer_id, event_type, product_id, ts, device{} |
| carts | DynamoDB items | ~1k | PK=customer_id, SK=product_id, qty, updated_at |

Data includes intentional **dirty records** (nulls, duplicates, bad dates, negative prices) so
cleaning and Data Quality rules have something to catch.
