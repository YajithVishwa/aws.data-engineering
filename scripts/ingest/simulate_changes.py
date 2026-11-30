import json
import os
import random
import re
import sys
from decimal import Decimal
from pathlib import Path

import boto3
import psycopg
from botocore.exceptions import BotoCoreError, ClientError
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]

N_UPDATE = 200
N_INSERT = 100
N_DELETE = 20

NEXT_STATUS = {
    "PLACED": "SHIPPED",
    "SHIPPED": "DELIVERED",
    "DELIVERED": "RETURNED",
    "RETURNED": "CANCELLED",
    "CANCELLED": "PLACED",
}


def get_outputs(session, stack_name):
    try:
        stack = session.client("cloudformation").describe_stacks(StackName=stack_name)["Stacks"][0]
    except (ClientError, BotoCoreError) as e:
        sys.exit(f"Can't read stack {stack_name}: {e}")
    return {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}


def get_creds(session, secret_arn):
    try:
        secret = session.client("secretsmanager").get_secret_value(SecretId=secret_arn)
    except (ClientError, BotoCoreError) as e:
        sys.exit(f"Can't read secret {secret_arn}: {e}")
    s = json.loads(secret["SecretString"])
    return s["username"], s["password"]


def new_ids(max_id, n):
    m = re.fullmatch(r"([A-Za-z]*)(\d+)", max_id)
    if not m:
        sys.exit(f"Unexpected order_id format: {max_id}")
    prefix, num = m.group(1), m.group(2)
    start = int(num) + 1
    return [f"{prefix}{i:0{len(num)}d}" for i in range(start, start + n)]


def simulate(conn):
    with conn.cursor() as cur:
        cur.execute("SELECT order_id, status FROM shop.orders ORDER BY random() LIMIT %s", (N_UPDATE + N_DELETE,))
        picked = cur.fetchall()
        if len(picked) < N_UPDATE + N_DELETE:
            sys.exit(f"Only {len(picked)} orders in shop.orders, need {N_UPDATE + N_DELETE}")

        to_update = picked[:N_UPDATE]
        to_delete = [oid for oid, _ in picked[N_UPDATE:]]

        cur.execute("SELECT max(order_id) FROM shop.orders")
        to_insert = new_ids(cur.fetchone()[0], N_INSERT)

        cur.executemany(
            "UPDATE shop.orders SET status = %s, updated_at = now() WHERE order_id = %s",
            [(NEXT_STATUS.get((status or "").upper(), "SHIPPED"), oid) for oid, status in to_update],
        )

        cur.executemany(
            "INSERT INTO shop.orders (order_id, order_ts, order_total, status, updated_at) "
            "VALUES (%s, now(), %s, 'PLACED', now())",
            [(oid, Decimal(random.randint(1000, 250000)) / 100) for oid in to_insert],
        )

        cur.execute("DELETE FROM shop.orders WHERE order_id = ANY(%s)", (to_delete,))
        deleted = cur.rowcount

        cur.execute("SELECT now()")
        changed_at = cur.fetchone()[0]

    if deleted != N_DELETE:
        conn.rollback()
        sys.exit(f"Expected to delete {N_DELETE} rows, deleted {deleted}. Rolled back.")

    conn.commit()
    return sorted(oid for oid, _ in to_update), to_insert, sorted(to_delete), changed_at


def print_ids(label, ids):
    print(f"\n{label} ({len(ids)}):")
    for i in range(0, len(ids), 10):
        print("  " + ", ".join(ids[i:i + 10]))


def main():
    load_dotenv(ROOT / "config" / "project.env")
    session = boto3.Session(region_name=os.getenv("AWS_REGION"))
    outputs = get_outputs(session, f"{os.getenv('PROJECT', 'retailflow')}-04-databases")
    user, password = get_creds(session, outputs["MasterUserSecretArn"])

    with psycopg.connect(host=outputs["DBEndpoint"], port=int(outputs.get("DBPort", 5432)),
                         dbname=os.getenv("RDS_DB_NAME", "retailflow"), user=user, password=password,
                         sslmode="require", connect_timeout=15) as conn:
        before = conn.execute("SELECT count(*) FROM shop.orders").fetchone()[0]
        updated, inserted, deleted, changed_at = simulate(conn)
        after = conn.execute("SELECT count(*) FROM shop.orders").fetchone()[0]

    print(f"Committed at {changed_at}")
    print(f"Rows: {before} -> {after}  (+{len(inserted)} inserted, -{len(deleted)} deleted)")
    print(f"Rows with updated_at = {changed_at}: {len(updated) + len(inserted)}")

    print_ids("Updated", updated)
    print_ids("Inserted", inserted)
    print_ids("Deleted", deleted)


if __name__ == "__main__":
    main()
