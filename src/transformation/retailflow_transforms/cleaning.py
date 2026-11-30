from pyspark.sql import Window
import pyspark.sql.functions as F
import pyspark.sql.types as T
from functools import reduce

TS_FORMAT = 'yyyy-MM-dd HH:mm:ss'
EVENT_TS_FORMAT = "yyyy-MM-dd'T'HH:mm:ss.SSSX"
MONEY = T.DecimalType(12, 2)


def _keep_latest(df, key, order_col):
    """One row per key; order_col decides which version wins (NULLs lose)."""
    w = Window.partitionBy(key).orderBy(order_col.desc_nulls_last())
    return df.withColumn('rn', F.row_number().over(w)).filter(F.col('rn') == 1).drop('rn')


# ---------------- dedupe step (public so the job can measure duplicates removed) ----------------

def dedupe_orders(orders):
    return _keep_latest(orders, 'order_id', F.to_timestamp('updated_at', TS_FORMAT))


def dedupe_order_items(items):
    return items.dropDuplicates()


def dedupe_customers(customers):
    return _keep_latest(customers, 'customer_id', F.col('ingest_date'))


def dedupe_clickstream(events):
    """Dedupe on event_id. Rows without an event_id (incl. malformed all-NULL rows) pass
    through untouched, so the quarantine checks still see them."""
    no_id = events.filter(F.col('event_id').isNull())
    w = Window.partitionBy('event_id').orderBy(F.col('event_ts').asc(), F.col('session_id').asc())
    has_id = (events.filter(F.col('event_id').isNotNull())
              .withColumn('rn', F.row_number().over(w)).filter(F.col('rn') == 1).drop('rn'))
    return has_id.unionByName(no_id)


# ---------------- clean_* : each returns (good, quarantine) ----------------

def clean_orders(orders, customers):
    deduped = dedupe_orders(orders).withColumn('order_ts_parsed', F.to_timestamp('order_ts', TS_FORMAT))

    bad_ts = deduped.filter(F.col('order_ts_parsed').isNull()).withColumn('dq_reason', F.lit('unparseable_order_ts'))
    ts_ok = deduped.filter(F.col('order_ts_parsed').isNotNull())

    known = customers.select('customer_id')
    unknown_cust = ts_ok.join(known, 'customer_id', 'left_anti').withColumn('dq_reason', F.lit('unknown_customer_id'))
    good = ts_ok.join(known, 'customer_id', 'left_semi')

    good = (good.withColumn('order_ts', F.col('order_ts_parsed')).drop('order_ts_parsed')
                .withColumn('updated_at', F.to_timestamp('updated_at', TS_FORMAT))
                .withColumn('status', F.upper(F.trim(F.col('status'))))
                .withColumn('order_total', F.col('order_total').cast(MONEY)))

    quarantine = bad_ts.unionByName(unknown_cust).drop('order_ts_parsed')
    return good, quarantine


def clean_order_items(items):
    deduped = dedupe_order_items(items)

    is_good = F.col('quantity') > 0
    good = deduped.filter(is_good).withColumn('unit_price', F.col('unit_price').cast(MONEY))
    quarantine = deduped.filter(~is_good | F.col('quantity').isNull()).withColumn('dq_reason', F.lit('non_positive_quantity'))
    return good, quarantine


def clean_customers(customers):
    deduped = dedupe_customers(customers)

    email_blank = F.col('email').isNull() | (F.trim(F.col('email')) == '')
    good = (deduped.withColumn('city', F.initcap(F.trim(F.col('city'))))
                   .withColumn('email', F.when(email_blank, F.lit(None)).otherwise(F.col('email')))
                   .withColumn('email_missing', email_blank))

    # Nothing in customers is bad enough to quarantine: empty email is kept and flagged.
    quarantine = deduped.limit(0).withColumn('dq_reason', F.lit(None).cast('string'))
    return good, quarantine


def clean_products(products):
    """Expects products read with a quote-aware CSV reader (all columns strings).
    Quarantine keeps the raw values; casts and defaults happen on the good side only."""
    price = F.col('price').cast('string').cast(MONEY)
    active = F.upper(F.trim(F.col('is_active').cast('string')))

    staged = products.withColumn('_price', price).withColumn('_active', active)

    price_ok = F.col('_price') > 0
    bad_price = staged.filter(~price_ok | F.col('_price').isNull()).withColumn('dq_reason', F.lit('invalid_price'))
    price_good = staged.filter(price_ok)

    active_ok = F.col('_active').isin('TRUE', '1', 'FALSE', '0')
    bad_active = price_good.filter(~active_ok | F.col('_active').isNull()).withColumn('dq_reason', F.lit('invalid_is_active'))
    good = price_good.filter(active_ok)

    category_blank = F.col('category').isNull() | (F.trim(F.col('category')) == '')
    good = (good.withColumn('price', F.col('_price'))
                .withColumn('is_active', F.col('_active').isin('TRUE', '1'))
                .withColumn('category', F.when(category_blank, F.lit('unknown')).otherwise(F.col('category')))
                .drop('_price', '_active'))

    quarantine = bad_price.unionByName(bad_active).drop('_price', '_active')
    return good, quarantine


def clean_clickstream(events):
    deduped = dedupe_clickstream(events)

    data_cols = [c for c in events.columns if c not in {'year', 'month', 'day'}]
    is_malformed = reduce(lambda a, b: a & b, [F.col(c).isNull() for c in data_cols])

    malformed = deduped.filter(is_malformed).withColumn('dq_reason', F.lit('malformed_json'))
    parsed = deduped.filter(~is_malformed)

    missing_id = parsed.filter(F.col('event_id').isNull()).withColumn('dq_reason', F.lit('missing_event_id'))
    has_id = parsed.filter(F.col('event_id').isNotNull()).withColumn(
        'event_ts_parsed', F.to_timestamp('event_ts', EVENT_TS_FORMAT))

    bad_ts = (has_id.filter(F.col('event_ts_parsed').isNull())
                    .withColumn('dq_reason', F.lit('unparseable_event_ts')).drop('event_ts_parsed'))
    ts_ok = has_id.filter(F.col('event_ts_parsed').isNotNull())

    good = (ts_ok.withColumn('event_ts', F.col('event_ts_parsed')).drop('event_ts_parsed')
                 .withColumn('device_type', F.col('device.type'))
                 .withColumn('geo_country', F.col('geo.country'))
                 .drop('device', 'geo')
                 .withColumn('event_date', F.to_date('event_ts')))

    quarantine = malformed.unionByName(missing_id).unionByName(bad_ts)
    return good, quarantine
