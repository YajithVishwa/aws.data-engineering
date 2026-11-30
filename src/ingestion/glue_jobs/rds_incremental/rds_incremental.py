from awsglue.context import GlueContext
from awsglue.utils import getResolvedOptions
from pyspark.context import SparkContext
from awsglue.dynamicframe import DynamicFrame
from awsglue.job import Job
import sys
import pyspark.sql.functions as F


args = getResolvedOptions(sys.argv, ["JOB_NAME", "RAW_BUCKET"])
sc = SparkContext()
glueContext = GlueContext(sc)
job = Job(glueContext)
job.init(args["JOB_NAME"], args)
spark = glueContext.spark_session

orders_dynamic_frame = glueContext.create_dynamic_frame.from_options(
    connection_type="postgresql",
    connection_options={
        "useConnectionProperties": "true",
        "connectionName": "retailflow-shop-jdbc",
        "dbtable": "shop.orders",
        "hashfield": "order_id",
        "hashpartitions": "8",
        "jobBookmarkKeys": ["updated_at", "order_id"],
        "jobBookmarkKeysSortOrder": "asc"
    },
    transformation_ctx="src_orders"
)

orders_df = orders_dynamic_frame.toDF()

orders_df = orders_df.withColumn('ingest_date', F.current_date()).withColumn('status', F.upper(F.col('status')))

raw_bucket = args["RAW_BUCKET"]
RAW_DB = "retailflow_raw"

sink = glueContext.getSink(
    connection_type="s3",
    path=f"s3://{raw_bucket}/rds/orders/",
    enableUpdateCatalog=True,
    updateBehavior="UPDATE_IN_DATABASE",
    partitionKeys=['ingest_date'],
    compression="snappy",
    transformation_ctx="orders_sink",
)
sink.setCatalogInfo(catalogDatabase=RAW_DB, catalogTableName='rds_orders')
sink.setFormat("glueparquet")
sink.writeFrame(DynamicFrame.fromDF(orders_df, glueContext, "tgt_orders_frame"))

job.commit()