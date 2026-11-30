"""Silver -> Gold: builds daily_sales, customer_ltv and product_funnel.

Gold is a full rebuild every run (aggregates need ALL of silver), so the job runs with
bookmarks disabled and the reads below carry no transformation_ctx.
"""
import sys

from awsglue.context import GlueContext
from awsglue.dynamicframe import DynamicFrame
from awsglue.job import Job
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
import pyspark.sql.functions as F
import pyspark.sql.types as T

SILVER_DB = "retailflow_curated"
GOLD_DB = "retailflow_gold"
REVENUE_STATUSES = ["SHIPPED", "DELIVERED"]
MONEY = T.DecimalType(14, 2)


def read_silver(glue_context, table):
    """Full read of a silver table (no transformation_ctx -> not tracked by bookmarks)."""
    return glue_context.create_dynamic_frame.from_catalog(
        database=SILVER_DB, table_name=table
    ).toDF()


def write_gold(glue_context, analytics_bucket, df, table):
    """Overwrite s3://<analytics>/gold/<table>/ and update the catalog table."""
    s3_path = f"s3://{analytics_bucket}/gold/{table}/"

    # Full overwrite: remove the previous run's files first (the sink itself only appends).
    glue_context.purge_s3_path(s3_path, {"retentionPeriod": 0})

    sink = glue_context.getSink(
        connection_type="s3",
        path=s3_path,
        enableUpdateCatalog=True,
        updateBehavior="UPDATE_IN_DATABASE",
        partitionKeys=[],
        compression="snappy",
    )
    sink.setCatalogInfo(catalogDatabase=GOLD_DB, catalogTableName=table)
    sink.setFormat("glueparquet")
    # Gold tables are tiny: one file each avoids the small-files problem.
    sink.writeFrame(DynamicFrame.fromDF(df.coalesce(1), glue_context, f"{table}_frame"))


def build_daily_sales(orders_df, order_items_df, products_df):
    line_amount = F.col("oi.quantity") * F.col("oi.unit_price")
    return (
        orders_df.alias("o")
        .filter(F.col("o.status").isin(REVENUE_STATUSES))
        .join(order_items_df.alias("oi"), F.col("o.order_id") == F.col("oi.order_id"), "inner")
        .join(products_df.alias("p"), F.col("oi.product_id") == F.col("p.product_id"), "left")
        .groupBy(
            F.col("o.order_date").alias("order_date"),
            F.coalesce(F.col("p.category"), F.lit("unknown")).alias("category"),
        )
        .agg(
            F.count_distinct("o.order_id").alias("orders"),
            F.sum("oi.quantity").alias("units"),
            F.sum(line_amount).alias("revenue"),
        )
        .withColumn("avg_order_value", (F.col("revenue") / F.col("orders")).cast(MONEY))
        .withColumn("revenue", F.col("revenue").cast(MONEY))
    )


def build_customer_ltv(customers_df, orders_df):
    # Status filter lives in the JOIN condition, so customers without qualifying orders are kept.
    join_condition = (F.col("c.customer_id") == F.col("o.customer_id")) & F.col("o.status").isin(
        REVENUE_STATUSES
    )
    return (
        customers_df.alias("c")
        .join(orders_df.alias("o"), join_condition, "left")
        .groupBy("c.customer_id", "c.loyalty_tier", "c.city")
        .agg(
            F.min("o.order_date").alias("first_order_date"),
            F.max("o.order_date").alias("last_order_date"),
            F.count_distinct("o.order_id").alias("order_count"),
            F.coalesce(F.sum("o.order_total"), F.lit(0)).cast(MONEY).alias("lifetime_revenue"),
        )
    )


def build_product_funnel(products_df, clickstream_df):
    event_df = (
        clickstream_df
        .filter(F.col("event_type").isin("product_view", "add_to_cart", "purchase"))
        .groupBy("product_id")
        .agg(
            F.sum(F.when(F.col("event_type") == "product_view", 1).otherwise(0)).alias("product_views"),
            F.sum(F.when(F.col("event_type") == "add_to_cart", 1).otherwise(0)).alias("add_to_carts"),
            F.sum(F.when(F.col("event_type") == "purchase", 1).otherwise(0)).alias("purchases"),
        )
    )

    views = F.coalesce(F.col("e.product_views"), F.lit(0))
    carts = F.coalesce(F.col("e.add_to_carts"), F.lit(0))
    purchases = F.coalesce(F.col("e.purchases"), F.lit(0))

    return (
        products_df.alias("p")
        .join(event_df.alias("e"), "product_id", "left")
        .select(
            "product_id",
            F.col("p.category"),
            views.alias("product_views"),
            carts.alias("add_to_carts"),
            purchases.alias("purchases"),
            F.when(views > 0, F.round(purchases.cast("double") / views, 4))
             .alias("view_to_purchase_rate"),
        )
    )


def main():
    args = getResolvedOptions(sys.argv, ["JOB_NAME", "ANALYTICS_BUCKET"])
    glue_context = GlueContext(SparkContext())
    job = Job(glue_context)
    job.init(args["JOB_NAME"], args)
    analytics_bucket = args["ANALYTICS_BUCKET"]

    orders_df = read_silver(glue_context, "orders")
    order_items_df = read_silver(glue_context, "order_items")
    products_df = read_silver(glue_context, "products")
    customers_df = read_silver(glue_context, "customers")
    clickstream_df = read_silver(glue_context, "clickstream")

    gold_tables = {
        "daily_sales": build_daily_sales(orders_df, order_items_df, products_df),
        "customer_ltv": build_customer_ltv(customers_df, orders_df),
        "product_funnel": build_product_funnel(products_df, clickstream_df),
    }
    for table, df in gold_tables.items():
        write_gold(glue_context, analytics_bucket, df, table)
        print(f"Wrote gold table {GOLD_DB}.{table}")

    job.commit()


if __name__ == "__main__":
    main()
