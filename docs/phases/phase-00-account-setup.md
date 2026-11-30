# Phase 0 — Account Setup & Cost Guardrails

**Status:** guardrails deployed 2026-11-21 · console steps and plan decision pending
**Region:** `ap-southeast-2` (Sydney) · **Account:** 325054522164

## What was found in the account

| Item | Finding |
|---|---|
| Account plan | **AWS Free plan** — $190.24 credits left, plan expires **2027-04-13** |
| Organization | Account is a member of an AWS-managed organization; its SCP enforces Free-plan service restrictions |
| CLI access | `aws login` session → role `AccountFullAccessRole` (default profile, ap-southeast-2) |
| IAM | 2 IAM users (`spark`, `yajith`); IAM role create/delete **works** (needed for Glue, Lambda, etc.) |
| Existing spend (Nov, before credits) | Glue $0.42, S3 $0.09 — from earlier Glue Studio sessions (all now stopped/timed out) |
| Existing budget | "My Monthly Cost Budget" $1 — already at $0.50; will alert often. Keep or delete in console |
| Pre-existing resources | 2 DataZone stacks, SageMaker bucket, `raw-…`, `sales-analytics-…`, `spark-city-data` buckets — **not touched** by this project |

### Services blocked on the Free plan (probed 2026-11-21)

| Blocked (SCP deny) | Allowed |
|---|---|
| Redshift (provisioned + Serverless + Data API) | S3, Glue (incl. Data Quality), DataBrew, Athena |
| Kinesis Data Streams, Firehose, Managed Flink | Lambda, Step Functions, EventBridge (+ Scheduler), SNS, SQS |
| MSK | DynamoDB, RDS, Secrets Manager, KMS |
| DMS | Lake Formation, CloudWatch, CloudTrail |
| EMR (EC2) and EMR Serverless | AppFlow, DataSync, OpenSearch, SageMaker |
| MWAA | CodeBuild, CodePipeline, EC2/VPC |
| QuickSight, Macie, Transfer Family, Data Exchange | |

➡️ **Decision needed:** upgrade to the Paid plan (credits carry over, everything unlocks, usage
beyond credits is billed to your card) **or** stay Free and replace blocked services with local
or theory-only alternatives. See "Free vs Paid plan" in [02-cost-guardrails.md](../02-cost-guardrails.md).

## What was deployed (CloudFormation)

| Stack | Template | Resources |
|---|---|---|
| `retailflow-00-guardrails` | [00-guardrails.yaml](../../infrastructure/cloudformation/00-guardrails.yaml) | Budget `retailflow-monthly-usage` $10 (alerts at 50/80/100% actual + 100% forecast), Budget `retailflow-daily-usage` $1.50, Cost Anomaly monitor (per service) + daily email ≥ $1, SNS topic `retailflow-alerts` |
| `retailflow-00-audit-trail` | [00-audit-trail.yaml](../../infrastructure/cloudformation/00-audit-trail.yaml) | Bucket `retailflow-325054522164-logs` (private, encrypted, TLS-only, 90-day expiry), multi-region trail `retailflow-trail` with log file validation |

Both budgets **exclude credits** — on the Free plan, net cost stays $0 until credits run out,
so a normal budget would never warn you. These track the credits you are actually burning.

Scripts:
- Deploy / update: `.\scripts\setup\deploy-phase00.ps1`
- Session cost check: `.\scripts\utils\check-costs.ps1` (2 Cost Explorer calls = $0.02)
- Remove (end of project only): `.\scripts\teardown\teardown-phase00.ps1`

## Your manual steps (console)

1. **Confirm the SNS email** — open the "AWS Notification - Subscription Confirmation" email and click *Confirm subscription* (until then, pipeline alerts can't reach you).
2. **Root MFA** — `AccountMFAEnabled = 0`. Sign in as root → top-right account menu → *Security credentials* → *Assign MFA device* (authenticator app or passkey).
3. **Daily identity** — you already sign in without root via `aws login`. If you use the IAM users `spark`/`yajith`, make sure each has MFA and no long-lived access keys you don't need (IAM → Users → Security credentials).
4. **Old $1 budget** — optional: delete "My Monthly Cost Budget" in Billing → Budgets to avoid duplicate alerts.
5. **Free-plan decision** — see above.

## Exam notes from this phase

- **Root user**: lock it away with MFA; use it only for the few root-only tasks (close account, change support plan, some billing settings).
- **IAM users vs roles vs Identity Center**: prefer temporary credentials (roles, Identity Center, `aws login`) over long-lived access keys.
- **SCPs** (AWS Organizations) set the *maximum* permissions in member accounts — an explicit deny in an SCP beats any IAM allow, even for admins. You saw this live: `AccountFullAccessRole` could not call `kinesis:ListStreams`.
- **CloudTrail**: event history = 90 days of management events for free; a *trail* delivers events to S3 for long-term retention/Athena querying. Management events in the first trail are free; **data events** (S3 object-level, Lambda invoke) cost extra. Log file validation detects tampering (SHA-256 digest files).
- **Budgets** alert; they do not stop resources (Budget *actions* can apply IAM/SCP policies or stop EC2/RDS). **Cost Anomaly Detection** uses ML on spend patterns.
- **Bucket policy for CloudTrail** uses `aws:SourceArn` — the confused-deputy protection pattern.
