# Lab 1 — S3 Data Lake Foundation

**Domain focus:** Data Store Management (26%) · Security (18%)
**Time:** 4–6 hours · **Cost:** a few cents (S3 storage + requests from credits)

## Scenario
RetailFlow's data team needs a landing zone for raw data and layers for cleaned and analytics-ready
data. Security wants everything private, encrypted and auditable. Finance wants old raw data to
move to cheaper storage automatically. Downstream pipelines (Phase 7) will start when files
arrive, so bucket events must reach EventBridge.

## Before you start
```powershell
.\.venv\Scripts\python.exe data\generator\generate_data.py
```
This creates ~42 MB of sample data in `data/sample/` (already done once for you; rerun any time,
it's deterministic). Read `data/sample/_manifest.json` to see what's in it.

---

## Task 1 — Data lake buckets as code

Create **`infrastructure/cloudformation/01-data-lake.yaml`** and deploy it as stack
**`retailflow-01-data-lake`** in `ap-southeast-2`.

It must create 5 buckets, named exactly as in `config/project.env`:

| Bucket | Layer tag | Purpose |
|---|---|---|
| `retailflow-<acct>-raw` | `bronze` | As-received data, immutable |
| `retailflow-<acct>-curated` | `silver` | Cleaned Parquet (Phase 3) |
| `retailflow-<acct>-analytics` | `gold` | Aggregates / star schema (Phase 6) |
| `retailflow-<acct>-athena-results` | `ops` | Athena query results (Phase 2) |
| `retailflow-<acct>-scripts` | `ops` | Glue scripts, Lambda code, DQ rules |

**Requirements for every bucket**
- [ ] All four Block Public Access settings on
- [ ] Default encryption SSE-S3 (you switch to SSE-KMS in Phase 8)
- [ ] Bucket policy that **denies** any request not using TLS
- [ ] Object ownership: bucket owner enforced (ACLs disabled)
- [ ] Tags `project=retailflow` and `layer=<bronze|silver|gold|ops>`

**Extra requirements for the raw bucket**
- [ ] Versioning enabled
- [ ] Lifecycle: current versions → `STANDARD_IA` after 30 days → `GLACIER` (Flexible Retrieval) after 90 days
- [ ] Lifecycle: noncurrent versions expire after 30 days
- [ ] Lifecycle: abort incomplete multipart uploads after 7 days
- [ ] Server access logging → the existing logs bucket `retailflow-<acct>-logs`, prefix `s3-access/raw/`
  *(hint: the logs bucket's policy, in `00-audit-trail.yaml`, must allow the S3 logging service principal — you'll need to update it)*
- [ ] Event notifications sent to **Amazon EventBridge**

**Extra for athena-results:** lifecycle expiring objects after 7 days.

**Also**
- [ ] Template parameters/outputs: export each bucket name as an output
- [ ] A deploy script `scripts/setup/deploy-phase01.ps1` (look at `deploy-phase00.ps1` for the pattern)

## Task 2 — Partitioned batch upload

Write **`src/ingestion/batch_upload/upload.py`** that uploads **every data file** in `data/sample/`
into the raw bucket: 92 files in total (1 customers, 1 products, 30 orders, 30 order_items,
30 clickstream). Don't upload `_manifest.json`. The table shows **one example per dataset**, and
every other date follows the same pattern:

| Local file | S3 key |
|---|---|
| `customers/customers.csv` | `customers/ingest_date=<today>/customers.csv` |
| `products/products.csv` | `products/ingest_date=<today>/products.csv` |
| `orders/orders_2026-11-20.csv` | `orders/order_date=2026-11-20/orders_2026-11-20.csv` |
| `order_items/order_items_2026-11-20.csv` | `order_items/order_date=2026-11-20/order_items_2026-11-20.csv` |
| `clickstream/clickstream_2026-11-20.jsonl` | `clickstream/year=2026/month=11/day=20/clickstream_2026-11-20.jsonl` |

Requirements:
- [ ] Bucket name and region come from `config/project.env` (no hard-coded account ID / bucket)
- [ ] Uses `boto3` with a `TransferConfig` (multipart threshold + concurrency set explicitly)
- [ ] Sets a sensible `ContentType` (`text/csv`, `application/x-ndjson` or `application/json`)
- [ ] **Idempotent:** running it twice does not re-upload unchanged files (hint: compare size and/or MD5/ETag, or a checksum you store as object metadata)
- [ ] `--dry-run` flag that prints what would be uploaded
- [ ] Prints a summary: files uploaded / skipped / bytes
- [ ] Handles errors per file (one failure doesn't stop the rest) and exits non-zero if any failed
- [ ] At least 2 pytest tests in `tests/unit/test_upload.py` for your key-mapping logic (no AWS calls needed)

## Task 3 — Versioning experiment

Using the CLI or a script, on the raw bucket:
1. Upload `products.csv` to `experiments/products.csv`, change one line locally, upload again.
2. Delete `experiments/products.csv`.
3. Restore it (the version before the change) without re-uploading from disk.

Record the exact commands and what you observed (version IDs, the delete marker) in
**`docs/service-notes/s3-versioning-lab.md`**. Leave the restored object in place.

## Task 4 — Exam notes

Create **`docs/service-notes/s3.md`** answering in your own words (short answers + tables are fine):

1. Compare S3 Standard, Intelligent-Tiering, Standard-IA, One Zone-IA, Glacier Instant Retrieval, Glacier Flexible Retrieval, Glacier Deep Archive: retrieval time, minimum storage duration, minimum object size charge, best use.
2. What is S3's consistency model today?
3. Request rate limits per prefix, and how partitioning your keys affects throughput.
4. Why Hive-style `key=value` partitions? What breaks if you use `2026/11/20/` instead?
5. Compare CSV, JSON, Avro, Parquet, ORC (row vs columnar, schema, splittable, compression, best use).
6. The "small files problem": what is it, why does it hurt Athena/Spark, and how do you fix it?
7. SSE-S3 vs SSE-KMS vs SSE-C vs client-side encryption. What extra does SSE-KMS give you? What is an S3 Bucket Key?
8. When would you use S3 Object Lock, Cross-Region Replication and S3 Event Notifications vs EventBridge?
9. What does your lifecycle rule cost-save, and what's the catch with moving small objects to IA/Glacier?

---

## Self-check
Check every task's result yourself (console, AWS CLI or Athena), then run:
```powershell
.\scripts\utils\check-costs.ps1
```

## Useful references
- CloudFormation `AWS::S3::Bucket` and `AWS::S3::BucketPolicy` resource reference
- boto3 `S3.Client.upload_file`, `boto3.s3.transfer.TransferConfig`
- S3 User Guide: storage classes, lifecycle, server access logging, EventBridge integration
