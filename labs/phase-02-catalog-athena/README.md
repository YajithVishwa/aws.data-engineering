# Lab 2 — Glue Data Catalog + Athena

**Domain focus:** Data Store Management (26%) · Ingestion & Transformation (34%)
**Time:** 5–7 hours · **Cost:** < $1 of credits (crawler runs bill per second with a 10-minute minimum ≈ $0.07/run; Athena $5/TB scanned with a 10 MB minimum per query)
**Prerequisite:** Lab 1 data in the raw bucket

## Scenario
Analysts want SQL over the lake without loading it anywhere. You'll catalog the raw data, give
analysts a cost-capped Athena workgroup, convert the hot datasets to Parquet, avoid partition
maintenance with projection, and try an ACID Iceberg table that can be updated in place.

> Lake Formation in this account is in IAM-only mode (`IAM_ALLOWED_PRINCIPALS`), so plain IAM
> permissions work for Glue and Athena. You'll switch that on properly in Phase 8.

---

## Task 1 — Catalog & workgroup as code

Create **`infrastructure/cloudformation/02-catalog-athena.yaml`**, deployed as stack
**`retailflow-02-catalog-athena`** with a re-runnable **`scripts/setup/deploy-phase02.ps1`**
(use `aws cloudformation deploy`, and `--capabilities CAPABILITY_NAMED_IAM` because you create a role).

It must create:
- [ ] Glue databases **`retailflow_raw`** and **`retailflow_curated`**
- [ ] IAM role **`retailflow-glue-crawler-role`**: trusted by `glue.amazonaws.com`, with the
      `AWSGlueServiceRole` managed policy plus an inline policy that only allows **reading the raw
      bucket** (`s3:GetObject` on objects, `s3:ListBucket` on the bucket). No `s3:*`, no `Resource: "*"` for S3.
- [ ] Glue crawler **`retailflow-raw-crawler`** → database `retailflow_raw`
  - [ ] One S3 target per dataset: `orders/`, `order_items/`, `customers/`, `products/`, `clickstream/`
  - [ ] `experiments/` must **not** become a table
  - [ ] Schema change policy: update the table in the catalog, **log** (not delete) deleted objects
  - [ ] No schedule (run it on demand; scheduling comes in Phase 7)
