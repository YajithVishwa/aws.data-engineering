CREATE OR REPLACE PROCEDURE dw.sp_load_dim_date(p_from date, p_to date)
LANGUAGE plpgsql AS $$
DECLARE v_rows bigint;
BEGIN
    INSERT INTO dw.dim_date
    SELECT to_char(d, 'YYYYMMDD')::int, d::date,
           extract(year FROM d), extract(quarter FROM d), extract(month FROM d),
           trim(to_char(d, 'Month')), extract(day FROM d), extract(isodow FROM d),
           trim(to_char(d, 'Day')), extract(isodow FROM d) IN (6, 7)
    FROM generate_series(p_from, p_to, interval '1 day') AS d
    ON CONFLICT (date_key) DO NOTHING;
    GET DIAGNOSTICS v_rows = ROW_COUNT;
    INSERT INTO dw.load_audit (step, rows_affected) VALUES ('dim_date', v_rows);
END;
$$;

CREATE OR REPLACE PROCEDURE dw.sp_load_dim_product()
LANGUAGE plpgsql AS $$
DECLARE v_rows bigint;
BEGIN
    MERGE INTO dw.dim_product t
    USING (
        SELECT DISTINCT ON (product_id)
               product_id AS product_key,
               product_name,
               coalesce(nullif(trim(category), ''), 'unknown') AS category,
               CASE WHEN price ~ '^-?\d+(\.\d+)?$' AND price::numeric > 0 THEN price::numeric(12, 2) END AS price,
               supplier,
               lower(trim(is_active)) IN ('true', '1') AS is_active
        FROM stg.products
        ORDER BY product_id
    ) s
    ON t.product_key = s.product_key
    WHEN MATCHED AND (t.price IS DISTINCT FROM s.price OR t.category <> s.category OR t.is_active IS DISTINCT FROM s.is_active) THEN
        UPDATE SET product_name = s.product_name, category = s.category, price = s.price,
                   supplier = s.supplier, is_active = s.is_active, updated_at = now()
    WHEN NOT MATCHED THEN
        INSERT (product_key, product_name, category, price, supplier, is_active)
        VALUES (s.product_key, s.product_name, s.category, s.price, s.supplier, s.is_active);
    GET DIAGNOSTICS v_rows = ROW_COUNT;
    INSERT INTO dw.load_audit (step, rows_affected) VALUES ('dim_product', v_rows);
END;
$$;

CREATE OR REPLACE PROCEDURE dw.sp_scd2_dim_customer()
LANGUAGE plpgsql AS $$
DECLARE v_expired bigint; v_inserted bigint;
BEGIN
    CREATE TEMP TABLE src_customer ON COMMIT DROP AS
    SELECT DISTINCT ON (customer_id)
           customer_id,
           initcap(nullif(trim(city), '')) AS city,
           lower(nullif(trim(loyalty_tier), '')) AS loyalty_tier,
           CASE WHEN signup_date ~ '^\d{4}-\d{2}-\d{2}$' THEN signup_date::date END AS signup_date
    FROM stg.customers
    WHERE customer_id IS NOT NULL AND customer_id <> 'customer_id'
    ORDER BY customer_id;

    UPDATE dw.dim_customer t
    SET valid_to = now(), is_current = false
    FROM src_customer s
    WHERE t.customer_id = s.customer_id
      AND t.is_current
      AND (t.city IS DISTINCT FROM s.city OR t.loyalty_tier IS DISTINCT FROM s.loyalty_tier);
    GET DIAGNOSTICS v_expired = ROW_COUNT;

    INSERT INTO dw.dim_customer (customer_id, city, loyalty_tier, signup_date, valid_from)
    SELECT s.customer_id, s.city, s.loyalty_tier, s.signup_date,
           coalesce((SELECT max(h.valid_to) FROM dw.dim_customer h WHERE h.customer_id = s.customer_id), '1900-01-01')
    FROM src_customer s
    WHERE NOT EXISTS (SELECT 1 FROM dw.dim_customer c WHERE c.customer_id = s.customer_id AND c.is_current);
    GET DIAGNOSTICS v_inserted = ROW_COUNT;

    INSERT INTO dw.load_audit (step, rows_affected) VALUES ('dim_customer_expired', v_expired), ('dim_customer_inserted', v_inserted);
END;
$$;

CREATE OR REPLACE PROCEDURE dw.sp_load_fact_sales()
LANGUAGE plpgsql AS $$
DECLARE v_rows bigint;
BEGIN
    MERGE INTO dw.fact_sales t
    USING (
        WITH orders AS (
            SELECT DISTINCT ON (order_id)
                   order_id, customer_id, order_ts::timestamp AS order_ts, upper(trim(status)) AS status
            FROM stg.orders
            WHERE order_ts ~ '^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$'
            ORDER BY order_id, updated_at DESC
        ),
        items AS (
            SELECT DISTINCT ON (order_id, line_number::int)
                   order_id, line_number::int AS line_number, product_id,
                   quantity::int AS quantity, unit_price::numeric(12, 2) AS unit_price
            FROM stg.order_items
            WHERE quantity ~ '^\d+$' AND quantity::int > 0 AND unit_price ~ '^\d+(\.\d+)?$'
            ORDER BY order_id, line_number::int
        )
        SELECT o.order_id, i.line_number, to_char(o.order_ts, 'YYYYMMDD')::int AS date_key, o.order_ts,
               coalesce(c.customer_sk, -1) AS customer_sk, i.product_id AS product_key, o.status,
               i.quantity, i.unit_price, (i.quantity * i.unit_price)::numeric(14, 2) AS revenue
        FROM orders o
        JOIN items i ON i.order_id = o.order_id
        LEFT JOIN dw.dim_customer c
               ON c.customer_id = o.customer_id AND o.order_ts >= c.valid_from AND o.order_ts < c.valid_to
    ) s
    ON t.order_id = s.order_id AND t.line_number = s.line_number
    WHEN MATCHED AND t.status <> s.status THEN UPDATE SET status = s.status
    WHEN NOT MATCHED THEN
        INSERT (order_id, line_number, date_key, order_ts, customer_sk, product_key, status, quantity, unit_price, revenue)
        VALUES (s.order_id, s.line_number, s.date_key, s.order_ts, s.customer_sk, s.product_key, s.status, s.quantity, s.unit_price, s.revenue);
    GET DIAGNOSTICS v_rows = ROW_COUNT;
    INSERT INTO dw.load_audit (step, rows_affected) VALUES ('fact_sales', v_rows);
END;
$$;

CREATE OR REPLACE PROCEDURE dw.sp_run_all()
LANGUAGE plpgsql AS $$
BEGIN
    CALL dw.sp_load_dim_date('2026-01-01', '2027-12-31');
    CALL dw.sp_load_dim_product();
    CALL dw.sp_scd2_dim_customer();
    CALL dw.sp_load_fact_sales();
    REFRESH MATERIALIZED VIEW dw.mv_daily_sales;
END;
$$;
