"""Structured Streaming over the sample clickstream: 15-minute windows with a 30-minute watermark.

Usage (Glue image):
  docker compose -f local/docker-compose.yml --profile spark run --rm glue-spark "spark-submit src/streaming/spark/clickstream_windows.py 15 30"
"""
import sys

from pyspark.sql import SparkSession
import pyspark.sql.functions as F
import pyspark.sql.types as T

SOURCE = "data/sample/clickstream"
OUTPUT = "local/output/clickstream_windows"
CHECKPOINT = "local/output/checkpoints/clickstream_windows"

SCHEMA = T.StructType(
    [
        T.StructField("event_id", T.StringType()),
        T.StructField("session_id", T.StringType()),
        T.StructField("customer_id", T.StringType()),
        T.StructField("event_type", T.StringType()),
        T.StructField("product_id", T.StringType()),
        T.StructField("event_ts", T.StringType()),
    ]
)


def build(spark, window_minutes, watermark_minutes):
    events = spark.readStream.schema(SCHEMA).option("maxFilesPerTrigger", 1).option("mode", "PERMISSIVE").json(SOURCE)

    parsed = events.withColumn("event_time", F.to_timestamp("event_ts", "yyyy-MM-dd'T'HH:mm:ss.SSSX")).filter(
        F.col("event_id").isNotNull() & F.col("event_time").isNotNull()
    )

    return (
        # Events later than the watermark are dropped; a window is emitted once the watermark passes its end.
        parsed.withWatermark("event_time", f"{watermark_minutes} minutes")
        .dropDuplicates(["event_id", "event_time"])
        .groupBy(F.window("event_time", f"{window_minutes} minutes"), "event_type")
        .agg(F.count("*").alias("events"), F.approx_count_distinct("session_id").alias("sessions"))
        .select(
            F.col("window.start").alias("window_start"),
            F.col("window.end").alias("window_end"),
            "event_type",
            "events",
            "sessions",
        )
    )


def write_batch(df, batch_id):
    rows = df.count()
    df.write.mode("append").parquet(OUTPUT)
    print(f"batch {batch_id}: {rows} finalized window rows")


def main():
    window_minutes = int(sys.argv[1]) if len(sys.argv) > 1 else 15
    watermark_minutes = int(sys.argv[2]) if len(sys.argv) > 2 else 30

    spark = (
        SparkSession.builder.master("local[2]")
        .appName("retailflow-clickstream-windows")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "4")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    query = (
        build(spark, window_minutes, watermark_minutes)
        .writeStream.outputMode("append")
        .foreachBatch(write_batch)
        .option("checkpointLocation", CHECKPOINT)
        .trigger(availableNow=True)  # process what is there, then stop
        .start()
    )
    query.awaitTermination()

    result = spark.read.parquet(OUTPUT)
    print(f"total window rows={result.count()}")
    result.orderBy("window_start", "event_type").show(12, truncate=False)
    spark.stop()


if __name__ == "__main__":
    main()
