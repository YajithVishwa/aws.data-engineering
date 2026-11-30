"""Streamlit dashboard over the gold tables, queried through Athena (Lab 10, QuickSight substitute).

Usage:  .\\scripts\\setup\\run-dashboard.ps1
"""
import time

import boto3
import pandas as pd
import streamlit as st

from src.common.project_env import load_env

DATABASE = "retailflow_gold"
WORKGROUP = "retailflow-wg"


@st.cache_resource
def athena_client():
    env = load_env()
    return boto3.client("athena", region_name=env["AWS_REGION"])


@st.cache_data(ttl=600, show_spinner="Querying Athena...")
def query(sql):
    athena = athena_client()
    qid = athena.start_query_execution(
        QueryString=sql,
        QueryExecutionContext={"Database": DATABASE},
        WorkGroup=WORKGROUP,
    )["QueryExecutionId"]
    while True:
        status = athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]
        if status["State"] in ("SUCCEEDED", "FAILED", "CANCELLED"):
            break
        time.sleep(1)
    if status["State"] != "SUCCEEDED":
        raise RuntimeError(status.get("StateChangeReason", status["State"]))

    columns, rows = None, []
    for page in athena.get_paginator("get_query_results").paginate(QueryExecutionId=qid):
        result_rows = page["ResultSet"]["Rows"]
        if columns is None:
            columns = [c.get("VarCharValue") for c in result_rows[0]["Data"]]
            result_rows = result_rows[1:]
        rows.extend([c.get("VarCharValue") for c in r["Data"]] for r in result_rows)
    df = pd.DataFrame(rows, columns=columns)
    # Athena returns every value as a string; convert the columns that are fully numeric.
    for column in df.columns:
        converted = pd.to_numeric(df[column], errors="coerce")
        if converted.notna().sum() == df[column].notna().sum():
            df[column] = converted
    return df


def daily_sales_section(start, end):
    st.subheader("Daily sales")
    df = query(
        f"SELECT order_date, category, orders, units, revenue, avg_order_value FROM daily_sales "
        f"WHERE order_date BETWEEN '{start}' AND '{end}' ORDER BY order_date"
    )
    if df.empty:
        st.info("No sales in this range.")
        return
    df["order_date"] = pd.to_datetime(df["order_date"])
    totals = df.groupby("order_date", as_index=False)[["revenue", "orders", "units"]].sum()
    a, b, c = st.columns(3)
    a.metric("Revenue", f"{totals['revenue'].sum():,.2f}")
    b.metric("Orders", f"{int(totals['orders'].sum()):,}")
    c.metric("Units", f"{int(totals['units'].sum()):,}")
    st.line_chart(totals, x="order_date", y="revenue")
    by_category = df.pivot_table(index="order_date", columns="category", values="revenue", aggfunc="sum").fillna(0)
    st.area_chart(by_category)


def customer_section(top_n):
    st.subheader(f"Top {top_n} customers by lifetime revenue")
    df = query(f"SELECT * FROM customer_ltv ORDER BY lifetime_revenue DESC LIMIT {int(top_n)}")
    st.dataframe(df, use_container_width=True, hide_index=True)


def funnel_section():
    st.subheader("Product funnel")
    df = query("SELECT * FROM product_funnel")
    if df.empty:
        st.info("No funnel data.")
        return
    stages = df[["product_views", "add_to_carts", "purchases"]].sum()
    st.bar_chart(stages)
    st.dataframe(
        df.sort_values("product_views", ascending=False).head(20),
        use_container_width=True,
        hide_index=True,
    )


def main():
    st.set_page_config(page_title="RetailFlow", layout="wide")
    st.title("RetailFlow gold layer")
    with st.sidebar:
        bounds = query("SELECT min(order_date) AS first_day, max(order_date) AS last_day FROM daily_sales")
        first_day = pd.to_datetime(bounds["first_day"].iloc[0]).date()
        last_day = pd.to_datetime(bounds["last_day"].iloc[0]).date()
        start, end = st.date_input("Order date range", (first_day, last_day), first_day, last_day)
        top_n = st.slider("Top customers", 5, 50, 10)
        if st.button("Refresh"):
            st.cache_data.clear()
    daily_sales_section(start, end)
    left, right = st.columns(2)
    with left:
        customer_section(top_n)
    with right:
        funnel_section()


if __name__ == "__main__":
    main()
