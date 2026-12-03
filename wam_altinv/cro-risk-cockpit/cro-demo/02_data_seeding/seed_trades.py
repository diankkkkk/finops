"""Seed `trades` and `order_book` Delta tables — Scotia GBM trade flow.

Adds front-office trade data alongside the position view (per Patrick Chan's
feedback). Each Scotia position is reconstructed from a small history of
trades; some open working orders are seeded for the order book.

Idempotent: TRUNCATE + INSERT.

Usage:
  python seed_trades.py
"""
from __future__ import annotations
import json, math, random, subprocess, uuid
from datetime import date, datetime, timedelta, timezone

from pyspark.sql import SparkSession
_spark = SparkSession.builder.getOrCreate()

def _spark_exec(sql: str) -> dict:
    """Run a single SQL statement via Spark and return a response dict
    shaped like the /api/2.0/sql/statements API (JSON_ARRAY format) so the
    rest of this script is unchanged."""
    df = _spark.sql(sql)
    cols = list(df.columns)
    if cols:
        data = [[None if v is None else str(v) for v in row]
                for row in df.collect()]
    else:
        data = []
    return {
        "status": {"state": "SUCCEEDED"},
        "manifest": {"schema": {"columns": [{"name": c} for c in cols]}},
        "result": {"data_array": data},
        "statement_id": "spark-local",
    }

random.seed(11)

PROFILE   = "fevm-suresh"
WAREHOUSE = "cf2f0bfeff1b2c61"
CATALOG   = "serverless_stable_suresh_catalog.cro_demo"
T_TRADES  = f"{CATALOG}.trades"
T_ORDERS  = f"{CATALOG}.order_book"
NOW_UTC   = datetime.now(timezone.utc)


def exec_sql(sql: str, wait: str = "50s") -> dict:
    out = _spark_exec(sql)
    state = out.get("status", {}).get("state")
    if state != "SUCCEEDED":
        raise RuntimeError(f"SQL failed: {out.get('status')}\nSQL: {sql[:300]}")
    return out


def ensure_tables():
    print("→ CREATE TABLE trades …")
    exec_sql(f"""
        CREATE TABLE IF NOT EXISTS {T_TRADES} (
            trade_id      STRING NOT NULL,
            fund_id       STRING NOT NULL,
            ticker        STRING NOT NULL,
            asset_name    STRING,
            side          STRING NOT NULL,
            quantity      DOUBLE,
            price         DOUBLE,
            notional      DOUBLE,
            currency      STRING,
            counterparty  STRING,
            trader_id     STRING,
            executed_at   TIMESTAMP,
            settle_date   DATE,
            status        STRING,
            venue         STRING,
            updated_at    TIMESTAMP
        ) USING DELTA
    """)
    print("  ok")
    print("→ CREATE TABLE order_book …")
    exec_sql(f"""
        CREATE TABLE IF NOT EXISTS {T_ORDERS} (
            order_id      STRING NOT NULL,
            fund_id       STRING NOT NULL,
            ticker        STRING NOT NULL,
            asset_name    STRING,
            side          STRING NOT NULL,
            qty_total     DOUBLE,
            qty_remaining DOUBLE,
            limit_price   DOUBLE,
            time_in_force STRING,
            placed_at     TIMESTAMP,
            status        STRING,
            trader_id     STRING,
            updated_at    TIMESTAMP
        ) USING DELTA
    """)
    print("  ok")


def truncate_tables():
    for t in (T_TRADES, T_ORDERS):
        exec_sql(f"DELETE FROM {t}")
    print("→ TRUNCATE done")


def _esc(s):
    return "NULL" if s is None else "'" + str(s).replace("'", "''") + "'"


def _num(x):
    if x is None: return "NULL"
    return f"{float(x)}"


# Realistic Scotia GBM trade flow templates.
# Per ticker we create 3–6 historical trades that net to roughly today's market value.
TRADERS = [
    "scotia.gbm.cad-rates",   "scotia.gbm.us-rates",
    "scotia.gbm.eu-rates",    "scotia.gbm.em-credit",
    "scotia.gbm.ig-credit",   "scotia.gbm.cds-desk",
]
COUNTERPARTIES = [
    "JPMorgan Chase", "Morgan Stanley", "Goldman Sachs", "Citigroup",
    "BNY Mellon", "Deutsche Bank", "Barclays Capital", "HSBC", "BofA",
    "Bank of Montreal", "RBC Capital Markets",
]
VENUES = ["BLOOMBERG (BBG)", "TRADEWEB", "MARKETAXESS", "VOICE / IB", "CHAT"]


def fetch_positions() -> list[dict]:
    res = exec_sql(f"""
        SELECT fund_id, ticker, asset_name, market_value, currency, asset_class, sector
        FROM {CATALOG}.positions
        WHERE fund_id IN ('SCOTIA_GBM_RATES', 'SCOTIA_GBM_LATAM')
    """)
    cols = [c["name"] for c in res["manifest"]["schema"]["columns"]]
    return [dict(zip(cols, r)) for r in res["result"]["data_array"]]


