# Lab 11 — Capstone: rebuild, verify, tear down

**Domain focus:** all four domains
**Time:** 4–6 hours plus exam revision · **Cost:** one full rebuild costs a few dollars of credits; tear down the same day
**Prerequisites:** Labs 0–10

## Scenario
The final test of an infrastructure-as-code platform is whether it can be **rebuilt from nothing** and **removed
completely**, with a machine-checked answer to "is everything healthy?". RetailFlow wants:
- one command that deploys every phase **in order**, with timings, and stops on the first failure;
- a **health check** that reports what is deployed, what is healthy and what is quietly costing money;
- a **teardown** that runs in reverse order, keeps the data unless told otherwise, and can't be run by accident.

## Architecture

```
rebuild-all.ps1 [-From N] [-To M] [-IncludeRds] [-EnableTriggers]
   0 guardrails → 1 data lake → 2 catalog → 3 ETL → 4 DynamoDB (+RDS) → 5 streaming → 6 star schema
   → 7 orchestration → 8 security → 9 monitoring → 10 CI/CD → verify_platform.py

verify_platform.py: stacks · buckets (encryption, public access) · catalog tables · last Glue runs · gold query
                    · alerts subscription · cost risks (RDS running, interface endpoints, schedule enabled)

teardown-all.ps1 [-IncludeData] [-IncludeGuardrails] [-Force]
   10 → 9 → 8 (undo LF lockdown, reset endpoint policy) → 7 → 6 → 5 → 4 → 3 → 2 → (1 with data) → (0)
```

## Cost rules
| Action | Rule |
|---|---|
| Rebuild | RDS is skipped unless `-IncludeRds`; orchestration triggers stay disabled unless `-EnableTriggers`. |
| Health check | Reads only; one small Athena query (skip with `-SkipAthena`). |
| Teardown | Data buckets and the Phase 0 guardrails are kept by default. Confirmation needs the account ID typed in. |

---

## Task 1 — Rebuild
- [x] `scripts/setup/rebuild-all.ps1` checks you are in the expected account, then runs each phase's deploy script in order,
      printing how long each phase took. `-From`/`-To` rebuild a slice.

## Task 2 — Verify
- [x] `scripts/utils/verify_platform.py` (wrapped by `verify-platform.ps1`) prints PASS, WARN or FAIL per check. Core stacks
      are required; lab stacks you may have torn down only warn. It exits non-zero on any failure, so it can gate CI.

## Task 3 — Tear down
- [x] `scripts/teardown/teardown-all.ps1` deletes stacks in reverse dependency order, reusing the per-phase teardown scripts.
- [x] `-IncludeData` empties every bucket (all object versions and delete markers, via `scripts/utils/empty_bucket.py`)
      before deleting the data lake stack. `-IncludeGuardrails` also removes Phase 0.
- [x] Run `scripts/utils/check-costs.ps1` afterwards.

## Task 4 — Exam review
- [x] Re-read the service notes from every lab and the exam coverage map (`docs/03-exam-coverage.md`).
- [x] For each blocked service, explain the AWS-native answer the exam expects and how the local substitute differs.
- [x] Practise scenario questions: pick the cheapest, the most operationally simple and the most secure option for each.

## How to run
```powershell
.\scripts\setup\rebuild-all.ps1 -From 0 -To 4
.\scripts\utils\verify-platform.ps1
.\scripts\teardown\teardown-all.ps1
```

## Exam notes
1. Choosing between services for the same job: Glue vs EMR vs Lambda; Kinesis vs MSK vs SQS; Athena vs Redshift.
2. Cost levers: storage classes and lifecycle, partitioning and columnar formats, right-sized workers, auto-stop.
3. Reliability: idempotent loads, retries with backoff, DLQs, reconciliation counts, data quality gates.
4. Security by default: encryption everywhere, least privilege, Lake Formation for fine-grained access, audit trails.
