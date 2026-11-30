"""Run the saved CloudWatch Logs Insights queries in queries.yaml (Lab 9).

Usage:  .venv\\Scripts\\python.exe -m src.monitoring.logs_insights.run_query [name ...] --hours 24
"""
import argparse
import sys
import time
from pathlib import Path

import boto3
import yaml

from src.common.project_env import load_env

QUERIES = Path(__file__).with_name("queries.yaml")


def load_queries():
    return yaml.safe_load(QUERIES.read_text(encoding="utf-8"))


def existing_groups(logs, groups):
    found = []
    for group in groups:
        response = logs.describe_log_groups(logGroupNamePrefix=group)
        if any(g["logGroupName"] == group for g in response.get("logGroups", [])):
            found.append(group)
    return found


def run_query(logs, groups, query, hours, timeout=120):
    end = int(time.time())
    start = end - hours * 3600
    qid = logs.start_query(logGroupNames=groups, startTime=start, endTime=end, queryString=query)["queryId"]
    deadline = time.time() + timeout
    while True:
        response = logs.get_query_results(queryId=qid)
        if response["status"] in ("Complete", "Failed", "Cancelled", "Timeout"):
            return response
        if time.time() > deadline:
            logs.stop_query(queryId=qid)
            raise TimeoutError(f"query {qid} timed out")
        time.sleep(1)


def print_results(response):
    rows = response.get("results", [])
    stats = response.get("statistics", {})
    print(f"  status={response['status']} rows={len(rows)} scanned={stats.get('bytesScanned', 0) / 1024:.0f} KB")
    for row in rows:
        fields = {f["field"]: f["value"] for f in row if not f["field"].startswith("@ptr")}
        print("  " + " | ".join(f"{k}={v}" for k, v in fields.items()))


def main():
    queries = load_queries()
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*", default=list(queries))
    parser.add_argument("--hours", type=int, default=24)
    args = parser.parse_args()

    env = load_env()
    logs = boto3.client("logs", region_name=env["AWS_REGION"])

    status = 0
    for name in args.names:
        if name not in queries:
            print(f'[{name}] unknown query, choose from: {", ".join(queries)}')
            status = 1
            continue
        groups = existing_groups(logs, queries[name]["log_groups"])
        if not groups:
            print(f'[{name}] skipped, log group not found: {", ".join(queries[name]["log_groups"])}')
            continue
        print(f'[{name}] last {args.hours}h over {", ".join(groups)}')
        print_results(run_query(logs, groups, queries[name]["query"], args.hours))
    return status


if __name__ == "__main__":
    sys.exit(main())
