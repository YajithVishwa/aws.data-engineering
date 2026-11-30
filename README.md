# RetailFlow — AWS Data Engineering Project (DEA-C01 Prep)

A hands-on, end-to-end data platform for a fictional e-commerce company, built **by you**, lab by
lab, on an AWS **Free plan** account.

> **Project site:** https://yajithvishwa.github.io/aws.data-engineering/ (lab pages and a code browser, rebuilt with `.venv\Scripts\python.exe scripts\site\build_site.py`)
>
> **Start here:** [docs/00-plan-map.md](docs/00-plan-map.md) → [labs/README.md](labs/README.md) → [Lab 1](labs/phase-01-s3-data-lake/README.md)

## Quick start

```powershell
aws login
```

```powershell
.\scripts\utils\check-costs.ps1
```

(First time on a new machine: `python -m venv .venv` then `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.)

## Repository layout

```
aws.data-engineering/
├── labs/                      ← lab briefs (what YOU build)
├── docs/
│   ├── 00-plan-map.md         ← master plan (AWS / local / theory per phase)
│   ├── 01-architecture.md     ← target architecture + data flow
│   ├── 02-cost-guardrails.md  ← Free plan limits, blocked services, teardown rules
│   ├── 03-exam-coverage.md    ← every exam service → where/how you practice it
│   ├── progress-tracker.md
│   ├── phases/                ← what was set up / learned per phase
│   └── service-notes/         ← YOUR exam notes + theory-only/ drills
├── data/
│   ├── generator/             ← synthetic dirty e-commerce data (provided)
│   ├── sample/                ← generated data (git-ignored)
│   └── schemas/
├── config/project.env         ← region, account, bucket names (git-ignored)
├── infrastructure/
│   ├── cloudformation/        ← 00-* provided; 01+ you write
│   ├── iam-policies/
│   └── parameters/
├── local/                     ← Docker: LocalStack, Kafka, Postgres, Glue-Spark (Airflow later)
├── src/
│   ├── ingestion/             ← batch_upload, jdbc_incremental, dynamodb_streams, sqs_microbatch, local_streaming/
│   ├── transformation/        ← glue_jobs, glue_data_quality, databrew, spark_local
│   ├── orchestration/         ← step_functions, eventbridge, glue_workflows, airflow_local
│   ├── analytics/             ← athena, lakehouse_iceberg, warehouse_postgres, redshift_theory, dashboard_streamlit
│   ├── governance/            ← lake_formation, kms, pii_detection, secrets
│   └── monitoring/            ← cloudwatch_alarms, dashboards, cloudtrail
├── scripts/                   ← setup/ (deploy), teardown/, utils/ (check-costs, env loader)
└── tests/                     ← unit/ + data_quality/
```

## Who does what
| Claude (platform) | You (the data engineer) |
|---|---|
| Plan, lab briefs, sample data, Docker stack, guardrails, reviews, hints | All lab solutions: templates, code, SQL, notes |

## Golden rules
1. Run `check-costs.ps1` at the start and end of every session.
2. Everything via IaC or scripts — it must be rebuildable.
3. Stop RDS, Glue sessions and Docker containers when you finish.
4. Write notes in `docs/service-notes/` — they're your revision material.
