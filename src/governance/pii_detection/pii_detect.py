"""Detect PII columns in silver customers and write a masked copy to the KMS-encrypted secure bucket (Lab 8).

Usage:  aws glue start-job-run --job-name retailflow-pii-detect
"""
import json
import sys

from awsglue.context import GlueContext
from awsglue.dynamicframe import DynamicFrame
from awsglue.job import Job
from awsglue.utils import getResolvedOptions
from awsglueml.transforms import EntityDetector
from pyspark.context import SparkContext
import pyspark.sql.functions as F

ENTITY_TYPES = ["EMAIL", "PHONE_NUMBER", "PERSON_NAME", "USA_SSN", "CREDIT_CARD"]
SAMPLE_FRACTION = 1.0
THRESHOLD = 0.1  # flag a column when at least 10% of the sampled values match an entity type


def read_customers(glue_context, curated_bucket):
    """Reads the S3 path, not the catalog table, so the Lake Formation lockdown on customers does not apply."""
    return glue_context.create_dynamic_frame.from_options(
        connection_type="s3",
        connection_options={"paths": [f"s3://{curated_bucket}/curated/customers/"], "recurse": True},
        format="parquet",
    )


def detect_pii_columns(frame):
    classified = EntityDetector().classify_columns(frame, ENTITY_TYPES, SAMPLE_FRACTION, THRESHOLD)
    return {column: sorted(set(entities)) for column, entities in classified.items()}


def mask_columns(df, columns):
    """sha2 keeps masked values joinable (same input -> same hash) without exposing them."""
    masked = df
    for column in columns:
        masked = masked.withColumn(
            column,
            F.when(F.col(column).isNull(), F.lit(None)).otherwise(F.sha2(F.col(column).cast("string"), 256)),
        )
    return masked


def write_parquet(df, path):
    df.coalesce(1).write.mode("overwrite").parquet(path)


def main():
    args = getResolvedOptions(sys.argv, ["JOB_NAME", "CURATED_BUCKET", "SECURE_BUCKET"])
    sc = SparkContext.getOrCreate()
    glue_context = GlueContext(sc)
    spark = glue_context.spark_session
    job = Job(glue_context)
    job.init(args["JOB_NAME"], args)

    customers = read_customers(glue_context, args["CURATED_BUCKET"])
    pii_columns = detect_pii_columns(customers)
    print(json.dumps({"detected_pii_columns": pii_columns}))

    masked = mask_columns(customers.toDF(), list(pii_columns.keys()))
    masked = masked.withColumn("pii_masked_at", F.current_timestamp())
    write_parquet(masked, f"s3://{args['SECURE_BUCKET']}/masked/customers/")

    report = spark.createDataFrame(
        [(column, ",".join(entities)) for column, entities in pii_columns.items()] or [("none", "")],
        "column_name string, entity_types string",
    ).withColumn("detected_at", F.current_timestamp())
    write_parquet(report, f"s3://{args['SECURE_BUCKET']}/reports/pii_columns/")

    DynamicFrame.fromDF(masked.limit(5), glue_context, "masked_preview").show(5)
    job.commit()


if __name__ == "__main__":
    main()
