# Lab 3 — Batch ETL: Bronze → Silver → Gold

**Domain focus:** Data Ingestion & Transformation (34%) · Data Operations (22%)
**Time:** 10–14 hours (two weeks) · **Cost:** about $1–2 of credits
(Glue 5 job = 2 × G.1X workers ≈ 2 DPU × $0.44/DPU-hour, billed per second with a 1-minute minimum → ≈ $0.03–0.05 per short run)
**Prerequisites:** Lab 2 crawler tables, Docker Desktop running

## Scenario
The raw layer is messy on purpose (see `data/sample/_manifest.json`: duplicates, bad timestamps,
unknown customers, non-positive quantities and prices, malformed JSON, late events). Build the pipeline that
turns it into **trustworthy silver tables** and **business-ready gold tables**. **No record may
silently disappear**: every raw row ends up in silver *or* in quarantine, with a reason.

Lessons from earlier labs you must apply:
- **Deduplicate first, then validate.** (Lab 2: 243 bad rows, but only 240 distinct orders)
- Glue jobs read the **crawler tables** (`retailflow_raw.orders` etc.), **not** `orders_projected`.

### ⚠️ Known trap in your raw catalog: `retailflow_raw.products` (found 2026-11-25)
- 191 of 500 product rows have a `supplier` with a comma inside quotes (`"Smith, Allen and Patel"`).
  The table uses **LazySimpleSerDe**, which ignores quotes, so those rows split at the comma and every column after `supplier` shifts.
- The crawler also typed `is_active` as **bigint**, but the file holds `true/TRUE/false/1`. Result in Athena: **427 of 500 rows have NULL `is_active`**.
  This is silent data loss: nothing errors.
- The crawler won't reclassify the file by itself (you met this with `customers` in Lab 2).
- **You decide how to fix it** and justify it in your notes. Options include: read products in the Glue job straight from S3 with
  Spark's CSV reader (`header`, `quote`, `escape` options) instead of the catalog; change the table to **OpenCSVSerde**; or
  re-trigger classification with your custom CSV classifier. Whatever you choose, silver `products.is_active` must be correct for all 500 rows.

## Architecture you'll build

```
retailflow_raw.*  ──(Glue job: bronze_to_silver, bookmarks)──►  retailflow_curated.<dataset>          (silver, Parquet)
   (crawler tables)                                       └──►  retailflow_curated.quarantine_<dataset> (bad rows + reason)
retailflow_curated.* ──(Glue job: silver_to_gold)──►  retailflow_gold.daily_sales / customer_ltv / product_funnel
                     └──(Glue Data Quality ruleset)──►  DQ results
retailflow_raw.products ──(DataBrew profile job)──►  profile report
```

---

## Task 1 — Transformation logic, developed locally

Put all business logic in a **plain Python package** that has no Glue imports, so it runs anywhere:
**`src/transformation/retailflow_transforms/`** (with `__init__.py`).

1. Check the Glue image works. The first run downloads about 3–5 GB:
   ```powershell
   docker compose -f local/docker-compose.yml --profile spark run --rm glue-spark
   ```
   Expected output: `Glue image OK: pyspark 3.5.x python 3.11.x`.
2. Write at least these functions. Each takes a Spark DataFrame and returns **`(good_df, quarantine_df)`**, and
   `quarantine_df` has an extra **`dq_reason`** column:

   | Function | Must handle |
   |---|---|
   | `clean_orders(orders, customers)` | dedupe → parse `order_ts` (quarantine unparseable) → `status` upper-case → `order_total` as `DECIMAL(12,2)` → quarantine unknown `customer_id` |
   | `clean_order_items(items)` | dedupe → quarantine `quantity <= 0` → `unit_price` as DECIMAL |
   | `clean_customers(customers)` | dedupe on `customer_id` → trim + Title-case `city` → empty email → NULL (keep the row, flag it with a boolean `email_missing`) |
   | `clean_products(products)` | quarantine `price <= 0` → empty category → `'unknown'` → normalise `is_active` (`true/TRUE/1`) to boolean |
   | `clean_clickstream(events)` | quarantine malformed rows (all-NULL, see Lab 2) → dedupe on `event_id` → parse `event_ts` → flatten `device.type`, `geo.country` → add **`event_date`** from `event_ts` (**event time, not file date**, so late events land on the right day) |

3. **Tests:** `tests/unit/test_transforms.py` with at least **6** pytest tests using small hand-made DataFrames
   (a local `SparkSession` fixture). Each defect type should have a test. Run them in the container:
   ```powershell
   docker compose -f local/docker-compose.yml --profile spark run --rm glue-spark "python3 -m pytest tests/unit/test_transforms.py -q"
   ```
   Paste the final pytest summary line into `docs/service-notes/glue-etl.md`.
