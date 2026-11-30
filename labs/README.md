# Labs

Each phase has a lab brief. You build the solution, lab by lab, on the same platform.

| Phase | Lab | Status |
|---|---|---|
| 0 | Guardrails (built for you) | ✅ deployed — finish root MFA + SNS confirm |
| 1 | [S3 data lake](phase-01-s3-data-lake/README.md) | ✅ done |
| 2 | [Glue Data Catalog + Athena](phase-02-catalog-athena/README.md) | ✅ done |
| 3 | [Batch ETL (Glue, DQ, DataBrew, local Spark)](phase-03-batch-etl/README.md) | ✅ done |
| 4 | [Databases & ingestion (RDS, Glue JDBC, DynamoDB)](phase-04-databases-ingestion/README.md) | 🚧 in progress |
| 5 | [Streaming (LocalStack Kinesis/Firehose, Kafka, SQS, Pipes)](phase-05-streaming/README.md) | built |
| 6 | [Warehouse & lakehouse (Iceberg, Postgres, Redshift theory)](phase-06-warehouse-lakehouse/README.md) | built |
| 7 | [Orchestration (Step Functions, EventBridge, Airflow)](phase-07-orchestration/README.md) | built |
| 8 | [Security & governance](phase-08-security-governance/README.md) | built |
| 9 | [Monitoring & troubleshooting](phase-09-monitoring/README.md) | built |
| 10 | [IaC, CI/CD, BI](phase-10-iac-cicd-bi/README.md) | built |
| 11 | [Capstone](phase-11-capstone/README.md) | built |

## Rules of the game
- Write the code yourself. Docs, AWS console exploration and asking Claude *concepts* are fine.
- Ask Claude for a **hint** when stuck — you get a nudge, not the solution.
- Keep everything reproducible: if it isn't in a template or script, it doesn't count.
- Don't hard-code account IDs or bucket names in code — read them from `config/project.env`.