def build_trades(positions):
    rows = []
    for p in positions:
        mv = float(p["market_value"] or 0)
        sign = 1 if mv >= 0 else -1
        # 3–6 historical trades per position over the last ~20 days, summing to roughly mv
        n_trades = random.randint(3, 6)
        weights = [random.uniform(0.5, 1.5) for _ in range(n_trades)]
        wsum = sum(weights)
        trader = random.choice(TRADERS)
        ccy = p["currency"] or "USD"
        # Approximate price for FI: par-ish, with small premium/discount
        base_price = 100.0 + random.gauss(-1.5, 1.5)
        for i, w in enumerate(weights):
            t_ago_days = random.uniform(0, 20)
            executed = NOW_UTC - timedelta(days=t_ago_days, hours=random.uniform(0, 8))
            settle   = (executed + timedelta(days=2)).date()
            notional = abs(mv) * (w / wsum)
            qty      = round(notional / 1000.0)  # par-units convention
            price    = round(base_price + random.gauss(0, 0.4), 4)
            side     = "BUY" if sign > 0 else "SELL"
            cp       = random.choice(COUNTERPARTIES)
            tid      = "trd-" + uuid.uuid4().hex[:10]
            row = (
                f"({_esc(tid)}, {_esc(p['fund_id'])}, {_esc(p['ticker'])}, "
                f"{_esc(p['asset_name'])}, {_esc(side)}, "
                f"{_num(qty)}, {_num(price)}, {_num(notional)}, {_esc(ccy)}, "
                f"{_esc(cp)}, {_esc(trader)}, "
                f"TIMESTAMP'{executed.strftime('%Y-%m-%d %H:%M:%S')}', "
                f"DATE'{settle}', 'FILLED', "
                f"{_esc(random.choice(VENUES))}, "
                f"TIMESTAMP'{NOW_UTC.strftime('%Y-%m-%d %H:%M:%S')}')"
            )
            rows.append(row)
    return rows


def build_orders(positions):
    """Seed ~10 working orders across the Scotia funds."""
    rows = []
    sample = random.sample(positions, min(10, len(positions)))
    for p in sample:
        notional = abs(float(p["market_value"] or 0)) * random.uniform(0.05, 0.20)
        qty_total     = round(notional / 1000.0)
        qty_remaining = round(qty_total * random.uniform(0.3, 0.95))
        limit_price   = round(100.0 + random.gauss(-1.0, 1.5), 4)
        side          = random.choice(["BUY", "SELL"])
        tif           = random.choice(["DAY", "GTC", "IOC"])
        placed        = NOW_UTC - timedelta(hours=random.uniform(0, 36))
        status        = random.choice(["WORKING", "WORKING", "WORKING", "PARTIAL", "PENDING"])
        oid           = "ord-" + uuid.uuid4().hex[:10]
        row = (
            f"({_esc(oid)}, {_esc(p['fund_id'])}, {_esc(p['ticker'])}, "
            f"{_esc(p['asset_name'])}, {_esc(side)}, "
            f"{_num(qty_total)}, {_num(qty_remaining)}, {_num(limit_price)}, "
            f"{_esc(tif)}, "
            f"TIMESTAMP'{placed.strftime('%Y-%m-%d %H:%M:%S')}', "
            f"{_esc(status)}, {_esc(random.choice(TRADERS))}, "
            f"TIMESTAMP'{NOW_UTC.strftime('%Y-%m-%d %H:%M:%S')}')"
        )
        rows.append(row)
    return rows


def insert_trades(rows: list[str]):
    cols = (
        "trade_id, fund_id, ticker, asset_name, side, quantity, price, notional, "
        "currency, counterparty, trader_id, executed_at, settle_date, status, "
        "venue, updated_at"
    )
    BATCH = 50
    print(f"→ INSERT {len(rows)} trades (batched) …")
    for i in range(0, len(rows), BATCH):
        chunk = rows[i:i + BATCH]
        exec_sql(f"INSERT INTO {T_TRADES} ({cols}) VALUES " + ", ".join(chunk))
    print("  ok")


def insert_orders(rows: list[str]):
    cols = (
        "order_id, fund_id, ticker, asset_name, side, qty_total, qty_remaining, "
        "limit_price, time_in_force, placed_at, status, trader_id, updated_at"
    )
    print(f"→ INSERT {len(rows)} orders …")
    exec_sql(f"INSERT INTO {T_ORDERS} ({cols}) VALUES " + ", ".join(rows))
    print("  ok")


def main():
    print(f"=== Seeding {T_TRADES} + {T_ORDERS} ===")
    ensure_tables()
    truncate_tables()
    positions = fetch_positions()
    print(f"  fetched {len(positions)} Scotia positions to back-derive trades")
    trades = build_trades(positions)
    insert_trades(trades)
    orders = build_orders(positions)
    insert_orders(orders)

    res = exec_sql(
        f"SELECT fund_id, status, COUNT(*) AS n, ROUND(SUM(notional), 0) AS total_notional "
        f"FROM {T_TRADES} GROUP BY fund_id, status ORDER BY fund_id, status"
    )
    print("\nTrade verification:")
    for r in res["result"]["data_array"]:
        print(f"  {r[0]:<22} {r[1]:<10} {r[2]:>4}  ${float(r[3]):>15,.0f}")
    res2 = exec_sql(f"SELECT COUNT(*) FROM {T_ORDERS}")
    print(f"\nOrder book: {res2['result']['data_array'][0][0]} working orders")


if __name__ == "__main__":
    main()
