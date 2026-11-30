# Lab 4 — Databases & Ingestion: RDS, Glue JDBC, DynamoDB

**Domain focus:** Data Ingestion & Transformation (34%) · Data Store Management (26%)
**Time:** 10–14 hours (two weeks) · **Cost:** about $3–6 of credits *if you follow the cost rules below* (more if RDS or the VPC endpoints run for days)
**Prerequisites:** Lab 3 done, `config/project.env` loaded, `aws login` active

## Scenario
RetailFlow's web shop runs on an **operational database** (PostgreSQL on RDS) and keeps shopping carts in
**DynamoDB**. The data lake must ingest both **without full reloads**:
- Orders change after they're placed (status, `updated_at`). Pull only what changed since the last run: a
  watermark-based "CDC-lite" with Glue JDBC.
- Carts change constantly. Capture every change as an event with DynamoDB Streams → Lambda → S3.
- Analysts want a consistent snapshot of carts without hurting the live table: DynamoDB **export to S3** → Athena.

DMS is the exam's answer for real log-based CDC, but the Free plan blocks it. You build the watermark version and
learn exactly what it misses, which is the comparison the exam asks about.

### Lessons from Labs 1–3 that apply here
- **No hard-coded account IDs or bucket names** in code or templates (`!Sub`, job arguments, `project.env`).
- **Deploy scripts are re-runnable** (`cloudformation deploy`) and check `$LASTEXITCODE` after every AWS call.
- **Reconcile** every load: rows in = rows out + rows rejected, with the numbers in your notes.
- In your notes, **answer from facts**, not guesses. If you can check it, check it.

## Architecture you'll build

```
laptop ──load_rds.py──►  RDS PostgreSQL  shop.orders  (db.t4g.micro, password managed by RDS in Secrets Manager)
                              │  JDBC (inside the default VPC: Glue connection + security groups + VPC endpoints)
                              ▼
               Glue job retailflow-rds-incremental  (bookmark on updated_at)
                              ▼
               s3://<raw>/rds/orders/ingest_date=…/   →  retailflow_raw.rds_orders

cart_activity.py ──►  DynamoDB carts (on-demand, GSI, TTL) ──Streams──► Lambda retailflow-cart-cdc ──► s3://<raw>/cdc/carts/dt=…/
                              │                                              └─ failures ─► SQS DLQ
                              └── export to S3 (PITR) ──► s3://<raw>/exports/carts/ ──► Athena retailflow_raw.carts_export
```

## ⚠️ Cost rules for this lab (read first)
Lab 4 is the first lab with resources that **cost money while idle**:

| Resource | Idle cost (approx.) | Rule |
|---|---|---|
| RDS `db.t4g.micro` | instance-hours + 20 GB storage + public IPv4 | **Stop it** after each session (it auto-restarts after 7 days!). Delete it when the lab is done. |
| VPC **interface** endpoints | per endpoint, per AZ, per hour | Put them in their **own stack** and delete that stack after each JDBC session. Use **one subnet** so each endpoint has one ENI. |
| RDS-managed secret | $0.40/month, prorated | Deleted with the instance. |
| S3 **gateway** endpoint | free | Can stay. |
| DynamoDB on-demand, Lambda, SQS, PITR | cents at this scale | Fine. Delete when the lab is done. |
| NAT gateway | ~$32/month | **Never.** You don't need one (see Task 2). |

Run `scripts\utils\check-costs.ps1` at the start and end of every session.

---

## Task 1 — RDS PostgreSQL + load the orders

**`infrastructure/cloudformation/04-databases.yaml`** → stack **`retailflow-04-databases`**, deployed by a re-runnable
**`scripts/setup/deploy-phase04.ps1`**.