4. **Packaging:** `scripts/setup/package-transforms.ps1` zips the package and uploads it to
   `s3://<scripts-bucket>/glue/libs/retailflow_transforms.zip`. Glue jobs load it with `--extra-py-files`.

### Task 1 guide: the split pattern and its traps

These rules come from mistakes made while writing `clean_orders` and `clean_order_items`. They apply to every
`clean_*` function you still have to write.

**The one rule:** every input row ends up in **exactly one** output: good *or* quarantine. Never both, never neither.

**Shape of every function:**
1. **Dedupe first.**
2. For each check, split the remaining rows in two: rows that fail go to quarantine with a `dq_reason`, rows that pass go on to the next check.
3. Run **type clean-up (casts, upper-casing, trimming) on the good rows only**, at the end.
4. `unionByName` the quarantine pieces and return `(good, quarantine)`.

**Traps you will hit:**

| Trap | What goes wrong | Do this instead |
|---|---|---|
| Returning the pre-check DataFrame as `good` | Bad rows land in silver *and* quarantine. Reconciliation overcounts. | `good` must be the output of the last check, not an earlier variable. |
| Filtering a DataFrame that is already filtered (`isNull()` then `isNotNull()` on the same frame) | `good` is always empty. Every valid row is silently lost. | Split the *same unfiltered* frame two ways. |
| NULL in a filter | `NULL > 0` and `NULL <= 0` are both NULL, and `filter` drops NULL. The row matches neither side and vanishes. | Define one condition `is_good`; quarantine = `~is_good \| col.isNull()`. |
| Left join + `isNull()` to find unknown keys | Pulls in the other table's columns, and **duplicates rows** when the other table has duplicate keys. | `left_anti` join = rows with **no** match; `left_semi` join = rows **with** a match. Neither adds columns or rows. (DEA-C01 asks about these.) |
| Date pattern letters | `YYYY` is week-based year: Spark 3 rejects it. `hh` is the 12-hour clock, so `20:39:28` fails. | `yyyy` for year, `HH` for 0–23 hours, `mm` minutes, `MM` months. |
| Overwriting the raw column when parsing | Quarantine shows NULL instead of the bad value, so you can't see what arrived. | Parse into a new column (e.g. `order_ts_parsed`); swap it in on the good side only. |
| Casting before the split | Quarantine gets cast values. A bad `"12,50"` becomes NULL there too. | Cast after the split, on `good` only. Quarantine keeps raw values. |
| One row failing two checks | Counted twice in quarantine. | Run checks in sequence: each check only sees rows that passed the previous one. |
| `F.lit` forgotten | `withColumn('dq_reason', 'text')` throws: it needs a Column. | `F.lit('text')`. |
| Comparing a **string** column to a number | `"abc" > 0` is NULL, but `isNull()` on the raw value is false. The row is lost. | Check the crawler type. If it's a string, cast first and quarantine rows where the cast gives NULL. |

**Decisions to justify in your notes** (no single right answer):
- Dedupe key: full-row `dropDuplicates()` removes only exact copies. Business keys (`order_id`; `order_id` + `line_number`) also catch re-sent rows with changed values.
- Which version wins when deduping on a key: `updated_at` (newest version of the record) or `order_ts`?
- One `dq_reason` per check (`unparseable_order_ts`, `unknown_customer_id`, ...) or one generic reason?

**Self-check every function before you move on:**
```python
assert good.count() + quarantine.count() == deduped_input.count()   # nothing lost, nothing doubled
assert good.count() > 0                                              # catches "good is always empty"
# no business key appears in both outputs
assert not ({r.order_id for r in good.collect()} & {r.order_id for r in quarantine.collect()})
```

**What your tests should cover** (one small fixture can hit most of these):
- an exact duplicate row
- a valid evening timestamp (`20:00:00`) and an unparseable one (`01/11/2026 00:54`)
- an unknown key and a NULL key (e.g. `customer_id`)
- duplicate keys in the lookup table (`customers`), to prove orders aren't duplicated
- NULL, zero and negative values in numeric checks
- the three assertions above, plus the output schema (e.g. `order_total` is `decimal(12,2)`)

## Task 2 — Bronze → Silver Glue job

**`src/transformation/glue_jobs/bronze_to_silver/bronze_to_silver.py`** + CloudFormation
**`infrastructure/cloudformation/03-etl.yaml`** deployed as stack **`retailflow-03-etl`**
(with a re-runnable `scripts/setup/deploy-phase03.ps1` that also uploads the job scripts to the scripts bucket).

**IAM role `retailflow-glue-etl-role`** (least privilege):
- [ ] `AWSGlueServiceRole` managed policy
- [ ] S3 **read** on the raw bucket and the scripts bucket, **read/write** on curated and analytics. No `s3:*`, no `Resource: "*"` for S3.

