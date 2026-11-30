-- Lab 6 star schema as Iceberg tables in retailflow_gold (Athena supports MERGE on Iceberg only).

CREATE TABLE IF NOT EXISTS retailflow_gold.dim_date (
    date_key int,
    full_date date,
    year int,
    quarter int,
    month int,
    month_name string,
    day_of_month int,
    day_of_week int,
    day_name string,
    is_weekend boolean
)
LOCATION 's3://${ANALYTICS_BUCKET}/gold/star/dim_date/'
TBLPROPERTIES ('table_type' = 'ICEBERG', 'format' = 'parquet', 'write_compression' = 'snappy');

CREATE TABLE IF NOT EXISTS retailflow_gold.dim_product (
    product_key string,
    product_name string,
    category string,
    price decimal(12, 2),
    supplier string,
    is_active boolean,
    updated_at timestamp
)
LOCATION 's3://${ANALYTICS_BUCKET}/gold/star/dim_product/'
TBLPROPERTIES ('table_type' = 'ICEBERG', 'format' = 'parquet', 'write_compression' = 'snappy');

CREATE TABLE IF NOT EXISTS retailflow_gold.dim_customer (
    customer_sk string,
    customer_id string,
    city string,
    loyalty_tier string,
    signup_date date,
    valid_from timestamp,
    valid_to timestamp,
    is_current boolean
)
LOCATION 's3://${ANALYTICS_BUCKET}/gold/star/dim_customer/'
TBLPROPERTIES ('table_type' = 'ICEBERG', 'format' = 'parquet', 'write_compression' = 'snappy');

CREATE TABLE IF NOT EXISTS retailflow_gold.fact_sales (
    order_id string,
    line_number int,
    date_key int,
    order_ts timestamp,
    customer_sk string,
    product_key string,
    status string,
    quantity int,
    unit_price decimal(12, 2),
    revenue decimal(14, 2)
)
PARTITIONED BY (month(order_ts))
LOCATION 's3://${ANALYTICS_BUCKET}/gold/star/fact_sales/'
TBLPROPERTIES ('table_type' = 'ICEBERG', 'format' = 'parquet', 'write_compression' = 'snappy');

CREATE TABLE IF NOT EXISTS retailflow_gold.customer_overrides (
    customer_id string,
    city string,
    loyalty_tier string,
    changed_at timestamp
)
LOCATION 's3://${ANALYTICS_BUCKET}/gold/star/customer_overrides/'
TBLPROPERTIES ('table_type' = 'ICEBERG', 'format' = 'parquet', 'write_compression' = 'snappy');

CREATE OR REPLACE VIEW retailflow_gold.v_customer_source AS
WITH latest AS (
    SELECT customer_id, city, loyalty_tier, signup_date,
           row_number() OVER (PARTITION BY customer_id ORDER BY ingest_date DESC) AS rn
    FROM retailflow_curated.customers
),
overrides AS (
    SELECT customer_id, city, loyalty_tier,
           row_number() OVER (PARTITION BY customer_id ORDER BY changed_at DESC) AS rn
    FROM retailflow_gold.customer_overrides
)
SELECT l.customer_id,
       coalesce(o.city, l.city) AS city,
       coalesce(o.loyalty_tier, l.loyalty_tier) AS loyalty_tier,
       try_cast(l.signup_date AS date) AS signup_date
FROM latest l
LEFT JOIN overrides o ON o.customer_id = l.customer_id AND o.rn = 1
WHERE l.rn = 1
