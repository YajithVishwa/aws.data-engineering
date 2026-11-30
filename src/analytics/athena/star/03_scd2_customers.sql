-- SCD Type 2, two steps:
-- 1. close the current row of every customer whose city or tier changed
MERGE INTO retailflow_gold.dim_customer t
USING retailflow_gold.v_customer_source s
ON t.customer_id = s.customer_id AND t.is_current = true
WHEN MATCHED AND (coalesce(t.city, '') <> coalesce(s.city, '')
               OR coalesce(t.loyalty_tier, '') <> coalesce(s.loyalty_tier, '')) THEN UPDATE
    SET valid_to = localtimestamp, is_current = false;

-- 2. insert a new current row for changed and brand-new customers
INSERT INTO retailflow_gold.dim_customer
SELECT cast(uuid() AS varchar) AS customer_sk,
       s.customer_id,
       s.city,
       s.loyalty_tier,
       s.signup_date,
       coalesce(h.last_valid_to, timestamp '1900-01-01 00:00:00') AS valid_from,
       timestamp '9999-12-31 00:00:00' AS valid_to,
       true AS is_current
FROM retailflow_gold.v_customer_source s
LEFT JOIN retailflow_gold.dim_customer c
       ON c.customer_id = s.customer_id AND c.is_current = true
LEFT JOIN (
    SELECT customer_id, max(valid_to) AS last_valid_to
    FROM retailflow_gold.dim_customer
    GROUP BY customer_id
) h ON h.customer_id = s.customer_id
WHERE c.customer_id IS NULL;

SELECT count(*) AS versions,
       count_if(is_current) AS current_rows,
       count(DISTINCT customer_id) AS customers,
       count_if(NOT is_current) AS expired_rows
FROM retailflow_gold.dim_customer
