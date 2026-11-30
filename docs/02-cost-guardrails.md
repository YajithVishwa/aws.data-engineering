# Cost Guardrails

Many DEA-C01 services are **not** in the Free Tier. This project keeps cost low by using tiny
data, short-lived resources, and teardown scripts. Expect **≈ $5–20 total** if you follow the
rules below. (Accounts created after July 2025 get Free Tier *credits* instead of / in addition
to the classic 12-month offers — check **Billing → Free Tier** in your console to see which you have.)

## Free vs Paid plan (this account)

This account is on the **AWS Free plan**: $190.24 credits, expires 2027-04-13. The Free plan
**blocks** these exam services via an organization SCP: Redshift, Kinesis Data Streams, Firehose,
Managed Flink, MSK, DMS, EMR / EMR Serverless, MWAA, QuickSight, Macie, Transfer Family, Data Exchange.

**Decision (2026-11-21): stay on the Free plan.** No card charges are possible; blocked services
are practiced locally in Docker (`local/`) or as theory drills. Credits pay for Glue, Athena, RDS,
S3 etc. — expect well under $30 of credits for the whole project.

| Option | What happens | Phases affected |
|---|---|---|
| **Upgrade to Paid plan** (Billing → Upgrade, add a card) | All services unlocked; remaining credits still apply until they expire; usage beyond credits billed to card. Budgets in Phase 0 warn before that happens. | None — plan runs as written |
| **Stay on Free plan** | Zero risk of card charges, but blocked services become local substitutes or theory | 3 (EMR → local Spark), 4 (DMS → theory / Glue JDBC), 5 (Kinesis/Firehose → SQS + Lambda + EventBridge Pipes, theory), 6 (Redshift → theory + local Postgres star schema), 7 (MWAA → local Airflow, already planned), 8 (Macie → Glue sensitive data detection), 10 (QuickSight → theory) |

## Rules

1. **Budgets first:** ✅ deployed — $10/month and $1.50/day usage budgets (credits excluded) + Cost Anomaly Detection.
2. **One region only:** `ap-southeast-2` (Sydney).
3. **Never create a NAT Gateway** (~$32/month idle). Use public subnets / VPC gateway endpoints.
4. **Tear down the same day:** Redshift, DMS, Kinesis streams, Flink, EMR apps, Secrets, extra KMS keys.
5. **Athena workgroup scan limit** (e.g. 1 GB per query).
6. **Glue jobs:** set `NumberOfWorkers=2`, `Timeout=10` minutes, `MaxRetries=0` during development.
7. Check **Billing → Bills** at the end of every week.

## Service cost cheat sheet

| Service | Free? | Watch out for | Plan |
|---|---|---|---|
| S3 | 5 GB (classic free tier) | Many requests, versioned copies | Hands-on |
| Glue Data Catalog | 1M objects free | — | Hands-on |
| Glue crawlers / ETL | No | $0.44/DPU-hr, 1-min min (Glue 2.0+) | Hands-on, small |
| Glue DataBrew | Limited free sessions for new users | Interactive session cost | 1 short session |
| Athena | No | $5/TB scanned (10 MB min/query) | Hands-on |
| Lambda | 1M requests/mo free | — | Hands-on |
| Step Functions | 4,000 transitions/mo free | — | Hands-on |
| EventBridge / SNS / SQS | Mostly free at this scale | — | Hands-on |
| DynamoDB | 25 GB + capacity free | PITR, exports | Hands-on |
| RDS | 750 hrs db.t4g/t3.micro (classic free tier) | Multi-AZ, storage > 20 GB, snapshots | Hands-on, stop when idle |
| DMS | Limited free hours on micro instance for some accounts | Replication instance hours | ≤ 2 hrs, delete |
| Kinesis Data Streams | No | Shard-hours, on-demand has a per-stream hourly fee | ≤ 2 hrs, delete |
| Firehose | No | Per GB ingested + format conversion | Hands-on, tiny |
| Managed Flink | No | ~$0.11/KPU-hr, min 1–2 KPU | Optional ≤ 1 hr |
| MSK | No | Brokers by the hour | Theory |
| EMR Serverless | No | vCPU/GB-hr while running | One run |
| Redshift Serverless | Trial credit for new users (if offered) | RPU-hours; set usage limit | Hands-on, delete after |
| MWAA | No | ~$0.49/hr smallest env | Theory + local Airflow |
| Lake Formation | Free | (underlying services) | Hands-on |
| KMS | 20k requests free | $1/month per CMK | 1 key, schedule deletion |
| Secrets Manager | 30-day trial | $0.40/secret/mo | Hands-on, delete |
| Macie | 30-day trial | Bytes inspected after trial | Hands-on, disable |
| QuickSight | 30-day trial | Author subscription after trial | Hands-on, unsubscribe |
| CloudWatch | 10 alarms, 3 dashboards, 5 GB logs | Log retention → set 7 days | Hands-on |
| CloudTrail | 1 management trail free | Data events cost | Hands-on, short |

## Teardown checklist (end of every session)

- [ ] Redshift Serverless workgroup + namespace deleted
- [ ] DMS tasks + replication instance + endpoints deleted
- [ ] Kinesis streams / Firehose streams deleted
- [ ] Flink apps / EMR Serverless apps stopped/deleted
- [ ] RDS instance stopped (auto-restarts after 7 days!) or deleted
- [ ] No NAT gateways, no Elastic IPs unattached
- [ ] Secrets Manager secrets deleted (force, no recovery window, when done)
- [ ] CloudWatch log groups retention = 7 days
