CREATE MATERIALIZED VIEW IF NOT EXISTS dw.mv_daily_sales AS
SELECT d.full_date,
       p.category,
       count(DISTINCT f.order_id) AS orders,
       sum(f.quantity) AS units,
       sum(f.revenue) AS revenue
FROM dw.fact_sales f
JOIN dw.dim_date d ON d.date_key = f.date_key
LEFT JOIN dw.dim_product p ON p.product_key = f.product_key
WHERE f.status IN ('SHIPPED', 'DELIVERED')
GROUP BY d.full_date, p.category
WITH NO DATA;

CREATE OR REPLACE VIEW dw.v_revenue_by_tier_at_order AS
SELECT c.loyalty_tier, sum(f.revenue) AS revenue, count(DISTINCT f.order_id) AS orders
FROM dw.fact_sales f
JOIN dw.dim_customer c ON c.customer_sk = f.customer_sk
WHERE f.status IN ('SHIPPED', 'DELIVERED')
GROUP BY c.loyalty_tier;
