"""Load the sample CSVs into the local Postgres warehouse and run the star schema procedures (Lab 6).

Usage:  .\\scripts\\setup\\run-warehouse-local.ps1 [-SimulateChanges 25]
"""
import argparse
import os
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[3]
SQL_DIR = Path(__file__).resolve().parent / "sql"
SAMPLE = ROOT / "data" / "sample"
TABLES = ["orders", "order_items", "customers", "products"]


def connect():
    return psycopg.connect(
        host="localhost",
        port=5432,
        dbname="retailflow_dw",
        user="dw_admin",
        password=os.environ.get("POSTGRES_PASSWORD", "localdev_only"),
        autocommit=True,
    )


def run_sql_files(conn):
    for path in sorted(SQL_DIR.glob("*.sql")):
        conn.execute(path.read_text(encoding="utf-8"))
        print(f"applied {path.name}")


def copy_staging(conn):
    for table in TABLES:
        conn.execute(f"TRUNCATE stg.{table}")
        files = sorted((SAMPLE / table).rglob("*.csv"))
        with conn.cursor() as cur:
            for path in files:
                with cur.copy(f"COPY stg.{table} FROM STDIN WITH (FORMAT csv, HEADER true)") as copy:
                    with path.open("rb") as f:
                        while chunk := f.read(1 << 16):
                            copy.write(chunk)
        rows = conn.execute(f"SELECT count(*) FROM stg.{table}").fetchone()[0]
        print(f"stg.{table}: {rows} rows from {len(files)} file(s)")


def simulate_changes(conn, n):
    """Change city/tier for n customers in staging, then re-run SCD2 to create new dimension versions."""
    conn.execute(
        f"""
        UPDATE stg.customers s
        SET loyalty_tier = CASE lower(loyalty_tier) WHEN 'bronze' THEN 'silver' WHEN 'silver' THEN 'gold' ELSE 'platinum' END,
            city = CASE WHEN city = 'Sydney' THEN 'Melbourne' ELSE 'Sydney' END
        WHERE customer_id IN (SELECT customer_id FROM stg.customers ORDER BY customer_id LIMIT {int(n)})
    """
    )
    conn.execute("CALL dw.sp_scd2_dim_customer()")
    conn.execute("REFRESH MATERIALIZED VIEW dw.mv_daily_sales")


def report(conn):
    for sql in [
        "SELECT count(*) FROM dw.dim_date",
        "SELECT count(*) FROM dw.dim_product",
        "SELECT count(*) FILTER (WHERE is_current), count(*) FILTER (WHERE NOT is_current AND customer_sk > 0) FROM dw.dim_customer",
        "SELECT count(*), count(*) FILTER (WHERE customer_sk = -1), sum(revenue) FROM dw.fact_sales",
        "SELECT count(*), sum(revenue) FROM dw.mv_daily_sales",
    ]:
        print(f"{sql}\n  -> {conn.execute(sql).fetchone()}")
    for row in conn.execute("SELECT step, rows_affected, loaded_at FROM dw.load_audit ORDER BY load_id DESC LIMIT 6"):
        print(f"  audit {row}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--simulate-changes", type=int, default=0)
    args = parser.parse_args()

    with connect() as conn:
        run_sql_files(conn)
        if args.simulate_changes:
            simulate_changes(conn, args.simulate_changes)
        else:
            copy_staging(conn)
            conn.execute("CALL dw.sp_run_all()")
        report(conn)


if __name__ == "__main__":
    main()
