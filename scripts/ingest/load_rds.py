"""Load data/sample/orders/*.csv into RDS PostgreSQL shop.orders (Lab 4, Task 1).

Re-runnable: rows already in the table are skipped with ON CONFLICT DO NOTHING.
Connection details (endpoint + RDS-managed secret ARN) come from the CloudFormation
stack outputs, never from literals.

Usage:  .venv\\Scripts\\python.exe scripts\\ingest\\load_rds.py
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import boto3
import pandas as pd
import psycopg
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
ORDERS_DIR = ROOT / "data" / "sample" / "orders"
MANIFEST = ROOT / "data" / "sample" / "_manifest.json"
TS_FORMAT = "%Y-%m-%d %H:%M:%S"  # the source format; anything else is a reject
COLUMNS = ["order_id", "order_ts", "order_total", "status", "updated_at"]

DDL = """
CREATE SCHEMA IF NOT EXISTS shop;

CREATE TABLE IF NOT EXISTS shop.orders (
    order_id    varchar       PRIMARY KEY,
    order_ts    timestamp     NOT NULL,
    order_total numeric(12,2),
    status      text,
    updated_at  timestamp     NOT NULL
);

-- Task 2's incremental extract filters on updated_at > watermark.
CREATE INDEX IF NOT EXISTS idx_orders_updated_at ON shop.orders (updated_at);
"""


def stack_outputs(session: boto3.Session, stack_name: str) -> dict[str, str]:
    try:
        stack = session.client("cloudformation").describe_stacks(StackName=stack_name)["Stacks"][0]
    except (ClientError, BotoCoreError) as e:
        sys.exit(f"Can't read stack {stack_name}: {e}  (is `aws login` still valid?)")
    return {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}


def db_credentials(session: boto3.Session, secret_arn: str) -> tuple[str, str]:
    try:
        secret = session.client("secretsmanager").get_secret_value(SecretId=secret_arn)
    except (ClientError, BotoCoreError) as e:
        sys.exit(f"Can't read secret {secret_arn}: {e}")
    s = json.loads(secret["SecretString"])
    return s["username"], s["password"]


def read_orders() -> pd.DataFrame:
    files = sorted(ORDERS_DIR.glob("**/*.csv"))
    if not files:
        sys.exit(f"No CSV files under {ORDERS_DIR}")
    # dtype=str: keep raw text so a bad value is detected here, not silently coerced by pandas
    return pd.concat((pd.read_csv(f, dtype=str, keep_default_na=False) for f in files), ignore_index=True)


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    order_ts = pd.to_datetime(df["order_ts"], format=TS_FORMAT, errors="coerce")
    updated_at = pd.to_datetime(df["updated_at"], format=TS_FORMAT, errors="coerce")
    bad_ts = order_ts.isna() | updated_at.isna()

    valid = df.loc[~bad_ts, COLUMNS].copy()
    valid["order_ts"] = order_ts[~bad_ts]
    valid["updated_at"] = updated_at[~bad_ts]
    valid["order_total"] = pd.to_numeric(valid["order_total"], errors="coerce")

    in_batch_dupes = valid["order_id"].duplicated(keep="first")
    stats = {
        "bad_ts": int(bad_ts.sum()),
        "in_batch_dupes": int(in_batch_dupes.sum()),
        # bad-timestamp rows that are ALSO a repeat of an earlier order_id: the manifest counts
        # them as duplicates, we reject them as bad timestamps first.
        "bad_ts_that_were_dupes": int((bad_ts & df["order_id"].duplicated(keep="first")).sum()),
    }
    return valid[~in_batch_dupes], stats


def load(conn: psycopg.Connection, rows: pd.DataFrame) -> int:
    """COPY into a temp staging table, then one INSERT ... ON CONFLICT. Returns rows inserted."""
    with conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE stage_orders (LIKE shop.orders INCLUDING DEFAULTS) ON COMMIT DROP")
        with cur.copy(f"COPY stage_orders ({', '.join(COLUMNS)}) FROM STDIN") as copy:
            for rec in rows.itertuples(index=False):
                copy.write_row([None if pd.isna(v) else v for v in rec])
        cur.execute(f"""
            INSERT INTO shop.orders ({', '.join(COLUMNS)})
            SELECT {', '.join(COLUMNS)} FROM stage_orders
            ON CONFLICT (order_id) DO NOTHING
        """)
        return cur.rowcount


def count_rows(conn: psycopg.Connection) -> int:
    return conn.execute("SELECT count(*) FROM shop.orders").fetchone()[0]


def main() -> None:
    load_dotenv(ROOT / "config" / "project.env")
    session = boto3.Session(region_name=os.getenv("AWS_REGION"))
    outputs = stack_outputs(session, f"{os.getenv('PROJECT', 'retailflow')}-04-databases")
    user, password = db_credentials(session, outputs["MasterUserSecretArn"])

    df = read_orders()
    rows, stats = clean(df)
    total_read = len(df)

    with psycopg.connect(host=outputs["DBEndpoint"], port=int(outputs.get("DBPort", 5432)),
                         dbname=os.getenv("RDS_DB_NAME", "retailflow"), user=user, password=password,
                         sslmode="require", connect_timeout=15) as conn:
        conn.execute(DDL)
        before = count_rows(conn)
        inserted = load(conn, rows)
        conn.commit()
        after = count_rows(conn)

    # Independent check: the table's row count must have grown by exactly what INSERT reported.
    if after - before != inserted:
        sys.exit(f"Reconciliation FAILED: INSERT reported {inserted} rows but table grew by {after - before}")

    db_dupes = len(rows) - inserted  # already in the table from an earlier run
    dupes = stats["in_batch_dupes"] + db_dupes
    if total_read != inserted + dupes + stats["bad_ts"]:
        sys.exit("Reconciliation FAILED: read != inserted + duplicates + bad timestamps")

    print("--- Ingestion reconciliation ---")
    print(f"Read:                     {total_read}")
    print(f"Inserted:                 {inserted}   (table {before} -> {after})")
    print(f"Duplicates rejected:      {dupes}   (in-batch {stats['in_batch_dupes']}, already in DB {db_dupes})")
    print(f"Bad timestamps rejected:  {stats['bad_ts']}")
    print(f"Check: {total_read} == {inserted} + {dupes} + {stats['bad_ts']}  OK")

    if MANIFEST.exists():
        m = json.loads(MANIFEST.read_text(encoding="utf-8"))
        d, overlap = m.get("defects", {}), stats["bad_ts_that_were_dupes"]
        print("\n--- vs _manifest.json ---")
        print(f"Rows:            manifest {m['rows']['orders']:>6}   read {total_read}")
        print(f"Bad timestamps:  manifest {d.get('orders_bad_ts'):>6}   ours {stats['bad_ts']} "
              f"- {overlap} duplicate copies = {stats['bad_ts'] - overlap}")
        print(f"Duplicates:      manifest {d.get('orders_duplicate_rows'):>6}   ours {stats['in_batch_dupes']} in-batch "
              f"+ {overlap} counted as bad ts = {stats['in_batch_dupes'] + overlap}")


if __name__ == "__main__":
    main()
