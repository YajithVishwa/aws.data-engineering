"""Run .sql files statement by statement in the retailflow-wg workgroup.

${VARS} are filled in from config/project.env, so no bucket name or account ID is hard-coded.

Usage:  .venv\\Scripts\\python.exe -m src.analytics.athena.run_sql <file.sql> [...]
"""
import argparse
import re
import sys
import time
from pathlib import Path

import boto3

from src.common.project_env import ROOT, load_env, render

WORKGROUP = "retailflow-wg"


def statements(text):
    """Athena runs one statement per call, so split on ';' at the end of a line."""
    text = "\n".join(line for line in text.splitlines() if not line.strip().startswith("--"))
    return [s.strip() for s in re.split(r";\s*(?:\n|$)", text) if s.strip()]


def run(athena, sql, timeout=600):
    qid = athena.start_query_execution(QueryString=sql, WorkGroup=WORKGROUP)["QueryExecutionId"]
    deadline = time.time() + timeout
    while True:
        execution = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]
        state = execution["Status"]["State"]
        if state in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        if time.time() > deadline:
            athena.stop_query_execution(QueryExecutionId=qid)
            raise TimeoutError(f"query {qid} timed out")
        time.sleep(1.5)
    if state != "SUCCEEDED":
        raise RuntimeError(f"{state}: {execution['Status'].get('StateChangeReason', '')}")
    scanned = execution.get("Statistics", {}).get("DataScannedInBytes", 0)
    return qid, scanned


def show(athena, qid, max_rows):
    rows = athena.get_query_results(QueryExecutionId=qid, MaxResults=max_rows + 1)["ResultSet"]["Rows"]
    for row in rows:
        print("  " + " | ".join(c.get("VarCharValue", "NULL") for c in row["Data"]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="+")
    parser.add_argument("--rows", type=int, default=20)
    args = parser.parse_args()

    env = load_env()
    athena = boto3.client("athena", region_name=env["AWS_REGION"])

    for name in args.files:
        path = Path(name) if Path(name).is_absolute() else ROOT / name
        for i, sql in enumerate(statements(render(path.read_text(encoding="utf-8"), env)), 1):
            first_line = sql.splitlines()[0][:90]
            started = time.time()
            try:
                qid, scanned = run(athena, sql)
            except Exception as e:
                print(f"[{path.name} #{i}] FAILED {first_line}\n  {e}")
                sys.exit(1)
            print(f"[{path.name} #{i}] OK {time.time() - started:.1f}s {scanned / 1024:.0f} KB  {first_line}")
            if re.match(r"^\s*(SELECT|WITH|SHOW|DESCRIBE)\b", sql, re.I):
                show(athena, qid, args.rows)


if __name__ == "__main__":
    main()