**RDS instance** `retailflow-shop-db` in the **default VPC**:
- [ ] PostgreSQL 16, `db.t4g.micro`, 20 GB `gp3`, **single-AZ**, `StorageEncrypted: true`, Performance Insights and Enhanced Monitoring **off**
- [ ] `ManageMasterUserPassword: true`, so RDS creates and stores the password in **Secrets Manager**. No password in the template, the scripts or `project.env`.
- [ ] `PubliclyAccessible: true` **only** so your laptop can load data. The security group allows 5432 from **your IP only** (a `MyIpCidr` parameter; keep the value in `config/project.env`, which is git-ignored) and from the Glue security group. **Never `0.0.0.0/0`.**
- [ ] `DeletionPolicy: Delete` (a lab choice: no final-snapshot cost). Write one sentence in your notes on what production would use and why.
- [ ] `BackupRetentionPeriod: 1`, `DeletionProtection: false`

**Schema and load:** **`scripts/ingest/load_rds.py`** (Python, `psycopg[binary]` in the venv) that:
1. Reads the secret (boto3 `secretsmanager`), then connects. The secret ARN comes from the stack outputs, not a literal.
2. Creates `shop.orders` with **real constraints**: `order_id` primary key, `order_ts timestamp NOT NULL`,
   `order_total numeric(12,2)`, `status text`, `updated_at timestamp NOT NULL`, plus an **index on `updated_at`**
   (Task 2 queries on it; explain why the index matters).
3. Loads `data/sample/orders/**.csv`. An OLTP table **rejects** what the lake accepted: duplicate `order_id`s and
   unparseable timestamps. Decide how to handle them (e.g. `ON CONFLICT … DO NOTHING`, skip and count) and print a reconciliation:
   `read = inserted + duplicates rejected + bad timestamps rejected`. Compare those numbers with `_manifest.json`.
4. Is **re-runnable**: running it twice must not double the data or crash.

**`scripts/teardown/teardown-phase04.ps1`**: stops or deletes everything that costs money while idle (endpoints stack, RDS).
Use flags or two modes ("stop for today" vs "delete when the lab is done").

## Task 2 — Incremental JDBC extract with Glue

Glue workers run **inside your VPC** when a job uses a connection. They get **private IPs only**, so with no NAT gateway they
reach AWS services only through **VPC endpoints**.

**Networking** (in `04-databases.yaml`, except the interface endpoints):
- [ ] A Glue security group with a **self-referencing inbound rule** (all TCP from itself). Find out *why* Glue needs it.
- [ ] An **S3 gateway endpoint** on the default VPC's route table (free).
- [ ] **`infrastructure/cloudformation/04-endpoints.yaml`** → stack **`retailflow-04-endpoints`**: the **interface** endpoints
      the job needs to call AWS APIs from inside the VPC (with private DNS). At minimum the job must read the secret.
      The Glue docs also mention STS and Glue endpoints. **Work out which ones you actually need from the job's error messages**,
      and write the troubleshooting path in your notes. Deploy this stack only for JDBC sessions; delete it afterwards.

**Glue connection** `retailflow-shop-jdbc` (`AWS::Glue::Connection`, type `JDBC`):
- [ ] URL `jdbc:postgresql://<endpoint>:5432/<db>` built with `!GetAtt`/`!Sub`
- [ ] Credentials via **`SECRET_ID`** → the RDS-managed secret. **No username or password in connection properties.**
- [ ] `PhysicalConnectionRequirements`: one subnet + its AZ + the Glue security group
- [ ] "Test connection" succeeds (console). Screenshot not needed; the job runs are the proof.

**IAM role** `retailflow-glue-jdbc-role` (new, least privilege): `AWSGlueServiceRole` + `secretsmanager:GetSecretValue`
on **that one secret** + read the scripts bucket + write **only** `s3://<raw>/rds/*`.

**Glue job** `retailflow-rds-incremental`, script **`src/ingestion/glue_jobs/rds_incremental/rds_incremental.py`**:
- [ ] Glue 5.0, G.1X × 2, `Timeout` ≤ 15, `MaxRetries: 0`, `Connections: [retailflow-shop-jdbc]`, bookmarks **enabled**
- [ ] Reads `shop.orders` through the connection with **job bookmark keys**: `jobBookmarkKeys: ["updated_at"]`,
      `jobBookmarkKeysSortOrder: "asc"` (and a `transformation_ctx`!)
