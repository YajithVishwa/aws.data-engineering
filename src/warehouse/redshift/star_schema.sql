-- Redshift version of the star schema, for reading only (Redshift is blocked on the Free plan).
-- Dims use DISTSTYLE ALL (copied to every node); the fact is distributed on customer_sk.

CREATE SCHEMA IF NOT EXISTS dw;

CREATE TABLE dw.dim_date (
    date_key integer NOT NULL,
    full_date date NOT NULL,
    year smallint NOT NULL,
    quarter smallint NOT NULL,
    month smallint NOT NULL,
    month_name varchar(10) NOT NULL,
    day_of_month smallint NOT NULL,
    day_of_week smallint NOT NULL,
    day_name varchar(10) NOT NULL,
    is_weekend boolean NOT NULL,
    PRIMARY KEY (date_key)
)
DISTSTYLE ALL
SORTKEY (date_key);

CREATE TABLE dw.dim_product (
    product_key varchar(16) NOT NULL,
    product_name varchar(256),
    category varchar(64) NOT NULL ENCODE bytedict,
    price decimal(12, 2),
    supplier varchar(256),
    is_active boolean,
    PRIMARY KEY (product_key)
)
DISTSTYLE ALL
SORTKEY (product_key);

CREATE TABLE dw.dim_customer (
    customer_sk bigint IDENTITY(1, 1) NOT NULL,
    customer_id varchar(16) NOT NULL,
    city varchar(64) ENCODE bytedict,
    loyalty_tier varchar(16) ENCODE bytedict,
    signup_date date,
    valid_from timestamp NOT NULL,
    valid_to timestamp NOT NULL DEFAULT '9999-12-31',
    is_current boolean NOT NULL DEFAULT true,
    PRIMARY KEY (customer_sk)
)
DISTSTYLE KEY
DISTKEY (customer_sk)
SORTKEY (customer_id, valid_from);

CREATE TABLE dw.fact_sales (
    order_id varchar(16) NOT NULL,
    line_number integer NOT NULL,
    date_key integer NOT NULL REFERENCES dw.dim_date (date_key),
    order_ts timestamp NOT NULL,
    customer_sk bigint NOT NULL REFERENCES dw.dim_customer (customer_sk),
    product_key varchar(16) NOT NULL REFERENCES dw.dim_product (product_key),
    status varchar(16) NOT NULL ENCODE bytedict,
    quantity integer NOT NULL ENCODE az64,
    unit_price decimal(12, 2) NOT NULL ENCODE az64,
    revenue decimal(14, 2) NOT NULL ENCODE az64,
    PRIMARY KEY (order_id, line_number)
)
DISTSTYLE KEY
DISTKEY (customer_sk)
COMPOUND SORTKEY (date_key, product_key);

CREATE TABLE dw.stg_order_lines (LIKE dw.fact_sales);

COPY dw.stg_order_lines
FROM 's3://retailflow-ACCOUNT_ID-analytics/gold/star/fact_sales/data/'
IAM_ROLE 'arn:aws:iam::ACCOUNT_ID:role/retailflow-redshift-role'
FORMAT AS PARQUET;

MERGE INTO dw.fact_sales
USING dw.stg_order_lines s
ON dw.fact_sales.order_id = s.order_id AND dw.fact_sales.line_number = s.line_number
WHEN MATCHED THEN UPDATE SET status = s.status
WHEN NOT MATCHED THEN INSERT VALUES (s.order_id, s.line_number, s.date_key, s.order_ts, s.customer_sk,
                                     s.product_key, s.status, s.quantity, s.unit_price, s.revenue);

CREATE EXTERNAL SCHEMA IF NOT EXISTS lake
FROM DATA CATALOG
DATABASE 'retailflow_curated'
IAM_ROLE 'arn:aws:iam::ACCOUNT_ID:role/retailflow-redshift-role';

SELECT d.full_date, count(*) AS raw_clicks
FROM lake.clickstream c
JOIN dw.dim_date d ON d.full_date = c.event_date
WHERE c.event_date >= '2026-11-01'
GROUP BY d.full_date;

CREATE MATERIALIZED VIEW dw.mv_daily_sales
AUTO REFRESH YES
AS
SELECT f.date_key, p.category, count(DISTINCT f.order_id) AS orders, sum(f.revenue) AS revenue
FROM dw.fact_sales f
JOIN dw.dim_product p ON p.product_key = f.product_key
WHERE f.status IN ('SHIPPED', 'DELIVERED')
GROUP BY f.date_key, p.category;

CREATE OR REPLACE PROCEDURE dw.sp_refresh_sales()
AS $$
BEGIN
    REFRESH MATERIALIZED VIEW dw.mv_daily_sales;
    ANALYZE dw.fact_sales;
END;
$$ LANGUAGE plpgsql;

UNLOAD ('SELECT * FROM dw.mv_daily_sales')
TO 's3://retailflow-ACCOUNT_ID-analytics/exports/daily_sales/'
IAM_ROLE 'arn:aws:iam::ACCOUNT_ID:role/retailflow-redshift-role'
FORMAT AS PARQUET
PARTITION BY (category);

VACUUM SORT ONLY dw.fact_sales;
ANALYZE dw.fact_sales;

CREATE DATASHARE retailflow_sales_share;
ALTER DATASHARE retailflow_sales_share ADD SCHEMA dw;
ALTER DATASHARE retailflow_sales_share ADD TABLE dw.fact_sales;
