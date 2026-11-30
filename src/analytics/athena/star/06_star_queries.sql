SELECT d.year, d.month_name, p.category, sum(f.revenue) AS revenue, count(DISTINCT f.order_id) AS orders
FROM retailflow_gold.fact_sales f
JOIN retailflow_gold.dim_date d ON d.date_key = f.date_key
LEFT JOIN retailflow_gold.dim_product p ON p.product_key = f.product_key
WHERE f.status IN ('SHIPPED', 'DELIVERED')
GROUP BY d.year, d.month, d.month_name, p.category
ORDER BY d.year, d.month, revenue DESC;

SELECT c.loyalty_tier AS tier_at_order_time, sum(f.revenue) AS revenue, count(DISTINCT f.order_id) AS orders
FROM retailflow_gold.fact_sales f
JOIN retailflow_gold.dim_customer c ON c.customer_sk = f.customer_sk
WHERE f.status IN ('SHIPPED', 'DELIVERED')
GROUP BY c.loyalty_tier
ORDER BY revenue DESC;

SELECT customer_id, city, loyalty_tier, valid_from, valid_to, is_current
FROM retailflow_gold.dim_customer
WHERE customer_id IN (SELECT customer_id FROM retailflow_gold.customer_overrides)
ORDER BY customer_id, valid_from
LIMIT 10;

SELECT d.day_name, d.is_weekend, sum(f.revenue) AS revenue
FROM retailflow_gold.fact_sales f
JOIN retailflow_gold.dim_date d ON d.date_key = f.date_key
GROUP BY d.day_name, d.day_of_week, d.is_weekend
ORDER BY d.day_of_week;

SELECT snapshot_id, committed_at, operation
FROM "retailflow_gold"."dim_customer$snapshots"
ORDER BY committed_at;

OPTIMIZE retailflow_gold.fact_sales REWRITE DATA USING BIN_PACK;

OPTIMIZE retailflow_gold.dim_customer REWRITE DATA USING BIN_PACK
