"""Generate RetailFlow synthetic e-commerce data (deliberately a bit dirty).

Output (local, git-ignored) under data/sample/:
    customers/customers.csv
    products/products.csv
    orders/orders_YYYY-MM-DD.csv            one file per order date
    order_items/order_items_YYYY-MM-DD.csv  one file per order date
    clickstream/clickstream_YYYY-MM-DD.jsonl  nested JSON lines, one file per day
    _manifest.json                          row counts + injected-defect counts (reference only - not a
                                            dataset; don't upload it. Use it to verify your ETL)

Injected data-quality problems (your ETL in Phase 3 must handle them):
    customers : ~2% null email, ~1% duplicate customer rows, mixed-case/whitespace city names
    products  : ~1% negative or zero price, ~2% null category
    orders    : ~1% exact duplicate rows, ~0.5% unparseable order_ts, ~0.5% unknown customer_id,
                status in inconsistent case
    order_items: ~0.5% quantity <= 0
    clickstream: ~0.5% malformed JSON lines, ~1% duplicate event_id, late events (ts on previous day)

Usage:
    python data/generator/generate_data.py                 # defaults: 30 days ending 2026-11-20
    python data/generator/generate_data.py --days 7 --seed 7 --end-date 2026-12-01
    python data/generator/generate_data.py --end-date 2026-11-21 --days 1 --order-id-start 100000 --out <temp folder>
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import uuid
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from faker import Faker

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "sample"

CATEGORIES = ["electronics", "home", "fashion", "beauty", "sports", "books", "toys", "grocery"]
CITIES = ["Sydney", "Melbourne", "Brisbane", "Perth", "Adelaide", "Chennai", "Bengaluru",
          "Mumbai", "Hyderabad", "Colombo", "Singapore", "Auckland"]
STATUSES = ["PLACED", "SHIPPED", "DELIVERED", "CANCELLED", "RETURNED"]
STATUS_WEIGHTS = [10, 20, 60, 6, 4]
EVENT_TYPES = ["page_view", "product_view", "add_to_cart", "remove_from_cart", "checkout", "purchase"]
EVENT_WEIGHTS = [40, 30, 12, 4, 8, 6]
DEVICES = [("mobile", "android"), ("mobile", "ios"), ("desktop", "windows"), ("desktop", "macos"), ("tablet", "ios")]


def write_csv(path: Path, header: list[str], rows: list[list]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return len(rows)


def messy_city(rng: random.Random, city: str) -> str:
    r = rng.random()
    if r < 0.03:
        return f"  {city.lower()} "
    if r < 0.05:
        return city.upper()
    return city


def gen_customers(rng, fake, n, end):
    rows, defects = [], Counter()
    for i in range(1, n + 1):
        email = fake.unique.email()
        if rng.random() < 0.02:
            email = ""
            defects["null_email"] += 1
        signup = end - timedelta(days=rng.randint(31, 900))
        city = messy_city(rng, rng.choice(CITIES))
        rows.append([f"C{i:06d}", fake.first_name(), fake.last_name(), email,
                     fake.numerify("+61 4## ### ###"), city, signup.isoformat(),
                     rng.choice(["bronze", "silver", "gold"])])
    for row in rng.sample(rows, k=n // 100):
        rows.append(list(row))
        defects["duplicate_rows"] += 1
    rng.shuffle(rows)
    return rows, defects


def gen_products(rng, fake, n):
    rows, prices, defects = [], {}, Counter()
    for i in range(1, n + 1):
        pid = f"P{i:05d}"
        price = round(rng.uniform(2, 1500) if rng.random() < 0.2 else rng.uniform(2, 150), 2)
        prices[pid] = price
        shown = price
        if rng.random() < 0.01:
            shown = rng.choice([0, -price])
            defects["bad_price"] += 1
        category = rng.choice(CATEGORIES)
        if rng.random() < 0.02:
            category = ""
            defects["null_category"] += 1
        rows.append([pid, fake.catch_phrase(), category, shown, fake.company(),
                     rng.choice(["true", "false", "TRUE", "1"])])
    return rows, prices, defects


def gen_day(rng, day, customer_ids, prices, order_seq, orders_per_day, events_per_day):
    product_ids = list(prices)
    orders, items, events = [], [], []
    d = Counter()

    for _ in range(orders_per_day):
        order_seq += 1
        oid = f"O{order_seq:08d}"
        cust = rng.choice(customer_ids)
        if rng.random() < 0.005:
            cust = f"C9{rng.randint(10000, 99999)}"
            d["orders_unknown_customer"] += 1
        ts = datetime.combine(day, datetime.min.time()) + timedelta(seconds=rng.randint(0, 86399))
        ts_str = ts.strftime("%Y-%m-%d %H:%M:%S")
        if rng.random() < 0.005:
            ts_str = rng.choice([ts.strftime("%d/%m/%Y %H:%M"), "2026-13-45 99:00:00", "N/A"])
            d["orders_bad_ts"] += 1
        status = rng.choices(STATUSES, STATUS_WEIGHTS)[0]
        if rng.random() < 0.05:
            status = status.lower()
        total = 0.0
        for line in range(1, rng.randint(1, 5) + 1):
            pid = rng.choice(product_ids)
            qty = rng.randint(1, 4)
            if rng.random() < 0.005:
                qty = rng.choice([0, -1])
                d["items_bad_qty"] += 1
            price = prices[pid]
            total += max(qty, 0) * price
            items.append([oid, line, pid, qty, price])
        updated = ts + timedelta(hours=rng.randint(0, 72))
        orders.append([oid, cust, ts_str, status, round(total, 2), "AUD",
                       rng.choice(["card", "paypal", "upi", "afterpay"]), updated.strftime("%Y-%m-%d %H:%M:%S")])

    for row in rng.sample(orders, k=max(1, len(orders) // 100)):
        orders.append(list(row))
        d["orders_duplicate_rows"] += 1

    sessions = [str(uuid.UUID(int=rng.getrandbits(128))) for _ in range(events_per_day // 8)]
    for _ in range(events_per_day):
        ev_ts = datetime.combine(day, datetime.min.time()) + timedelta(seconds=rng.randint(0, 86399))
        late = rng.random() < 0.01
        if late:
            ev_ts -= timedelta(hours=rng.randint(25, 30))
            d["events_late"] += 1
        dev, os_ = rng.choice(DEVICES)
        event = {
            "event_id": str(uuid.UUID(int=rng.getrandbits(128))),
            "session_id": rng.choice(sessions),
            "customer_id": rng.choice(customer_ids) if rng.random() < 0.7 else None,
            "event_type": rng.choices(EVENT_TYPES, EVENT_WEIGHTS)[0],
            "product_id": rng.choice(product_ids),
            "event_ts": ev_ts.strftime("%Y-%m-%dT%H:%M:%S.") + f"{rng.randint(0, 999):03d}Z",
            "device": {"type": dev, "os": os_, "app_version": f"3.{rng.randint(0, 9)}.{rng.randint(0, 20)}"},
            "geo": {"country": rng.choice(["AU", "IN", "LK", "SG", "NZ"]), "city": rng.choice(CITIES)},
            "page": {"url": f"/p/{rng.randint(1, 500)}", "referrer": rng.choice(["google", "direct", "email", "instagram", None])},
        }
        events.append(json.dumps(event, separators=(",", ":")))
    for line in rng.sample(events, k=max(1, len(events) // 100)):
        events.append(line)
        d["events_duplicate_id"] += 1
    for _ in range(max(1, events_per_day // 200)):
        events.append('{"event_id": "broken", "event_type": "page_view", "event_ts": ')
        d["events_malformed"] += 1
    rng.shuffle(events)
    return orders, items, events, order_seq, d


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--end-date", type=date.fromisoformat, default=date(2026, 11, 20))
    ap.add_argument("--customers", type=int, default=5000)
    ap.add_argument("--products", type=int, default=500)
    ap.add_argument("--orders-per-day", type=int, default=1600)
    ap.add_argument("--events-per-day", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(OUT), help="output folder (default: data/sample)")
    ap.add_argument("--order-id-start", type=int, default=0,
                    help="first order number minus 1; use e.g. 100000 for extra days so IDs do not clash")
    args = ap.parse_args()
    out = Path(args.out).resolve()

    rng = random.Random(args.seed)
    fake = Faker(["en_AU", "en_IN"])
    Faker.seed(args.seed)

    manifest = {"generated_at": datetime.now().isoformat(timespec="seconds"), "args": {k: str(v) for k, v in vars(args).items()},
                "files": {}, "rows": Counter(), "defects": Counter()}

    cust_rows, d = gen_customers(rng, fake, args.customers, args.end_date)
    manifest["defects"].update({f"customers_{k}": v for k, v in d.items()})
    manifest["rows"]["customers"] += write_csv(out / "customers" / "customers.csv",
        ["customer_id", "first_name", "last_name", "email", "phone", "city", "signup_date", "loyalty_tier"], cust_rows)

    prod_rows, prices, d = gen_products(rng, fake, args.products)
    manifest["defects"].update({f"products_{k}": v for k, v in d.items()})
    manifest["rows"]["products"] += write_csv(out / "products" / "products.csv",
        ["product_id", "product_name", "category", "price", "supplier", "is_active"], prod_rows)

    customer_ids = sorted({r[0] for r in cust_rows})
    order_seq = args.order_id_start
    start = args.end_date - timedelta(days=args.days - 1)
    for offset in range(args.days):
        day = start + timedelta(days=offset)
        orders, items, events, order_seq, d = gen_day(rng, day, customer_ids, prices, order_seq,
                                                      args.orders_per_day, args.events_per_day)
        manifest["defects"].update(d)
        manifest["rows"]["orders"] += write_csv(out / "orders" / f"orders_{day}.csv",
            ["order_id", "customer_id", "order_ts", "status", "order_total", "currency", "payment_method", "updated_at"], orders)
        manifest["rows"]["order_items"] += write_csv(out / "order_items" / f"order_items_{day}.csv",
            ["order_id", "line_number", "product_id", "quantity", "unit_price"], items)
        p = out / "clickstream" / f"clickstream_{day}.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(events) + "\n", encoding="utf-8")
        manifest["rows"]["clickstream"] += len(events)

    for ds in ["customers", "products", "orders", "order_items", "clickstream"]:
        manifest["files"][ds] = sorted(f.name for f in (out / ds).iterdir() if f.name != ".gitkeep")
    manifest["rows"] = dict(manifest["rows"])
    manifest["defects"] = dict(sorted(manifest["defects"].items()))
    (out / "_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    size_mb = sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) / 1e6
    print(f"Wrote {out} ({size_mb:.1f} MB)")
    for k, v in manifest["rows"].items():
        print(f"  {k:12s} {v:>8,} rows  ({len(manifest['files'][k])} files)")
    print("  defects injected:", sum(manifest["defects"].values()))


if __name__ == "__main__":
    main()
