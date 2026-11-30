# Lab 10 — IaC, CI/CD & BI: CodeBuild, buildspec, Streamlit

**Domain focus:** Data Operations & Support (22%)
**Time:** 6–8 hours · **Cost:** CodeBuild free tier (100 build minutes/month on small instances); Athena cents
**Prerequisites:** all templates from Labs 0–9 in git, gold tables from Lab 3

## Scenario
Changes to Glue scripts are copied to S3 by hand, sometimes without running the tests. RetailFlow wants:
- **continuous integration**: every change is linted and tested, and Glue artifacts are published **only** when everything
  passes;
- a CI role that can publish scripts but **cannot change infrastructure**;
- a simple **dashboard** for the business over the gold tables.

QuickSight is blocked on the Free plan; a Streamlit app queries the same gold tables through Athena instead.

## Architecture

```
run-ci.ps1 ── git archive HEAD ──► s3://<scripts>/ci/source.zip ──► CodeBuild retailflow-ci
     install:    Python 3.12 + Java 17, requirements, pyspark, cfn-lint
     pre_build:  cfn-lint every template · py_compile every .py
     build:      pytest tests/unit (JUnit report → CodeBuild report group)
     post_build: only if the build succeeded → publish glue/libs/*.zip and glue/jobs/*.py to the scripts bucket

Streamlit app ──boto3 Athena (retailflow-wg)──► retailflow_gold.daily_sales · customer_ltv · product_funnel
```

## Cost rules
| Resource | Cost | Rule |
|---|---|---|
| CodeBuild small instance | 100 free minutes/month | One build takes a few minutes. `ConcurrentBuildLimit: 1`. |
| Build logs | storage | 7-day retention on the log group. |
| Streamlit | free (runs locally) | Query results are cached for 10 minutes to limit Athena scans. |

---

## Task 1 — The build specification
- [x] `buildspec.yml` at the repo root, with four phases (install, pre_build, build, post_build).
- [x] Lint and compile run **before** the slower Spark tests, so bad templates fail fast.
- [x] `post_build` checks `CODEBUILD_BUILD_SUCCEEDING`, because post_build runs even after a failed build. Untested code is
      never published.
- [x] Unit test results are uploaded as a **JUnit report**.

## Task 2 — The CodeBuild project
**`infrastructure/cloudformation/10-cicd.yaml`** → stack **`retailflow-10-cicd`**.
- [x] Project `retailflow-ci` with an **S3 source** (`ci/source.zip`), small Amazon Linux image, 20-minute timeout,
      local cache and one concurrent build.
- [x] Least-privilege role: write its own logs, read `ci/*`, put objects under `glue/*` and `ci/artifacts/*`, manage its
      report groups. No CloudFormation or IAM permissions.

## Task 3 — Running CI
- [x] `scripts/setup/run-ci.ps1` packs the **committed** HEAD with `git archive` (so ignored files such as `project.env` never
      leave the laptop), uploads it, starts the build and follows it to the end.
- [x] `-Local` runs the same checks on the laptop: cfn-lint, a parse of every PowerShell script and the unit tests.

## Task 4 — BI dashboard
- [x] `src/analytics/dashboard_streamlit/app.py`: revenue, orders and units for a date range, revenue by category, the top
      customers by lifetime revenue and the product funnel, all from Athena.
- [x] `scripts/setup/run-dashboard.ps1` starts it on http://localhost:8501.

## How to run
```powershell
.\scripts\setup\run-ci.ps1 -Local
.\scripts\setup\deploy-phase10.ps1
.\scripts\setup\run-ci.ps1
.\scripts\setup\run-dashboard.ps1
```

## Exam notes
1. CloudFormation: change sets, drift detection, stack policies, nested stacks vs cross-stack exports, `DeletionPolicy`.
2. AWS CDK and SAM: when each fits; `sam build`/`sam deploy` for Lambda-heavy pipelines.
3. CodePipeline stages (source, build, test, deploy), CodeBuild buildspec phases, artifacts and reports.
4. Git-based workflows for data code: unit tests for transforms, data tests, promotion between environments.
5. QuickSight: SPICE vs direct query, datasets over Athena, row-level security, embedded dashboards.

## Cleanup
```powershell
aws cloudformation delete-stack --stack-name retailflow-10-cicd
```
