"""Health check for the whole platform: stacks, buckets, catalog, jobs, alerts and cost risks (Lab 11).

Usage:  .\\scripts\\utils\\verify-platform.ps1 [-SkipAthena]
"""
import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import boto3
from botocore.exceptions import ClientError

from src.common.project_env import load_env

# True = core stack, FAIL if missing. False = lab stack you may have torn down, WARN only.
STACKS = [
    ("00-guardrails", True),
    ("00-audit-trail", True),
    ("01-data-lake", True),
    ("02-catalog-athena", True),
    ("03-etl", True),
    ("04-databases", False),
    ("04-dynamodb", False),
    ("05-streaming", False),
    ("07-orchestration", False),
    ("08-security", False),
    ("09-monitoring", False),
    ("10-cicd", False),
]
BUCKETS = ["raw", "curated", "analytics", "athena-results", "scripts", "logs"]
GOLD_TABLES = ["daily_sales", "customer_ltv", "product_funnel"]
SILVER_TABLES = ["orders", "order_items", "customers", "products"]


class Report:
    def __init__(self):
        self.rows = []

    def add(self, area, name, ok, detail="", required=True):
        status = "PASS" if ok else ("FAIL" if required else "WARN")
        self.rows.append((status, area, name, detail))

    def print(self):
        width = max(len(r[2]) for r in self.rows) + 2
        for status, area, name, detail in self.rows:
            print(f"{status:<5} {area:<12} {name:<{width}} {detail}")
        counts = {s: sum(1 for r in self.rows if r[0] == s) for s in ("PASS", "WARN", "FAIL")}
        print(f"\n{counts['PASS']} passed, {counts['WARN']} warnings, {counts['FAIL']} failed")
        return counts["FAIL"]


def check_stacks(session, project, report):
    cfn = session.client("cloudformation")

    def describe(suffix):
        name = f"{project}-{suffix}"
        try:
            return name, cfn.describe_stacks(StackName=name)["Stacks"][0]["StackStatus"]
        except ClientError:
            return name, None

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(lambda s: describe(s[0]), STACKS))
    for (name, status), (_, required) in zip(results, STACKS):
        ok = status is not None and status.endswith("_COMPLETE") and "ROLLBACK" not in status and "DELETE" not in status
        report.add("stack", name, ok, status or "not deployed", required)


def check_buckets(session, env, report):
    s3 = session.client("s3")
    for suffix in BUCKETS:
        bucket = f"{env['PROJECT']}-{env['AWS_ACCOUNT_ID']}-{suffix}"
        try:
            s3.head_bucket(Bucket=bucket)
            encryption = s3.get_bucket_encryption(Bucket=bucket)["ServerSideEncryptionConfiguration"]["Rules"][0]
            algorithm = encryption["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"]
            block = s3.get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
            report.add(
                "bucket", bucket, all(block.values()), f"{algorithm}, public access blocked={all(block.values())}"
            )
        except ClientError as e:
            report.add("bucket", bucket, False, e.response["Error"]["Code"])


def check_catalog(session, report):
    glue = session.client("glue")
    for database, tables in (("retailflow_curated", SILVER_TABLES), ("retailflow_gold", GOLD_TABLES)):
        try:
            names = {
                t["Name"]
                for page in glue.get_paginator("get_tables").paginate(DatabaseName=database)
                for t in page["TableList"]
            }
        except ClientError as e:
            report.add("catalog", database, False, e.response["Error"]["Code"])
            continue
        missing = [t for t in tables if t not in names]
        report.add(
            "catalog", database, not missing, f'missing: {", ".join(missing)}' if missing else f"{len(names)} tables"
        )


def check_jobs(session, report):
    glue = session.client("glue")
    for job in ("retailflow-bronze-to-silver", "retailflow-silver-to-gold"):
        try:
            runs = glue.get_job_runs(JobName=job, MaxResults=1)["JobRuns"]
        except ClientError as e:
            report.add("glue-job", job, False, e.response["Error"]["Code"])
            continue
        last = runs[0]["JobRunState"] if runs else "never run"
        report.add("glue-job", job, last == "SUCCEEDED", f"last run: {last}", required=False)


