MERGE INTO retailflow_gold.dim_date t
USING (
    SELECT cast(date_format(d, '%Y%m%d') AS int) AS date_key,
           d AS full_date,
           year(d) AS year,
           quarter(d) AS quarter,
           month(d) AS month,
           date_format(d, '%M') AS month_name,
           day_of_month(d) AS day_of_month,
           day_of_week(d) AS day_of_week,
           date_format(d, '%W') AS day_name,
           day_of_week(d) IN (6, 7) AS is_weekend
    FROM unnest(sequence(date '2026-01-01', date '2027-12-31', interval '1' day)) AS s(d)
) s
ON t.date_key = s.date_key
WHEN NOT MATCHED THEN INSERT
    (date_key, full_date, year, quarter, month, month_name, day_of_month, day_of_week, day_name, is_weekend)
VALUES
    (s.date_key, s.full_date, s.year, s.quarter, s.month, s.month_name, s.day_of_month, s.day_of_week, s.day_name, s.is_weekend);

MERGE INTO retailflow_gold.dim_product t
USING (
    SELECT product_id AS product_key, product_name, category, cast(price AS decimal(12, 2)) AS price, supplier, is_active
    FROM (
        SELECT p.*, row_number() OVER (PARTITION BY p.product_id ORDER BY p.product_id) AS rn
        FROM retailflow_curated.products p
    )
    WHERE rn = 1
) s
ON t.product_key = s.product_key
WHEN MATCHED AND (t.price <> s.price OR t.category <> s.category OR t.is_active <> s.is_active) THEN UPDATE
    SET product_name = s.product_name, category = s.category, price = s.price,
        supplier = s.supplier, is_active = s.is_active, updated_at = localtimestamp
WHEN NOT MATCHED THEN INSERT
    (product_key, product_name, category, price, supplier, is_active, updated_at)
VALUES
    (s.product_key, s.product_name, s.category, s.price, s.supplier, s.is_active, localtimestamp)