**Glue job `retailflow-bronze-to-silver`:**
- [ ] `GlueVersion: "5.0"`, `WorkerType: G.1X`, `NumberOfWorkers: 2`, `Timeout` ≤ 30 minutes, `MaxRetries: 0`
- [ ] `--job-bookmark-option job-bookmark-enable` (and a `transformation_ctx` on every source)
- [ ] `--extra-py-files` → your zip · `--enable-metrics` · `--enable-continuous-cloudwatch-log`
- [ ] Reads the **crawler tables** in `retailflow_raw` through the Data Catalog
- [ ] Writes silver tables **into `retailflow_curated`** as Snappy Parquet, **registering them in the catalog from the job** (no crawler for silver):

  | Table | Partitioned by |
  |---|---|
  | `orders` | `order_date` |
  | `order_items` | `order_date` |
  | `customers` | — |
  | `products` | — |
  | `clickstream` | `event_date` |
  | `quarantine_<dataset>` (one per dataset, or one table with a `dataset` column) | your choice |

- [ ] Run it **twice**. The second run must process nothing new (bookmarks). Record both runs' durations and row counts in your notes.
- [ ] **Reconciliation** in notes: for orders, raw rows = silver + quarantine + duplicates removed. Show the numbers.

## Task 3 — Silver → Gold Glue job

**`src/transformation/glue_jobs/silver_to_gold/silver_to_gold.py`**, job **`retailflow-silver-to-gold`** (same settings),
database **`retailflow_gold`** (in your template), output under `s3://<analytics-bucket>/gold/`:

| Gold table | Grain | Columns (at least) |
|---|---|---|
| `daily_sales` | one row per `order_date` × `category` | orders, units, revenue, avg_order_value |
| `customer_ltv` | one row per customer | first_order_date, last_order_date, order_count, lifetime_revenue, loyalty_tier, city |
| `product_funnel` | one row per product | product_views, add_to_carts, purchases, view_to_purchase_rate |

- Use **only delivered/shipped orders** for revenue (decide how to treat CANCELLED/RETURNED, and justify it in your notes).
- Gold can be a full overwrite each run. Explain in your notes why bookmarks don't fit aggregates.

## Task 4 — Data Quality + DataBrew

- [ ] **Glue Data Quality ruleset** `retailflow-silver-orders-dq` (in your template, `AWS::Glue::DataQualityRuleset`) on
      `retailflow_curated.orders`, with **at least 6 DQDL rules**: completeness, uniqueness, a value range, an allowed-values list,
      a row-count bound, and one of your choice (e.g. `ColumnLength`, `CustomSql`, `ReferentialIntegrity`).
- [ ] Run an evaluation (console or `aws glue start-data-quality-ruleset-evaluation-run` with 2 workers). Get a score, look at any failing rule, and explain it in your notes.
- [ ] **DataBrew:** a dataset on `retailflow_raw.products` + a **profile job**, run once. Note two findings from the profile.
      (DataBrew profile jobs bill per node-minute. Set max capacity to 1–2 nodes.)

## Task 5 — Exam notes

**`docs/service-notes/glue-etl.md`** (your measurements, reconciliation and test output also go here). Answer:
1. DPUs and worker types (G.025X, G.1X, G.2X, G.4X/8X, Z.2X); the **Flex** execution class: when to use it and the trade-off.
2. Job bookmarks: how do they track state for S3 and for JDBC sources? Limitations, and how to reset or rewind.
3. DynamicFrame vs DataFrame; `resolveChoice`, `relationalize`, `ApplyMapping`, and when to convert between them.
4. `push_down_predicate` vs `catalogPartitionPredicate`, and how partition pruning reaches Glue.
5. The small-files problem in Glue: `groupFiles`/`groupSize`, and `coalesce` vs `repartition` before writing.
6. Glue vs **EMR** vs Lambda vs Athena CTAS: pick one for 4 different scenarios and justify it.
7. **EMR theory** (the Free plan blocks it): primary/core/task nodes, which can be Spot, EMRFS vs HDFS, EMR Serverless, EMR on EKS, transient vs long-running clusters.
8. Glue Data Quality vs Deequ; what DQDL is; how to stop a pipeline on a failed rule.
9. DataBrew: what it's for, recipes vs profile jobs, who it targets.
10. Writing to the catalog from a job (`enableUpdateCatalog`, `partitionKeys`); schema evolution of silver tables.

---

## Self-check
Check every task's result yourself (console, AWS CLI or Athena), then run:
```powershell
.\scripts\utils\check-costs.ps1
```

## Cost & cleanup
- Keep `NumberOfWorkers: 2` and short timeouts while developing. Iterate **locally in Docker** and run on AWS only when tests pass.
- Glue interactive sessions (notebooks in Glue Studio) bill while idle. Stop them, or set a 30-minute idle timeout.
- Nothing in this lab runs continuously, so there's nothing to tear down. Check with `scripts\utils\check-costs.ps1` anyway.
