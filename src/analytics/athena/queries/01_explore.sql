SELECT count(*) as count FROM "retailflow_raw"."clickstream"; -- 91350
SELECT count(*) as count FROM "retailflow_raw"."customers"; -- 5051
SELECT count(*) as count FROM "retailflow_raw"."order_items"; -- 143896
SELECT count(*) as count FROM "retailflow_raw"."orders"; -- 48480
SELECT count(*) as count FROM "retailflow_raw"."products"; -- 500


SELECT order_id FROM "retailflow_raw"."orders" group by order_id having count(*) > 1; -- 480

select * from (SELECT try_cast(order_ts as timestamp) order_ts FROM "retailflow_raw"."orders") a where order_ts is null; -- 243

SELECT device.type FROM "retailflow_raw"."clickstream";

-- Clickstream: why does count(*) differ from the manifest? (hint: malformed JSON lines)

-- Malformed Jsons are ignored

SELECT * FROM "retailflow_raw"."orders"; -- Time in queue: 48 ms. Run time: 775 ms. Data scanned: 3.97 MB

SELECT * FROM "retailflow_raw"."orders" WHERE order_date = '2026-11-20'; -- Time in queue: 59 ms. Run time: 487 ms. Data scanned: 135.37 KB