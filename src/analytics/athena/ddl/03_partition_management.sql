SELECT count(*) FROM retailflow_raw.orders WHERE order_date = '2026-11-21'; -- 0

MSCK REPAIR TABLE retailflow_raw.orders;

SELECT count(*) FROM retailflow_raw.orders WHERE order_date = '2026-11-21'; -- 1616


ALTER TABLE retailflow_raw.orders DROP IF EXISTS PARTITION (order_date = '2026-11-21');

SELECT count(*) FROM retailflow_raw.orders WHERE order_date = '2026-11-21'; -- 0

ALTER TABLE retailflow_raw.orders ADD PARTITION (order_date = '2026-11-21');

SELECT count(*) FROM retailflow_raw.orders WHERE order_date = '2026-11-21'; -- 1616