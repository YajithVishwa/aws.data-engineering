# Lab 7 — Orchestration: Step Functions, EventBridge, Glue Workflows, Airflow

**Domain focus:** Data Ingestion & Transformation (34%) · Data Operations & Support (22%)
**Time:** 8–10 hours · **Cost:** about $0.50–1 of credits per full pipeline run (Glue DPU minutes); the orchestration itself is almost free
**Prerequisites:** Lab 3 done (crawler, both Glue jobs, the DQ ruleset), alert topic from Lab 0

## Scenario
Today someone starts the crawler and the two Glue jobs by hand, in the right order, and checks the data quality score by eye.
RetailFlow wants that to happen automatically:
- **when new orders land** in the raw bucket, and as a **nightly safety net** at 02:00 Sydney time;
- with a **quality gate**: gold is only rebuilt if silver passes the data quality ruleset;
- with **retries** for transient failures and an **SNS alert** for real ones.

The same pipeline is built three ways, so you can compare them: Step Functions (the main one), a Glue Workflow
(Glue-only) and an Airflow DAG (the MWAA substitute, run locally).

## Architecture

```
S3 Object Created (raw/orders/) ──EventBridge rule──┐
EventBridge Scheduler cron(0 2 * * ? *) Sydney ─────┼──► Step Functions retailflow-pipeline
                                                     │      StartCrawler → wait/poll → BronzeToSilver (.sync, retries)
                                                     │      → StartDataQuality → poll → GetResult → score ≥ 0.8 ?
                                                     │           yes → SilverToGold (.sync) → SNS success
                                                     │           no / any error → SNS failure → Fail
Glue Workflow retailflow-glue-pipeline: wf-start (crawler) → wf-silver (on crawl success) → wf-gold (on job success)
Airflow DAG retailflow_pipeline: crawl_raw >> bronze_to_silver >> silver_quality_gate >> silver_to_gold >> notify_success
```

## Cost rules
| Resource | Cost | Rule |
|---|---|---|
| Step Functions standard | 4,000 free state transitions/month | One run uses about 30. |
| EventBridge rule + Scheduler | free at this volume | Deployed **DISABLED** by default, so nothing starts on its own. |
| Glue jobs started by the pipeline | DPU minutes | Every trigger costs real money: enable triggers only while testing. |
| Airflow in Docker | free | Stop the container when finished. |

---

## Task 1 — Step Functions pipeline
**`infrastructure/cloudformation/07-orchestration.yaml`** → stack **`retailflow-07-orchestration`**.
- [x] State machine `retailflow-pipeline` written in YAML with `DefinitionSubstitutions`, so the ASL holds no account values.
- [x] The crawler is started with the AWS SDK integration and **polled** (`GetCrawler` + `Wait`), because crawlers have no `.sync`.
- [x] Both Glue jobs use **`glue:startJobRun.sync`** (the state waits for the job), with `Retry` on transient errors and
      backoff.
- [x] The DQ ruleset is evaluated, polled, its result read, and a **Choice** state passes only if the score is at least 0.8.
- [x] Every task has a `Catch` that publishes to the alerts topic and ends in a `Fail` state.
- [x] Least-privilege role: only these jobs, this crawler, the DQ APIs, `iam:PassRole` on the ETL role, and the topic.

## Task 2 — Event-driven and scheduled starts
- [x] Rule `retailflow-raw-orders-arrived`: S3 `Object Created` events for the raw bucket, `orders/` prefix, target the state
      machine with a retry policy.
- [x] Schedule `retailflow-nightly-pipeline`: `cron(0 2 * * ? *)` in `Australia/Sydney` with a 15-minute flexible window.
- [x] Both use the `TriggersState` parameter (default `DISABLED`). Deploy with `-EnableTriggers` to switch them on.

## Task 3 — Glue Workflow
- [x] Workflow `retailflow-glue-pipeline` with an on-demand start trigger and two **conditional** triggers (crawler succeeded →
      silver job; silver job succeeded → gold job). Note what it can't do that Step Functions can (the quality gate, alerts).

## Task 4 — Airflow DAG (MWAA substitute)
- [x] `src/orchestration/airflow/dags/retailflow_pipeline.py`: Amazon provider operators for the crawler, both Glue jobs,
      `GlueDataQualityRuleSetEvaluationRunOperator` with `verify_result_status=True`, and SNS notifications.
- [x] `notify_failure` uses `TriggerRule.ONE_FAILED`, the Airflow equivalent of a `Catch`.
- [x] `schedule='0 2 * * *'`, `catchup=False`, `max_active_runs=1`.
- [x] `scripts/setup/run-airflow-local.ps1` starts Airflow in Docker with your current `aws login` session passed in as
      environment variables (never written to a file).

## How to run
```powershell
.\scripts\setup\deploy-phase07.ps1
.\scripts\setup\start-pipeline.ps1 -Wait
.\scripts\setup\start-pipeline.ps1 -Engine GlueWorkflow -Wait
.\scripts\setup\run-airflow-local.ps1
```

## Exam notes
1. Step Functions standard vs express; `.sync` vs `.waitForTaskToken` vs request-response; Map and Parallel states.
2. Retry vs Catch, error names (`States.ALL`, `States.TaskFailed`, service errors), backoff and jitter.
3. EventBridge rules vs EventBridge Scheduler; S3 → EventBridge notifications vs S3 event notifications to SQS/Lambda.
4. Glue Workflows and triggers (on-demand, scheduled, conditional, event-based with batching).
5. MWAA: environments, DAGs in S3, `requirements.txt`, workers and schedulers, when to choose it over Step Functions.
6. Idempotency: why every task in a pipeline must be safe to re-run.

## Cleanup
```powershell
.\scripts\teardown\teardown-phase07.ps1
```
