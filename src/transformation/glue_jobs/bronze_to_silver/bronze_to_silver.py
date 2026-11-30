import sys

from awsglue.context import GlueContext
from awsglue.dynamicframe import DynamicFrame
from awsglue.job import Job
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext

from cleaning import (
    clean_clickstream, clean_customers, clean_order_items, clean_orders, clean_products,
    dedupe_clickstream, dedupe_customers, dedupe_order_items, dedupe_orders,
)

RAW_DB = "retailflow_raw"
SILVER_DB = "retailflow_curated"


def read_bookmarked(glue_context, table):
    """Catalog read WITH a transformation_ctx, so the job bookmark only returns new files."""
    return glue_context.create_dynamic_frame.from_catalog(
        database=RAW_DB, table_name=table, transformation_ctx=f"{table}_datasource"
    ).toDF()


def write_silver(glue_context, df, table, curated_bucket, partition_keys=None):
    """Snappy Parquet + create/update the catalog table from the job (no crawler)."""
    sink = glue_context.getSink(
        connection_type="s3",
        path=f"s3://{curated_bucket}/curated/{table}/",
        enableUpdateCatalog=True,
        updateBehavior="UPDATE_IN_DATABASE",
        partitionKeys=partition_keys or [],
        compression="snappy",
        transformation_ctx=f"{table}_sink",
    )
    sink.setCatalogInfo(catalogDatabase=SILVER_DB, catalogTableName=table)
    sink.setFormat("glueparquet")
    sink.writeFrame(DynamicFrame.fromDF(df, glue_context, f"{table}_frame"))


def reconcile(dataset, raw, deduped, good, quarantine):
    """raw = silver + quarantine + duplicates removed. Each term is measured, not derived."""
    n_raw, n_dedup, n_good, n_q = raw.count(), deduped.count(), good.count(), quarantine.count()
    dups = n_raw - n_dedup
    ok = n_raw == n_good + n_q + dups
    print(f"RECONCILE {dataset:<12} raw={n_raw} silver={n_good} quarantine={n_q} "
          f"duplicates_removed={dups} -> {'OK' if ok else 'MISMATCH'}")
    if not ok:
        raise RuntimeError(f"{dataset}: {n_raw} raw rows != {n_good} + {n_q} + {dups}; rows were lost or doubled")


def main():
    args = getResolvedOptions(sys.argv, ["JOB_NAME", "RAW_BUCKET", "CURATED_BUCKET"])
    glue_context = GlueContext(SparkContext())
    spark = glue_context.spark_session
    job = Job(glue_context)
    job.init(args["JOB_NAME"], args)
    curated = args["CURATED_BUCKET"]

    # Full customer list for the orders lookup. NO transformation_ctx on purpose: on a bookmarked
    # re-run the bookmarked customers frame would be empty and every new order would be
    # quarantined as unknown_customer_id.
    customers_lookup = glue_context.create_dynamic_frame.from_catalog(
        database=RAW_DB, table_name="customers").toDF().select("customer_id")

    # Incremental datasets: (name, cleaner, dedupe, partition keys)
    incremental = [
        ("orders", lambda df: clean_orders(df, customers_lookup), dedupe_orders, ["order_date"]),
        ("order_items", clean_order_items, dedupe_order_items, ["order_date"]),
        ("customers", clean_customers, dedupe_customers, None),
        ("clickstream", clean_clickstream, dedupe_clickstream, ["event_date"]),
    ]
    for name, cleaner, dedupe, keys in incremental:
        raw = read_bookmarked(glue_context, name).cache()
        if raw.rdd.isEmpty():
            # Bookmarked re-run with no new files: an empty DynamicFrame has no columns,
            # so cleaning it would fail. Nothing new = nothing to do.
            print(f"RECONCILE {name:<12} raw=0 (no new files since last bookmark) -> SKIPPED")
            continue
        good, quarantine = cleaner(raw)
        reconcile(name, raw, dedupe(raw), good, quarantine)
        write_silver(glue_context, good, name, curated, keys)
        write_silver(glue_context, quarantine, f"quarantine_{name}", curated)
        raw.unpersist()

    # Products: small dimension, full snapshot every run.
    # Read with Spark's CSV reader, NOT retailflow_raw.products: that table uses LazySimpleSerDe,
    # which ignores quotes (191 suppliers contain commas -> shifted columns) and types is_active
    # as bigint (true/TRUE -> NULL). Not bookmarked, so overwrite instead of append.
    products = (spark.read
                .option("header", "true").option("quote", '"').option("escape", '"')
                .csv(f"s3://{args['RAW_BUCKET']}/products/")).cache()
    good, quarantine = clean_products(products)
    reconcile("products", products, products, good, quarantine)
    for table in ("products", "quarantine_products"):
        glue_context.purge_s3_path(f"s3://{curated}/curated/{table}/", {"retentionPeriod": 0})
    write_silver(glue_context, good, "products", curated)
    write_silver(glue_context, quarantine, "quarantine_products", curated)

    job.commit()
    print("bronze_to_silver completed")


if __name__ == "__main__":
    main()