def check_gold_query(session, report):
    athena = session.client("athena")
    sql = "SELECT count(*) FROM retailflow_gold.daily_sales"
    try:
        qid = athena.start_query_execution(QueryString=sql, WorkGroup="retailflow-wg")["QueryExecutionId"]
        state = "RUNNING"
        for _ in range(60):
            state = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]["State"]
            if state in ("SUCCEEDED", "FAILED", "CANCELLED"):
                break
            time.sleep(1)
        if state != "SUCCEEDED":
            report.add("athena", "gold daily_sales", False, state)
            return
        count = int(athena.get_query_results(QueryExecutionId=qid)["ResultSet"]["Rows"][1]["Data"][0]["VarCharValue"])
        report.add("athena", "gold daily_sales", count > 0, f"{count} rows")
    except ClientError as e:
        report.add("athena", "gold daily_sales", False, e.response["Error"]["Code"])


def check_cost_risks(session, report):
    """Things that bill by the hour if left running: RDS, interface endpoints, the nightly schedule."""
    rds = session.client("rds")
    try:
        for db in rds.describe_db_instances()["DBInstances"]:
            if db["DBInstanceIdentifier"].startswith("retailflow"):
                status = db["DBInstanceStatus"]
                report.add("cost", db["DBInstanceIdentifier"], status == "stopped", f"RDS {status}", required=False)
    except ClientError as e:
        report.add("cost", "rds", False, e.response["Error"]["Code"], required=False)

    ec2 = session.client("ec2")
    endpoints = ec2.describe_vpc_endpoints(
        Filters=[
            {"Name": "vpc-endpoint-type", "Values": ["Interface"]},
            {"Name": "vpc-endpoint-state", "Values": ["available", "pending"]},
        ]
    )["VpcEndpoints"]
    report.add(
        "cost", "interface endpoints", not endpoints, f"{len(endpoints)} running (billed hourly)", required=False
    )

    scheduler = session.client("scheduler")
    try:
        schedule = scheduler.get_schedule(Name="retailflow-nightly-pipeline")
        report.add("cost", "nightly schedule", schedule["State"] == "DISABLED", schedule["State"], required=False)
    except ClientError:
        pass


def check_alerts(session, report):
    sns = session.client("sns")
    cfn = session.client("cloudformation")
    try:
        exports = {
            e["Name"]: e["Value"] for page in cfn.get_paginator("list_exports").paginate() for e in page["Exports"]
        }
        topic = exports["retailflow-alerts-topic-arn"]
        subs = sns.list_subscriptions_by_topic(TopicArn=topic)["Subscriptions"]
        confirmed = [s for s in subs if s["SubscriptionArn"] not in ("PendingConfirmation", "Deleted")]
        report.add("alerts", "retailflow-alerts", bool(confirmed), f"{len(confirmed)} confirmed subscription(s)")
    except (ClientError, KeyError) as e:
        report.add("alerts", "retailflow-alerts", False, str(e))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-athena", action="store_true")
    args = parser.parse_args()

    env = load_env()
    session = boto3.Session(region_name=env["AWS_REGION"])
    account = session.client("sts").get_caller_identity()["Account"]
    if account != env["AWS_ACCOUNT_ID"]:
        print(f"Logged in to {account} but config expects {env['AWS_ACCOUNT_ID']}")
        return 2

    report = Report()
    check_stacks(session, env["PROJECT"], report)
    check_buckets(session, env, report)
    check_catalog(session, report)
    check_jobs(session, report)
    if not args.skip_athena:
        check_gold_query(session, report)
    check_alerts(session, report)
    check_cost_risks(session, report)
    return 1 if report.print() else 0


if __name__ == "__main__":
    sys.exit(main())
