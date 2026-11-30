import pytest
from pyspark.sql import SparkSession
from pyspark.sql.types import (
    StructField,
    StructType,
    StringType,
)

from src.transformation.retailflow_transforms.cleaning import (
    clean_clickstream,
    clean_customers,
    clean_order_items,
    clean_orders,
    clean_products,
    dedupe_clickstream,
    dedupe_customers,
    dedupe_order_items,
    dedupe_orders,
)


@pytest.fixture(scope="module")
def spark():
    session = (
        SparkSession.builder
        .master("local[1]")
        .appName("test-retailflow-transforms")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    yield session
    session.stop()


def test_clean_orders(spark):
    orders = spark.createDataFrame(
        [
            ("1", "10", "2026-01-01 10:00:00", "2026-01-01 12:00:00", "pending", "100"),
            ("1", "10", "2026-01-02 10:00:00", "2026-01-02 12:00:00", " shipped ", "125.50"),
            ("2", "999", "2026-01-03 10:00:00", "2026-01-03 12:00:00", "cancelled", "50"),
            ("3", "10", "not-a-timestamp", "2026-01-04 12:00:00", "pending", "20"),
        ],
        ["order_id", "customer_id", "order_ts", "updated_at", "status", "order_total"],
    )
    customers = spark.createDataFrame([("10",)], ["customer_id"])

    good, quarantine = clean_orders(orders, customers)

    good_rows = {row.order_id: row for row in good.collect()}
    quarantine_rows = {row.order_id: row for row in quarantine.collect()}

    assert set(good_rows) == {"1"}
    assert good_rows["1"].status == "SHIPPED"
    assert str(good_rows["1"].order_total) == "125.50"
    assert quarantine_rows["2"].dq_reason == "unknown_customer_id"
    assert quarantine_rows["3"].dq_reason == "unparseable_order_ts"


def test_clean_order_items(spark):
    items = spark.createDataFrame(
        [
            ("i1", "p1", 2, "10.00"),
            ("i1", "p1", 2, "10.00"),
            ("i2", "p2", 0, "5.00"),
            ("i3", "p3", None, "7.00"),
        ],
        ["item_id", "product_id", "quantity", "unit_price"],
    )

    good, quarantine = clean_order_items(items)

    assert good.count() == 1
    good_row = good.collect()[0]
    assert good_row.item_id == "i1"
    assert str(good_row.unit_price) == "10.00"

    quarantine_rows = quarantine.collect()
    assert {row.item_id for row in quarantine_rows} == {"i2", "i3"}
    assert {row.dq_reason for row in quarantine_rows} == {
        "non_positive_quantity"
    }


def test_clean_customers(spark):
    customers = spark.createDataFrame(
        [
            ("c1", " old city ", "", "2026-01-01"),
            ("c1", " new_york ", "customer@example.com", "2026-02-01"),
            ("c2", None, None, "2026-01-01"),
        ],
        ["customer_id", "city", "email", "ingest_date"],
    )

    good, quarantine = clean_customers(customers)
    rows = {row.customer_id: row for row in good.collect()}

    assert set(rows) == {"c1", "c2"}
    assert rows["c1"].city == "New_york"
    assert rows["c1"].email_missing is False
    assert rows["c2"].city is None
    assert rows["c2"].email is None
    assert rows["c2"].email_missing is True
    assert quarantine.count() == 0


@pytest.mark.parametrize(
    ("active_value", "expected"),
    [
        ("true", True),
        ("1", True),
        ("TRUE", True),
        ("false", False),
        (0, False),
    ],
)
def test_clean_products_active_flags(spark, active_value, expected):
    products = spark.createDataFrame(
        [("p1", "electronics", "10.125", active_value)],
        ["product_id", "category", "price", "is_active"],
    )

    good, quarantine = clean_products(products)

    assert good.count() == 1
    row = good.collect()[0]
    assert str(row.price) == "10.13"
    assert row.is_active is expected
    assert quarantine.count() == 0


def test_clean_products_categories_and_invalid_prices(spark):
    products = spark.createDataFrame(
        [
            ("p1", "electronics", "10.125", "true"),
            ("p2", "", "0", "0"),
            ("p3", "toys", None, "TRUE"),
        ],
        ["product_id", "category", "price", "is_active"],
    )

    good, quarantine = clean_products(products)

    assert good.count() == 1
    good_row = good.collect()[0]
    assert good_row.product_id == "p1"
    assert str(good_row.price) == "10.13"
    assert good_row.is_active is True

    quarantine_rows = quarantine.collect()
    assert {row.product_id for row in quarantine_rows} == {"p2", "p3"}
    assert {row.dq_reason for row in quarantine_rows} == {"invalid_price"}
    # quarantine keeps the raw value; the "unknown" default is applied to good rows only
    assert next(row for row in quarantine_rows if row.product_id == "p2").category == ""


def clickstream_schema():
    return StructType(
        [
            StructField("event_id", StringType(), True),
            StructField("event_ts", StringType(), True),
            StructField("session_id", StringType(), True),
            StructField("device", StructType([StructField("type", StringType(), True)]), True),
            StructField("geo", StructType([StructField("country", StringType(), True)]), True),
            StructField("year", StringType(), True),
            StructField("month", StringType(), True),
            StructField("day", StringType(), True),
        ]
    )


def test_clean_clickstream(spark):
    events = spark.createDataFrame(
        [
            ("e1", "2026-01-01T10:00:00.000Z", "s1", ("mobile",), ("IN",), "2026", "01", "01"),
            ("e1", "2026-01-01T09:00:00.000Z", "s2", ("desktop",), ("US",), "2026", "01", "01"),
            ("e2", "2026-01-02T10:00:00.000Z", "s3", ("tablet",), ("GB",), "2026", "01", "02"),
        ],
        schema=clickstream_schema(),
    )

    good, quarantine = clean_clickstream(events)

    assert quarantine.count() == 0
    assert good.count() == 2
    rows = {row.event_id: row for row in good.collect()}
    assert rows["e1"].session_id == "s2"
    assert rows["e1"].device_type == "desktop"
    assert rows["e1"].geo_country == "US"
    assert str(rows["e1"].event_date) == "2026-01-01"
    assert rows["e2"].device_type == "tablet"
    assert rows["e2"].geo_country == "GB"


def test_clean_clickstream_quarantines_bad_rows(spark):
    events = spark.createDataFrame(
        [
            (None, None, None, None, None, "2026", "01", "01"),
            (None, "2026-01-02T10:00:00.000Z", "s1", ("mobile",), ("IN",), "2026", "01", "02"),
            ("e3", "bad-timestamp", "s3", ("desktop",), ("US",), "2026", "01", "03"),
        ],
        schema=clickstream_schema(),
    )

    good, quarantine = clean_clickstream(events)

    assert good.count() == 0
    assert quarantine.count() == 3
    assert {row.dq_reason for row in quarantine.collect()} == {
        "malformed_json",
        "missing_event_id",
        "unparseable_event_ts",
    }


# ---------------- reconciliation: raw = silver + quarantine + duplicates removed ----------------

def _reconciles(raw, deduped, good, quarantine):
    duplicates = raw.count() - deduped.count()
    return raw.count() == good.count() + quarantine.count() + duplicates


def test_orders_reconcile(spark):
    orders = spark.createDataFrame(
        [
            ("1", "10", "2026-01-01 10:00:00", "2026-01-01 12:00:00", "pending", "100"),
            ("1", "10", "2026-01-02 10:00:00", "2026-01-02 12:00:00", "shipped", "125.50"),
            ("2", "999", "2026-01-03 10:00:00", "2026-01-03 12:00:00", "cancelled", "50"),
            ("3", "10", "not-a-timestamp", "2026-01-04 12:00:00", "pending", "20"),
            ("4", "10", "2026-01-05 20:00:00", "2026-01-05 21:00:00", "delivered", "30"),
        ],
        ["order_id", "customer_id", "order_ts", "updated_at", "status", "order_total"],
    )
    # duplicate key in the lookup table must not duplicate orders
    customers = spark.createDataFrame([("10",), ("10",)], ["customer_id"])

    good, quarantine = clean_orders(orders, customers)

    assert orders.count() - dedupe_orders(orders).count() == 1
    assert _reconciles(orders, dedupe_orders(orders), good, quarantine)
    assert good.count() == 2  # orders 1 and 4 (20:00 is a valid evening time)
    assert not ({r.order_id for r in good.collect()} & {r.order_id for r in quarantine.collect()})
    assert dict(good.dtypes)["order_total"] == "decimal(12,2)"
    assert dict(good.dtypes)["order_ts"] == "timestamp"


def test_order_items_and_customers_reconcile(spark):
    items = spark.createDataFrame(
        [("i1", "p1", 2, "10.00"), ("i1", "p1", 2, "10.00"), ("i2", "p2", -1, "5.00")],
        ["item_id", "product_id", "quantity", "unit_price"],
    )
    good, quarantine = clean_order_items(items)
    assert _reconciles(items, dedupe_order_items(items), good, quarantine)

    customers = spark.createDataFrame(
        [("c1", "x", "a@b.c", "2026-01-01"), ("c1", "y", "a@b.c", "2026-02-01"), ("c2", "z", "", "2026-01-01")],
        ["customer_id", "city", "email", "ingest_date"],
    )
    good, quarantine = clean_customers(customers)
    assert _reconciles(customers, dedupe_customers(customers), good, quarantine)
    assert {r.customer_id: r.city for r in good.collect()}["c1"] == "Y"  # newest ingest_date wins


def test_products_invalid_is_active_is_quarantined_not_silently_false(spark):
    products = spark.createDataFrame(
        [("p1", "toys", "5.00", "yes"), ("p2", "toys", "5.00", None), ("p3", "toys", "abc", "true")],
        ["product_id", "category", "price", "is_active"],
    )
    good, quarantine = clean_products(products)

    assert good.count() == 0
    reasons = {r.product_id: r.dq_reason for r in quarantine.collect()}
    assert reasons == {"p1": "invalid_is_active", "p2": "invalid_is_active", "p3": "invalid_price"}
    # quarantine shows what arrived, not a cast NULL
    assert {r.product_id: r.price for r in quarantine.collect()}["p3"] == "abc"


def test_clickstream_reconciles(spark):
    events = spark.createDataFrame(
        [
            ("e1", "2026-01-01T10:00:00.000Z", "s1", ("mobile",), ("IN",), "2026", "01", "01"),
            ("e1", "2026-01-01T10:00:00.000Z", "s1", ("mobile",), ("IN",), "2026", "01", "01"),
            (None, None, None, None, None, "2026", "01", "01"),
            (None, "2026-01-02T10:00:00.000Z", "s1", ("mobile",), ("IN",), "2026", "01", "02"),
            # late event: file day 03, event day 01
            ("e4", "2026-01-01T23:59:00.000Z", "s4", ("desktop",), ("US",), "2026", "01", "03"),
        ],
        schema=clickstream_schema(),
    )
    good, quarantine = clean_clickstream(events)

    assert events.count() - dedupe_clickstream(events).count() == 1
    assert _reconciles(events, dedupe_clickstream(events), good, quarantine)
    assert {str(r.event_date) for r in good.collect()} == {"2026-01-01"}