- [ ] Writes Parquet to `s3://<raw>/rds/orders/` partitioned by **`ingest_date`** (the run date) and registers
      **`retailflow_raw.rds_orders`** from the job
- [ ] Parallel read: set `hashfield`/`hashpartitions` (or explain in notes why you didn't)

**Prove the watermark works:**
1. **Run 1**: full extract. Rows should equal Task 1's `inserted`.
2. **`scripts/ingest/simulate_changes.py`**: in one transaction, **update** 200 orders (`status`, `updated_at = now()`),
   **insert** 100 new orders (use IDs above the current max), and **delete** 20 orders. Print exactly which IDs it touched.
3. **Run 2**: must extract **only the changed rows**. Which count do you expect, and do you get it?
4. In your notes: run 1 vs run 2 counts, and **what happened to the 20 deleted orders** in the lake. Explain why, and name two
   ways to capture deletes (one with a schema change, one without).

> Watch out: a timestamp bookmark key with low precision, or rows committed late with an older `updated_at`, can be skipped.
> Note one scenario where the watermark misses an update.

## Task 3 — DynamoDB carts + change stream

**`infrastructure/cloudformation/04-dynamodb.yaml`** → stack **`retailflow-04-dynamodb`**.

**Table `retailflow-carts`.** Design the keys for these **access patterns**, with **no `Scan`** for any of them:
1. Get every item in one customer's open cart.
2. Add, change the quantity of, or remove one product in a cart.
3. List all **abandoned** carts (status `OPEN`, not touched for 24 h) across all customers, newest first.
4. Abandoned carts disappear on their own 7 days after the last change.

- [ ] `BillingMode: PAY_PER_REQUEST`
- [ ] Partition and sort key that serve patterns 1–2. Write in your notes **why** your partition key won't create a hot partition.
- [ ] A **GSI** for pattern 3. Hint: look up **sparse indexes**: an item only appears in a GSI if it has the index key attributes.
- [ ] **TTL** on an attribute for pattern 4 (epoch seconds)
- [ ] **Streams** with `NEW_AND_OLD_IMAGES`
- [ ] PITR enabled (needed for Task 4)

**`scripts/ingest/cart_activity.py`** (boto3): simulates about 300 cart operations for about 50 customers: add items,
change quantities, remove items, check out (status change), and abandon carts. Use **`batch_writer`** for the initial load and
at least one **conditional write** (e.g. "change quantity only if the cart is still `OPEN`"). Catch
`ConditionalCheckFailedException` and count it.

**Lambda `retailflow-cart-cdc`** (Python 3.12), code in **`src/ingestion/lambda/cart_cdc/handler.py`**:
- [ ] Converts each stream record to one JSON line: `event_name` (INSERT/MODIFY/REMOVE), keys, **plain** old/new images
      (use boto3's `TypeDeserializer`, no `{"S": …}` wrappers in the lake), `approximate_creation_time`, `sequence_number`,
      and `is_ttl_delete` (find out how a TTL delete looks different in the stream)
- [ ] Writes **one object per batch** to `s3://<raw>/cdc/carts/dt=YYYY-MM-DD/`. Make the key **deterministic** (e.g. from the
      first sequence number), so a retried batch overwrites instead of duplicating. Explain why that matters.
- [ ] **Event source mapping:** batch size ≤ 100, `MaximumBatchingWindowInSeconds` > 0, `BisectBatchOnFunctionError: true`,
      `MaximumRetryAttempts` ≤ 3, `FunctionResponseTypes: [ReportBatchItemFailures]`, an **on-failure destination** SQS queue
      `retailflow-cart-cdc-dlq`
- [ ] Least-privilege role: stream read, `s3:PutObject` on `cdc/carts/*` only, `sqs:SendMessage` on the DLQ only. Log retention 7 days.
- [ ] **`tests/unit/test_cart_cdc.py`**: at least **3** pytest tests of the record→JSON conversion using hand-made stream
      events (no AWS calls): INSERT, MODIFY, and a TTL REMOVE. Run with `.\.venv\Scripts\python.exe -m pytest tests/unit/test_cart_cdc.py -q`.
- [ ] Packaging: zip the handler to `s3://<scripts>/lambda/cart_cdc.zip` from your deploy script (the template points `Code` at it).

**Reconcile:** number of operations your script performed vs number of change records in S3. Explain any difference
(conditional failures? no-op updates?).

## Task 4 — DynamoDB export → Athena

- [ ] Export the table with **export to S3** (`aws dynamodb export-table-to-point-in-time`, format `DYNAMODB_JSON`) to
      `s3://<raw>/exports/carts/`
- [ ] Athena table **`retailflow_raw.carts_export`** over the export's data files (find which folder holds them, and what one
      line looks like), and a query that answers: **how many carts are `OPEN`, and the top 5 products by quantity in open carts?**
- [ ] Notes: export to S3 vs `Scan` vs the Glue DynamoDB connector. Which one consumes table capacity, and why does that matter for a live table?

## Task 5 — Exam notes

**`docs/service-notes/databases-ingestion.md`** (your reconciliations and run counts also go here). Answer:
1. RDS vs Aurora vs Aurora Serverless v2. **Multi-AZ vs read replicas**: which gives HA, which gives read scaling, and is either a backup?
2. Secrets Manager vs SSM Parameter Store; secret rotation; the RDS-managed master password you used.
3. Glue JDBC networking: the self-referencing SG, the S3 gateway endpoint, why no NAT, which interface endpoints you needed and **how you found out**.
4. JDBC job bookmarks: how `jobBookmarkKeys` works, its rules (monotonic key, sort order), and what it can't see.
5. Parallel JDBC reads: Glue `hashfield`/`hashexpression`/`hashpartitions` vs Spark `partitionColumn`/`lowerBound`/`upperBound`/`numPartitions`; pushing filters to the database (`sampleQuery`, `filterPredicate`).
6. Watermark CDC vs **log-based CDC** (PostgreSQL logical replication / WAL, MySQL binlog). Why deletes need log-based CDC or soft deletes.
7. **DMS theory** (blocked on the Free plan): replication instance vs DMS Serverless, source/target endpoints, full load vs CDC vs full load + CDC, table mappings (selection and transformation rules), LOB modes, data validation, **SCT** for heterogeneous migrations, S3 as a target (Parquet, the `Op` column on CDC files).
8. DynamoDB capacity: on-demand vs provisioned + auto scaling; **RCU/WCU math** (4 KB reads, strongly vs eventually consistent, 1 KB writes, transactional ×2); hot partitions, adaptive capacity, write sharding.
9. **GSI vs LSI**: when each can be created, consistency, own capacity, the 10 GB item-collection limit; sparse indexes.
10. **DynamoDB Streams vs Kinesis Data Streams for DynamoDB**: retention, consumers, ordering, duplicates. The Lambda event source mapping settings you used and what each one protects against.
11. TTL: how fast deletes happen, how they appear in the stream, cost.
12. Other ingestion services, **one scenario each**: AppFlow, DataSync, Transfer Family, Snowball/Snowcone, Aurora/RDS **zero-ETL** to Redshift.

---

## Self-check
Check every task's result yourself (console, AWS CLI or Athena), then run:
```powershell
.\scripts\utils\check-costs.ps1
```

## Cleanup
- **After each session:** delete `retailflow-04-endpoints`, stop the RDS instance, run `check-costs.ps1`.
- **When the lab is done:** delete the endpoints, databases and dynamodb stacks with your teardown script. Keep the S3 data
  (`rds/`, `cdc/`, `exports/`). It costs almost nothing, and later labs can use it as input.
