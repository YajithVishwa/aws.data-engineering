CREATE TABLE retailflow_curated.customers_iceberg
WITH (
    table_type = 'ICEBERG',
    format = 'PARQUET',
    location = 's3://retailflow-325054522164-curated/iceberg/customers/',
    is_external = false
)
AS
with temp_cte as (
SELECT *, row_number() over (partition by customer_id order by ingest_date) as rn FROM "retailflow_raw"."customers" 
)
SELECT customer_id, first_name, last_name, email, phone, city, signup_date, loyalty_tier, ingest_date from temp_cte where
rn = 1;


MERGE INTO retailflow_curated.customers_iceberg AS tgt 
USING (SELECT 'C005001' AS customer_id, 'yajith' AS first_name, 'vishwa' AS last_name, 'test.customer@example.com' AS email, '0400000000' AS phone, 'Madurai' AS city, '2026-11-24' AS signup_date, 'gold' AS loyalty_tier, '2026-11-24' AS ingest_date) AS src
ON src.customer_id = tgt.customer_id 
WHEN MATCHED THEN 
    UPDATE SET first_name = src.first_name, last_name = src.last_name, email = src.email, phone = src.phone, city = src.city, signup_date = src.signup_date, loyalty_tier = src.loyalty_tier, ingest_date = src.ingest_date
WHEN NOT MATCHED THEN 
    INSERT (customer_id, first_name, last_name, email, phone, city, signup_date, loyalty_tier, ingest_date) VALUES (src.customer_id, src.first_name, src.last_name, src.email, src.phone, src.city, src.signup_date, src.loyalty_tier, src.ingest_date);


DELETE FROM retailflow_curated.customers_iceberg WHERE customer_id = 'C005001';

SELECT * from "customers_iceberg$snapshots";

/*
#	committed_at	snapshot_id	parent_id	operation	manifest_list	summary
1	2026-11-24 15:06:15.412 UTC	1528909562218129594		append	s3://retailflow-325054522164-curated/iceberg/customers/metadata/snap-1528909562218129594-1-25cb629d-e5c0-48f5-8db3-74a71e37c29b.avro	{changed-partition-count=1, added-data-files=1, total-equality-deletes=0, added-records=5000, trino_query_id=20261124_150614_00061_fwm7q, total-position-deletes=0, added-files-size=118391, total-delete-files=0, total-files-size=118391, total-records=5000, total-data-files=1}
2	2026-11-24 15:14:44.674 UTC	5987644808751766997	1528909562218129594	overwrite	s3://retailflow-325054522164-curated/iceberg/customers/metadata/snap-5987644808751766997-1-81531209-63c5-4201-a7d4-552349a93622.avro	{changed-partition-count=1, added-data-files=1, total-equality-deletes=0, added-records=1, trino_query_id=20261124_151443_00106_zvng7, total-position-deletes=0, added-files-size=1604, total-delete-files=0, total-files-size=119995, total-records=5001, total-data-files=2}
3	2026-11-24 15:18:04.534 UTC	3096355829501325960	5987644808751766997	overwrite	s3://retailflow-325054522164-curated/iceberg/customers/metadata/snap-3096355829501325960-1-e5df6634-89a1-44b9-b27c-d4d792f75f07.avro	{added-position-deletes=1, total-equality-deletes=0, trino_query_id=20261124_151803_00088_x9put, added-position-delete-files=1, added-delete-files=1, total-records=5001, changed-partition-count=1, total-position-deletes=1, added-files-size=1037, total-delete-files=1, total-files-size=121032, total-data-files=2}
*/

SELECT * FROM retailflow_curated.customers_iceberg
FOR VERSION AS OF 5987644808751766997;

OPTIMIZE retailflow_curated.customers_iceberg REWRITE DATA USING BIN_PACK;


VACUUM retailflow_curated.customers_iceberg;