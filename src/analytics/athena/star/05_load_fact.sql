-- Fact grain: one row per order line. customer_sk is the dim_customer version valid at order time.
MERGE INTO retailflow_gold.fact_sales t
USING (
    WITH orders AS (
        SELECT order_id, customer_id, order_ts, status
        FROM (
            SELECT o.*, row_number() OVER (PARTITION BY o.order_id ORDER BY o.updated_at DESC) AS rn
            FROM retailflow_curated.orders o
        )
        WHERE rn = 1
    ),
    items AS (
        SELECT DISTINCT order_id, cast(line_number AS int) AS line_number, product_id,
               cast(quantity AS int) AS quantity, cast(unit_price AS decimal(12, 2)) AS unit_price
        FROM retailflow_curated.order_items
    )
    SELECT o.order_id,
           i.line_number,
           cast(date_format(o.order_ts, '%Y%m%d') AS int) AS date_key,
           cast(o.order_ts AS timestamp(6)) AS order_ts,
           coalesce(c.customer_sk, 'UNKNOWN') AS customer_sk,
           i.product_id AS product_key,
           o.status,
           i.quantity,
           i.unit_price,
           cast(i.quantity * i.unit_price AS decimal(14, 2)) AS revenue
    FROM orders o
    JOIN items i ON i.order_id = o.order_id
    LEFT JOIN retailflow_gold.dim_customer c
           ON c.customer_id = o.customer_id
          AND o.order_ts >= c.valid_from
          AND o.order_ts < c.valid_to
) s
ON t.order_id = s.order_id AND t.line_number = s.line_number
WHEN MATCHED AND t.status <> s.status THEN UPDATE SET status = s.status
WHEN NOT MATCHED THEN INSERT
    (order_id, line_number, date_key, order_ts, customer_sk, product_key, status, quantity, unit_price, revenue)
VALUES
    (s.order_id, s.line_number, s.date_key, s.order_ts, s.customer_sk, s.product_key, s.status, s.quantity, s.unit_price, s.revenue);

SELECT count(*) AS fact_rows,
       count_if(customer_sk = 'UNKNOWN') AS unknown_customer_rows,
       sum(revenue) AS revenue
FROM retailflow_gold.fact_sales
