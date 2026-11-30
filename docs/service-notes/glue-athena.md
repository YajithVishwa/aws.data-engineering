SELECT max(order_total) FROM retailflow_raw.orders; -- 16818.6, 3.97 MB scanned, 633 ms runtime

SELECT status, order_id FROM retailflow_curated.orders_parquet where order_date = '2026-10-29'; -- 1616 rows, 8.17KB scanned, 427 ms runtime

ALTER TABLE retailflow_raw.orders DROP IF EXISTS PARTITION (order_date = '2026-11-21'); -- Run time: 227 ms

SELECT count(*) FROM retailflow_raw.orders WHERE order_date = '2026-11-21'; -- Run time: 491 ms

MSCK REPAIR TABLE retailflow_raw.orders; -- Run time: 1.499 sec

SELECT count(*) FROM retailflow_raw.orders WHERE order_date = '2026-11-21'; -- Run time: 514 ms, Data scanned: 135.39 KB

ALTER TABLE retailflow_raw.orders ADD PARTITION (order_date = '2026-11-21'); --  Run time: 215 ms

What does a crawler do? What are classifiers, and when do you write a custom one?

Crawler crawls to all the sub folders in mentioned s3 folders and create table in glue catalog. It also supports table creation with custom prefix, it also run on schedule, event, or even on demand.
Classifier is setting file format while crawlers.

Three ways to add partitions to a Hive table in the Glue Catalog. When is each the right choice?

Using MSCK Repair, add partition on alter, glue crawler.
Glue Crawler is the best with event trigger. No manual alter or msck query execution.

How is Athena priced? List 5 ways to cut cost and speed up queries.

Athena query cost calculated on how much tb of data scanned, each query rounded up to 10 mb.

1. Use columnar File format.
2. Compression for underlying files
3. Partition the data on creating tables
4. Avoid select * and use limit on adhoc query runs
5. Enforce workgroup and scan limit

What are workgroups for (cost control, isolation, enforcement)? What happens when the scan limit is hit?

Workgroup is to group users with fine grained access, control and isolated environment. We can also set limit for each workgroups so no cost high.
When the scan limit hits the ceiling, the query fails returing with error.

CTAS limits (e.g. partitions per query), and INSERT INTO for more.

100 partition per query on CTAS also if it exceeds more than 100, it will throw HIVE_TOO_MANY_OPEN_PARTITIONS error.

Hive tables vs Iceberg tables: ACID, schema/partition evolution, time travel, hidden partitioning, compaction.

Iceberg table tracks file level and hive tables works on folder/partition level using hive metastore


Athena federated query: what is it, and how does it work (connectors = Lambda)?

Athena works across the s3 via relational databases using connector.

Glue Schema Registry: what problem does it solve, and for which sources?

Glue Schema registry helps to solve schema for streaming data pipelines. producer and consumer can have static schema with this registry.



ALTER TABLE retailflow_curated.customers_iceberg SET TBLPROPERTIES (
  'vacuum_max_snapshot_age_seconds' = '60');

OPTIMIZE retailflow_curated.customers_iceberg REWRITE DATA USING BIN_PACK;

VACUUM retailflow_curated.customers_iceberg;

SELECT * from "customers_iceberg$snapshots";
TABLE_NOT_FOUND: line 1:15: Table 'awsdatacatalog.retailflow_raw."customers_iceberg$snapshots"' does not exist
This query ran against the "retailflow_raw" database, unless qualified by the query. Please post the error message on our forum  or contact customer support  with Query Id: eb61c61d-4116-42f7-a79e-1a9d35cc617