- [ ] Athena workgroup **`retailflow-wg`**
  - [ ] Results to `s3://<athena-results-bucket>/results/`, encrypted with SSE_S3
  - [ ] **Enforce workgroup configuration** (clients can't override it)
  - [ ] Per-query data scanned limit = **1 GB**
  - [ ] Publish CloudWatch metrics on
- [ ] Import bucket names with `!ImportValue` from your Lab 1 stack exports (fixing the Lab 1 review point), or pass them as parameters. **No hard-coded account IDs.**

## Task 2 — Crawl & explore

1. Run the crawler (CLI or console), then look at what it created.
2. Expect 5 tables in `retailflow_raw`. Check each one's columns, types and partition keys
   (`order_date`, `ingest_date`, `year/month/day`), and the clickstream `struct` columns.
3. Write **`src/analytics/athena/queries/01_explore.sql`** with at least these queries, each with a
   comment saying what it found:
   - [ ] Row counts per table (compare with `data/sample/_manifest.json`)
   - [ ] Orders: number of exact-duplicate rows
   - [ ] Orders: rows whose `order_ts` doesn't parse as a timestamp (`try(...)` / `try_cast`)
   - [ ] Clickstream: events per `device.type`, reading a **nested** field
   - [ ] Clickstream: why does `count(*)` differ from the manifest? (hint: malformed JSON lines)
   - [ ] One query with `WHERE order_date = '2026-11-20'` and the same without it. Record **bytes scanned** for both (query history or `aws athena get-query-execution`)

## Task 3 — Columnar + partitions

Save all DDL/DML in **`src/analytics/athena/ddl/`**.

**3a. CTAS to Parquet**
- [ ] `retailflow_curated.orders_parquet`: CTAS from raw orders, `format='PARQUET'`,
      `write_compression='SNAPPY'`, partitioned by `order_date`, located under
      `s3://<curated-bucket>/ctas/orders_parquet/`
- [ ] `retailflow_curated.clickstream_parquet`: same idea, partitioned by `year`, `month`, `day`,
      and **flatten** `device.type` and `geo.country` into top-level columns
- [ ] In `docs/service-notes/glue-athena.md`, a table comparing **bytes scanned** and runtime for the same
      2 queries (one full aggregate, one filtered on a single day + 2 columns) on CSV vs Parquet

**3b. Partition projection**
- [ ] `retailflow_raw.orders_projected`: an external table over the **same raw orders location**,
      with partition projection on `order_date` (type `date`, a range covering your data,
      `storage.location.template`). Show that it needs **no** `MSCK REPAIR` / crawler to see new days.

**3c. Partition management — "a new day arrives"**

Goal: see which tables notice a new S3 folder by themselves and which need help.

1. Generate **one extra day** into a temp folder. Never use `data/sample` for this, and use new order IDs so they don't clash:
   ```powershell
   .\.venv\Scripts\python.exe data\generator\generate_data.py --end-date 2026-11-21 --days 1 --order-id-start 100000 --out $env:TEMP\retailflow-extra-day
   ```
2. **Baseline:** for both `retailflow_raw.orders` (crawler table) and `retailflow_raw.orders_projected`,
   run `SELECT count(*) ... WHERE order_date = '2026-11-21'` → expect 0. Also run `SHOW PARTITIONS` on each.
3. Upload **only** `orders_2026-11-21.csv` to `orders/order_date=2026-11-21/` in the raw bucket (`aws s3 cp`).
4. Repeat the count on both tables. Which one sees the new rows right away? Why?
5. **`MSCK REPAIR TABLE`** on the crawler table → count again.
6. **`ALTER TABLE ... DROP PARTITION`** for that day (to undo step 5), then **`ALTER TABLE ... ADD PARTITION ... LOCATION`** → count again.
7. *(Optional, ~$0.07)* Drop the partition again and **re-run the crawler** → count again.
8. Save the statements in `src/analytics/athena/ddl/03_partition_management.sql` and keep a copy in S3.
- [ ] In `glue-athena.md`, a table: approach · what you ran · did the new day show up? · speed/cost · when you'd use it in production

## Task 4 — Iceberg

- [ ] `retailflow_curated.customers_iceberg` with `table_type='ICEBERG'`, at
      `s3://<curated-bucket>/iceberg/customers/`, loaded from raw customers **deduplicated** on `customer_id`
- [ ] A `MERGE INTO` that upgrades some customers' `loyalty_tier` and inserts at least one new customer
- [ ] A `DELETE` of one customer (a "right to be forgotten" request)
- [ ] Time travel: query the table **as it was before the MERGE** (`FOR TIMESTAMP AS OF` or `FOR VERSION AS OF`), and query `"customers_iceberg$snapshots"`
- [ ] `OPTIMIZE ... REWRITE DATA USING BIN_PACK` and `VACUUM`
- Save the statements in `src/analytics/athena/ddl/04_iceberg.sql`

## Task 5 — Exam notes

In **`docs/service-notes/glue-athena.md`** (your measurements from Task 3 go here too), answer:
1. What does a crawler do? What are classifiers, and when do you write a custom one?
2. Three ways to add partitions to a Hive table in the Glue Catalog. When is each the right choice?
3. How is Athena priced? List 5 ways to cut cost and speed up queries.
4. What are workgroups for (cost control, isolation, enforcement)? What happens when the scan limit is hit?
5. CTAS limits (e.g. partitions per query), and `INSERT INTO` for more.
6. Hive tables vs Iceberg tables: ACID, schema/partition evolution, time travel, hidden partitioning, compaction.
7. Athena federated query: what is it, and how does it work (connectors = Lambda)?
8. Glue Schema Registry: what problem does it solve, and for which sources?

---

## Self-check
Check every task's result yourself (console, AWS CLI or Athena), then run:
```powershell
.\scripts\utils\check-costs.ps1
```

## References
- CloudFormation: `AWS::Glue::Database`, `AWS::Glue::Crawler`, `AWS::Athena::WorkGroup`, `AWS::IAM::Role`
- Athena docs: CTAS, partition projection, Iceberg tables (`MERGE`, `OPTIMIZE`, `VACUUM`, time travel)
- Glue docs: crawler exclusions, schema change policy, built-in classifiers
