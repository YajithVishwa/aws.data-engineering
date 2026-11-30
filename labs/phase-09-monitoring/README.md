# Lab 9 — Monitoring & Troubleshooting: CloudWatch, EventBridge, Logs Insights, CloudTrail

**Domain focus:** Data Operations & Support (22%) · Data Security & Governance (18%)
**Time:** 6–8 hours · **Cost:** free tier (10 alarms, 3 dashboards); Athena scans of CloudTrail cost cents
**Prerequisites:** Labs 3, 5 and 7 deployed (the jobs, queues, Lambda and pipeline being monitored)

## Scenario
The platform now runs on its own, which means nobody is watching it. RetailFlow wants to hear about problems **before**
analysts do, and to answer "what changed?" in minutes:
- a Glue job fails, the quality score drops or the pipeline stops → an **alert** within minutes;
- the order queue backs up or messages reach the DLQ → an **alarm**;
- one **dashboard** shows the health of the whole flow;
- saved **log queries** and **CloudTrail in Athena** for the investigation.

You then practise the on-call loop with four **break-and-fix drills**.

## Architecture

```
aws.glue            Glue Job State Change FAILED|TIMEOUT|ERROR ─┐
aws.glue-dataquality  score < 0.8 ──────────────────────────────┼─ EventBridge rules ─► SNS retailflow-alerts ─► email
aws.states          retailflow-pipeline FAILED|TIMED_OUT|ABORTED ┘
CloudWatch alarms: batcher Errors ≥ 1 · order queue age > 600 s · DLQ depth > 0 · silver numFailedTasks ≥ 1 ─► SNS
Dashboard retailflow-operations: alarms · queue · Lambda · Glue · pipeline · recent Lambda errors (Logs Insights widget)
Logs Insights queries (queries.yaml) · CloudTrail ─► Athena retailflow_audit.cloudtrail_logs (partition projection)
```

## Cost rules
| Resource | Cost | Rule |
|---|---|---|
| Alarms, dashboard | free tier covers 10 alarms and 3 dashboards | This lab creates 4 alarms and 1 dashboard. |
| Log groups | storage per GB | `set-log-retention.ps1` sets 7 days; the default is **never expire**. |
| Logs Insights, Athena | per GB scanned | Always filter by time (and by `region`/`dt` partitions in Athena). |

---

## Task 1 — Failure routing with EventBridge
**`infrastructure/cloudformation/09-monitoring.yaml`** → stack **`retailflow-09-monitoring`**.
- [x] Rule for Glue job state changes (`FAILED`, `TIMEOUT`, `ERROR`) on any `retailflow-` job, with an **input transformer**
      that turns the event into a readable message.
- [x] Rule for Data Quality results using **numeric matching** (`score < 0.8`).
- [x] Rule for failed, timed-out or aborted executions of the pipeline state machine.

## Task 2 — Alarms and dashboard
- [x] Lambda `Errors` (sum ≥ 1 in 5 min), SQS `ApproximateAgeOfOldestMessage` (> 600 s for 2 periods), DLQ
      `ApproximateNumberOfMessagesVisible` (> 0, with an OK action), Glue `glue.driver.aggregate.numFailedTasks`.
- [x] `TreatMissingData: notBreaching` so quiet periods don't page anyone.
- [x] Dashboard with an alarm widget, metric widgets and a Logs Insights widget.

## Task 3 — Logs and audit
- [x] `scripts/setup/set-log-retention.ps1` sets retention on every RetailFlow log group.
- [x] `src/monitoring/logs_insights/queries.yaml` + `run_query.py`: batcher errors, cold starts and p95 duration, partial
      failures, grouped Glue exceptions, pipeline failures and per-state durations.
- [x] `src/monitoring/cloudtrail/01_cloudtrail_table.sql`: CloudTrail table with **partition projection** on region and date.
- [x] `02_incident_queries.sql`: access denied, bucket policy and encryption changes, KMS key changes, Glue changes, Lake
      Formation grants, busiest callers.

## Task 4 — Break-and-fix drills
`scripts/drills/break-and-fix.ps1 -Drill N` breaks something on purpose; `-Restore` fixes it. For each drill, write down
the alert you got, how long it took, and the query that found the cause.

| Drill | Break | Expected alert | Investigate with |
|---|---|---|---|
| 1 | poison messages | DLQ alarm | `aws sqs receive-message` on the DLQ |
| 2 | Glue job reads a missing bucket | Glue job failed rule | `run_query glue_job_errors` |
| 3 | DQ evaluation on silver orders | DQ low-score rule | DQ results in the Glue console |
| 4 | Lambda writes to a missing bucket | Lambda errors, then queue backlog | `run_query batcher_errors` |

## How to run
```powershell
.\scripts\setup\deploy-phase09.ps1
.\.venv\Scripts\python.exe -m src.monitoring.logs_insights.run_query --hours 24
.\.venv\Scripts\python.exe -m src.analytics.athena.run_sql src\monitoring\cloudtrail\02_incident_queries.sql
.\scripts\drills\break-and-fix.ps1 -Drill 4
.\scripts\drills\break-and-fix.ps1 -Drill 4 -Restore
```

## Exam notes
1. CloudWatch metrics vs logs vs events; metric math; anomaly detection alarms; composite alarms.
2. Glue observability: job metrics, continuous logging, Spark UI, job run insights.
3. Logs Insights syntax (`fields`, `filter`, `stats … by bin()`, `parse`) and subscription filters to Kinesis or Lambda.
4. CloudTrail management vs data events, CloudTrail Lake vs Athena over S3, partition projection.
5. Troubleshooting patterns: throttling, skew, small files, out-of-memory executors, permissions, VPC endpoint gaps.

## Cleanup
```powershell
.\scripts\teardown\teardown-phase09.ps1
```
