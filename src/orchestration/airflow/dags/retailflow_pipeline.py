"""Airflow version of the retailflow-pipeline state machine (Lab 7).

MWAA is blocked on the Free plan, so this runs in local Airflow and calls the real Glue jobs.
Usage:  .\\scripts\\setup\\run-airflow-local.ps1
"""
import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.providers.amazon.aws.operators.glue import (
    GlueDataQualityRuleSetEvaluationRunOperator,
    GlueJobOperator,
)
from airflow.providers.amazon.aws.operators.glue_crawler import GlueCrawlerOperator
from airflow.providers.amazon.aws.operators.sns import SnsPublishOperator
from airflow.utils.trigger_rule import TriggerRule

REGION = os.environ.get("AWS_DEFAULT_REGION", "ap-southeast-2")
ETL_ROLE_ARN = os.environ.get("GLUE_ETL_ROLE_ARN", "")
ALERTS_TOPIC_ARN = os.environ.get("ALERTS_TOPIC_ARN", "")

default_args = {
    "owner": "retailflow",
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
    "aws_conn_id": "aws_default",
    "region_name": REGION,
}

with DAG(
    dag_id="retailflow_pipeline",
    start_date=datetime(2026, 11, 1),
    schedule="0 2 * * *",
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["retailflow", "mwaa-equivalent"],
) as dag:
    crawl_raw = GlueCrawlerOperator(
        task_id="crawl_raw",
        config={"Name": "retailflow-raw-crawler"},
        wait_for_completion=True,
    )

    bronze_to_silver = GlueJobOperator(
        task_id="bronze_to_silver",
        job_name="retailflow-bronze-to-silver",
        wait_for_completion=True,
        verbose=False,
    )

    silver_quality_gate = GlueDataQualityRuleSetEvaluationRunOperator(
        task_id="silver_quality_gate",
        datasource={"GlueTable": {"DatabaseName": "retailflow_curated", "TableName": "orders"}},
        role=ETL_ROLE_ARN,
        rule_set_names=["retailflow-silver-orders-dq"],
        number_of_workers=2,
        wait_for_completion=True,
        show_results=True,
        verify_result_status=True,
    )

    silver_to_gold = GlueJobOperator(
        task_id="silver_to_gold",
        job_name="retailflow-silver-to-gold",
        wait_for_completion=True,
        verbose=False,
    )

    notify_success = SnsPublishOperator(
        task_id="notify_success",
        target_arn=ALERTS_TOPIC_ARN,
        subject="RetailFlow pipeline succeeded (Airflow)",
        message="DAG run {{ run_id }} succeeded for {{ ds }}.",
        retries=0,
    )

    # ONE_FAILED: runs as soon as any upstream task fails, like the state machine's Catch.
    notify_failure = SnsPublishOperator(
        task_id="notify_failure",
        target_arn=ALERTS_TOPIC_ARN,
        subject="RetailFlow pipeline FAILED (Airflow)",
        message="DAG run {{ run_id }} failed for {{ ds }}. Check the Airflow UI.",
        trigger_rule=TriggerRule.ONE_FAILED,
        retries=0,
    )

    crawl_raw >> bronze_to_silver >> silver_quality_gate >> silver_to_gold >> notify_success
    [crawl_raw, bronze_to_silver, silver_quality_gate, silver_to_gold] >> notify_failure
