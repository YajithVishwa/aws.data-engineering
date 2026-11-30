# Lab 8 — Security & Governance: KMS, Lake Formation, PII detection, network controls

**Domain focus:** Data Security & Governance (18%)
**Time:** 8–10 hours · **Cost:** about $1/month for the KMS key (prorated) plus one short Glue run
**Prerequisites:** Labs 2–4 done (catalog, silver customers, the S3 gateway endpoint)

## Scenario
An audit finds three problems: customer PII is readable by anyone with S3 access to the curated bucket, analysts use broad
IAM policies, and nothing records who can reach the data from outside the account. RetailFlow wants:
- PII **encrypted with a key it controls**, in a bucket that refuses anything else;
- analysts who can query customers **without seeing names, emails or phone numbers**;
- PII **found and masked automatically**, not by someone reading column names;
- the VPC's path to S3 limited to RetailFlow's own buckets, and a report of anything shared externally.

Macie is blocked on the Free plan; Glue's sensitive data detection does the PII discovery instead.

## Architecture

```
KMS key alias/retailflow-data (rotation on) ──► s3://retailflow-<acct>-secure  (SSE-KMS + Bucket Key, TLS-only,
                                                                               deny non-KMS uploads, versioned)
Glue job retailflow-pii-detect: curated/customers ──EntityDetector──► sha2 masking ──► secure/masked/customers/
                                                                                 └──► secure/reports/pii_columns/
Lake Formation: curated bucket registered · LF-Tag sensitivity = public | internal | pii
   products → sensitivity=public          customers.{first_name,last_name,email,phone} → sensitivity=pii
   data cells filter customers_no_pii (all rows, PII columns excluded)
   retailflow-analyst-role: DESCRIBE curated · SELECT via the filter · SELECT where sensitivity=public · SELECT gold
IAM Access Analyzer (ACCOUNT) · S3 gateway endpoint policy: own-account buckets + AWS Glue assets only
```

## Cost rules
| Resource | Cost | Rule |
|---|---|---|
| KMS customer managed key | $1/month, prorated; requests cents | Deleting the stack **schedules** deletion (7 days); cancel if needed. |
| Lake Formation, Access Analyzer (account) | free | — |
| Glue PII job | DPU minutes | Run it once or twice. |

---

## Task 1 — KMS and the secure bucket
**`infrastructure/cloudformation/08-security.yaml`** → stack **`retailflow-08-security`**.
- [x] Customer managed key with rotation and a key policy: the account administers it; the analyst and PII roles can use it
      **only through S3** (`kms:ViaService`).
- [x] Bucket `retailflow-<acct>-secure`: SSE-KMS with **Bucket Key** (fewer KMS calls), public access blocked, owner enforced,
      versioned, noncurrent versions expire after 7 days.
- [x] Bucket policy: deny non-TLS requests, deny uploads that ask for a different encryption type or a different KMS key.

## Task 2 — Lake Formation fine-grained access
- [x] `scripts/setup/deploy-phase08.ps1` adds you as a **data lake admin** without removing existing admins
      (`put-data-lake-settings` replaces the whole list).
- [x] The curated bucket is **registered** so Lake Formation can vend credentials for it.
- [x] LF-Tag `sensitivity` with tag associations on `products` (public) and on four customer **columns** (pii).
- [x] Data cells filter `customers_no_pii`: every row, PII columns excluded. The analyst gets SELECT **through the filter**.
- [x] A **tag-based** grant: the analyst can read any table tagged `sensitivity=public`, including tables tagged later.
- [x] `scripts/setup/lf-lockdown-customers.ps1` grants the ETL role first, then revokes `IAM_ALLOWED_PRINCIPALS` on
      `customers`, so the table is governed by Lake Formation only. `-Undo` restores IAM-only access.

## Task 3 — PII detection and masking
- [x] `src/governance/pii_detection/pii_detect.py`: `EntityDetector.classify_columns` over silver customers (email, phone,
      person name, SSN, credit card), then **sha2-256** on every detected column, so masked values stay joinable.
- [x] Masked data and a report of detected columns are written to the secure bucket. The job reads S3 directly, so the Lake
      Formation lockdown doesn't block it.

## Task 4 — Network and external-access controls
- [x] `scripts/setup/apply-s3-endpoint-policy.ps1`: the S3 gateway endpoint only reaches buckets owned by this account
      (`aws:ResourceAccount`) plus the AWS buckets Glue needs. `-Reset` restores full access.
- [x] IAM Access Analyzer of type ACCOUNT reports any resource shared outside the account.

## How to run
```powershell
.\scripts\setup\deploy-phase08.ps1
.\scripts\setup\lf-lockdown-customers.ps1
aws glue start-job-run --job-name retailflow-pii-detect
.\scripts\setup\apply-s3-endpoint-policy.ps1
```

## Exam notes
1. SSE-S3 vs SSE-KMS vs DSSE-KMS vs client-side; S3 Bucket Keys; key policies vs grants; cross-account KMS.
2. Lake Formation: registered locations, `IAMAllowedPrincipals`, named-resource vs LF-Tag grants, data cells filters
   (row and column), cross-account sharing.
3. Macie vs Glue sensitive data detection; masking vs hashing vs tokenisation.
4. VPC gateway vs interface endpoints, endpoint policies, `aws:SourceVpce` conditions in bucket policies.
5. IAM Access Analyzer: external access, unused access, policy validation and generation.
6. Secrets Manager rotation, CloudTrail data events for S3, and audit evidence.

## Cleanup
```powershell
.\scripts\teardown\teardown-phase08.ps1
```
