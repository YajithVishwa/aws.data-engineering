/* 
    retailflow_curated.orders_parquet: CTAS from raw orders, format='PARQUET', write_compression='SNAPPY', partitioned by order_date, located under s3://<curated-bucket>/ctas/orders_parquet/
*/

CREATE TABLE retailflow_curated.orders_parquet
WITH (
    format = 'PARQUET',
    write_compression = 'SNAPPY',
    external_location = 's3://retailflow-325054522164-curated/ctas/orders_parquet/',
    partitioned_by = ARRAY['order_date']
) AS
SELECT *
FROM retailflow_raw.orders;

/* 
    retailflow_curated.clickstream_parquet: same idea, partitioned by year, month, day, and flatten device.type and geo.country into top-level columns
*/


CREATE TABLE retailflow_curated.clickstream_parquet
WITH (
    format = 'PARQUET',
    write_compression = 'SNAPPY',
    external_location = 's3://retailflow-325054522164-curated/ctas/clickstream_parquet/',
    partitioned_by = ARRAY['year', 'month', 'day']
) AS
SELECT event_id, session_id, customer_id, event_type, product_id, event_ts, device.type, geo.country, page, year, month, day FROM retailflow_raw.clickstream;