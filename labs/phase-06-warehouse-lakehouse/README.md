# Lab 6 — Warehouse & Lakehouse: Iceberg star schema, SCD Type 2, Postgres, Redshift design

**Domain focus:** Data Store Management (26%) · Data Ingestion & Transformation (34%)
**Time:** 10–12 hours · **Cost:** under $1 of credits (Athena scans a few MB per query)
**Prerequisites:** Lab 3 done (silver tables in `retailflow_curated`), Docker Desktop for the local warehouse

## Scenario
Finance wants revenue by month, category and **the customer's loyalty tier at the time of the order**, not today's tier.
That needs a dimensional model with history:
- a **star schema**: one fact table at order-line grain, with date, product and customer dimensions;
- **SCD Type 2** on customers, so a change of city or tier closes the old row and opens a new one;
- the same model in a **warehouse engine**, to practise Redshift-style SQL.

Redshift is blocked on the Free plan. The star schema is built twice: as **Iceberg tables in Athena** (on AWS) and in
**PostgreSQL** (locally, with the same SQL patterns Redshift uses). The Redshift-specific design is written as DDL to study.

## Architecture

```
retailflow_curated (silver)                      retailflow_gold (Iceberg, s3://<analytics>/gold/star/)
  orders ─┐                                        dim_date      (SCD0, 2026–2027)
  order_items ─┼── MERGE (Athena) ──────────────►   dim_product   (SCD1, overwrite)
  customers ─┤                                      dim_customer  (SCD2: valid_from, valid_to, is_current)
  products ─┘                                       fact_sales    (order line, partitioned by month(order_ts))

data/sample/*.csv ── COPY ──► Postgres stg.* ── CALL dw.sp_run_all() ──► dw.dim_* / dw.fact_sales ──► dw.mv_daily_sales
```

## Cost rules
| Resource | Cost | Rule |
|---|---|---|
| Athena Iceberg tables | per TB scanned; tiny here | The workgroup's scan limit protects you. Run `OPTIMIZE` after many small MERGEs. |
| Postgres in Docker | free | `run-warehouse-local.ps1 -Down` when finished. |
| Redshift Serverless | blocked | Study the DDL in `src/warehouse/redshift/star_schema.sql`. |

---

## Task 1 — Iceberg star schema in Athena
- [x] `src/analytics/athena/star/01_create_star.sql`: Iceberg tables `dim_date`, `dim_product`, `dim_customer`,
      `fact_sales` (partitioned by `month(order_ts)`), `customer_overrides`, and the view `v_customer_source` (latest silver row
      per customer, with the latest override applied).
- [x] `02_load_dims.sql`: `MERGE` for `dim_date` (generated calendar) and `dim_product` (**SCD Type 1**: update in place).

## Task 2 — SCD Type 2 customers
- [x] `03_scd2_customers.sql` in two steps:
  1. `MERGE` **closes** the current row of every customer whose city or loyalty tier changed (`valid_to = now`, `is_current = false`);
  2. `INSERT` adds a new current row for changed and brand-new customers, with `valid_from` = the old row's `valid_to`.
- [x] `04_simulate_customer_changes.sql` writes 25 overrides, so re-running step 1–2 creates real history.
- [x] Check: every customer has exactly one current row, and closed rows have no gaps or overlaps.

## Task 3 — Fact table with point-in-time joins
- [x] `05_load_fact.sql` `MERGE`s deduplicated silver orders and items into `fact_sales`. The customer key is the
      `dim_customer` version **valid when the order was placed** (`order_ts` between `valid_from` and `valid_to`), falling
      back to an UNKNOWN member.
- [x] `06_star_queries.sql`: revenue by month and category, revenue by tier **at order time**, Iceberg `$snapshots`, and
      `OPTIMIZE … REWRITE DATA USING BIN_PACK`.

## Task 4 — The same model in a warehouse engine (Postgres)
- [x] `src/warehouse/postgres/sql/01_schema.sql`: `stg.*` text staging tables; `dw` dimensions with identity surrogate keys,
      an unknown member (−1), a partial unique index that allows only one current row per customer, foreign keys from the fact,
      and a `dw.load_audit` table.
- [x] `02_procedures.sql`: `sp_load_dim_date`, `sp_load_dim_product` (MERGE), `sp_scd2_dim_customer`, `sp_load_fact_sales`
      and `sp_run_all`, each writing row counts to the audit table.
- [x] `03_views.sql`: materialized view `dw.mv_daily_sales` and a revenue-by-tier-at-order view.
- [x] `src/warehouse/postgres/load_local.py` applies the SQL, streams the CSVs in with `COPY FROM STDIN`, runs the
      procedures and prints a report. `--simulate-changes N` changes N customers and re-runs SCD2.

## Task 5 — Redshift design (theory, written as DDL)
- [x] `src/warehouse/redshift/star_schema.sql`: `DISTSTYLE ALL` dimensions, a fact distributed on `customer_sk` with a compound
      sort key on date, `COPY` from Parquet, `MERGE`, a **Spectrum** external schema over the Glue catalog, an auto-refresh
      materialized view, a stored procedure, `UNLOAD` to Parquet, `VACUUM`/`ANALYZE` and a data share.

## How to run
```powershell
.\scripts\setup\deploy-phase06.ps1
.\scripts\setup\deploy-phase06.ps1 -SimulateChanges
.\scripts\setup\run-warehouse-local.ps1
.\scripts\setup\run-warehouse-local.ps1 -SimulateChanges 25
```

## Exam notes
1. Star vs snowflake; fact grain; surrogate vs natural keys; unknown members.
2. SCD Types 0, 1, 2 and 3, and how each is written with `MERGE`.
3. Iceberg on Athena: ACID `MERGE`/`UPDATE`/`DELETE`, hidden partitioning, snapshots and time travel, `OPTIMIZE` and `VACUUM`.
4. Redshift distribution styles (AUTO, EVEN, KEY, ALL), sort keys (compound vs interleaved), and how they avoid data movement.
5. Redshift Spectrum vs `COPY`; materialized views and auto refresh; workload management and concurrency scaling.
6. `UNLOAD` to S3, data sharing across clusters and accounts, Redshift Serverless RPUs.
7. Lake House vs warehouse: when Athena on Iceberg is enough and when Redshift is worth it.

## Cleanup
```powershell
.\scripts\setup\run-warehouse-local.ps1 -Down
```
The Iceberg tables cost nothing while idle. `teardown-all.ps1 -IncludeData` drops them.
