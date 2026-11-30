-- Simulates source changes for 25 customers; v_customer_source picks up the latest override.
INSERT INTO retailflow_gold.customer_overrides
SELECT customer_id,
       CASE WHEN city = 'Sydney' THEN 'Melbourne' ELSE 'Sydney' END AS city,
       CASE loyalty_tier WHEN 'bronze' THEN 'silver' WHEN 'silver' THEN 'gold' ELSE 'platinum' END AS loyalty_tier,
       localtimestamp AS changed_at
FROM retailflow_gold.v_customer_source
ORDER BY customer_id
LIMIT 25;

SELECT count(*) AS overrides FROM retailflow_gold.customer_overrides
