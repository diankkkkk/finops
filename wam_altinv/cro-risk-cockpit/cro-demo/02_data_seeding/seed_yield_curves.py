"""Seed `yield_curves` Delta table — daily curve points by tenor × currency.

Backs the Yield Curve Snapshot panel on the Overview page (FI books only).
Reference rates the trading desk wants on their second monitor:
  3M T-bill, 6M, 1Y, 2Y, 5Y, 10Y, 30Y across CAD / USD / EUR / GBP / JPY.

90 days of history with realistic small daily moves around current levels.

Idempotent: TRUNCATE + INSERT.
"""
from __future__ import annotations
import json, math, random, subprocess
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

random.seed(31)

PROFILE   = "fevm-suresh"
WAREHOUSE = "cf2f0bfeff1b2c61"
CATALOG   = "serverless_stable_suresh_catalog.cro_demo"
TABLE     = f"{CATALOG}.yield_curves"
NOW_UTC   = datetime.now(timezone.utc)
TODAY     = date.today()
LOOKBACK  = 90


def exec_sql(sql: str, wait: str = "50s") -> dict:
    out = _spark_exec(sql)
    if out.get("status", {}).get("state") != "SUCCEEDED":
        raise RuntimeError(f"SQL failed: {out.get('status')}\nSQL: {sql[:300]}")
    return out


# Today's roughly-realistic curve (May 2026 demo): 5/4/4/4/4/4 setup,
# inverted slightly at the 2y vs 10y for some currencies.
# tenor → years for ordering; rates in % per annum.
TENORS = [
    ("3M",  0.25),
    ("6M",  0.50),
    ("1Y",  1.00),
    ("2Y",  2.00),
    ("5Y",  5.00),
    ("10Y", 10.00),
    ("30Y", 30.00),
]

CURRENT_LEVELS = {
    # currency: { tenor: rate% }
    "USD": {"3M": 4.32, "6M": 4.28, "1Y": 4.18, "2Y": 4.05, "5Y": 4.10, "10Y": 4.25, "30Y": 4.45},
    "CAD": {"3M": 3.95, "6M": 3.85, "1Y": 3.70, "2Y": 3.55, "5Y": 3.45, "10Y": 3.55, "30Y": 3.75},
    "EUR": {"3M": 2.85, "6M": 2.78, "1Y": 2.65, "2Y": 2.50, "5Y": 2.45, "10Y": 2.55, "30Y": 2.75},
    "GBP": {"3M": 4.55, "6M": 4.45, "1Y": 4.30, "2Y": 4.15, "5Y": 4.20, "10Y": 4.30, "30Y": 4.55},
    "JPY": {"3M": 0.45, "6M": 0.55, "1Y": 0.65, "2Y": 0.85, "5Y": 1.05, "10Y": 1.20, "30Y": 1.85},
}


def ensure_table():
    print("→ CREATE TABLE yield_curves …")
    exec_sql(f"""
        CREATE TABLE IF NOT EXISTS {TABLE} (
            calc_date DATE NOT NULL,
            currency  STRING NOT NULL,
            tenor     STRING NOT NULL,
            tenor_yr  DOUBLE NOT NULL,
            rate_pct  DOUBLE NOT NULL,
            updated_at TIMESTAMP
        ) USING DELTA
        PARTITIONED BY (calc_date)
    """)


def truncate_table():
    exec_sql(f"DELETE FROM {TABLE}")


def build_rows():
    rows = []
    now_iso = NOW_UTC.strftime("%Y-%m-%d %H:%M:%S")
    for ccy, today_curve in CURRENT_LEVELS.items():
        # Walk backwards from today, small daily variation
        for k in range(LOOKBACK):
            d = TODAY - timedelta(days=k)
            # Per-day vol: 1-2 bp typical move on the curve
            day_shift = random.gauss(0, 0.015)  # in % units → ~1.5bp
            for tenor, yr in TENORS:
                base = today_curve[tenor]
                # Add cumulative drift for further-back days + per-tenor noise
                drift = (k / LOOKBACK) * random.gauss(0.05, 0.04)  # ±~5bp 90-day drift
                noise = random.gauss(0, 0.01)
                rate = round(max(0.05, base - drift + day_shift + noise), 4)
                rows.append(
                    f"(DATE'{d}', '{ccy}', '{tenor}', {yr}, {rate}, "
                    f"TIMESTAMP'{now_iso}')"
                )
    return rows


def insert_rows(rows: list[str]):
    cols = "calc_date, currency, tenor, tenor_yr, rate_pct, updated_at"
    BATCH = 200
    print(f"→ INSERT {len(rows)} curve points …")
    for i in range(0, len(rows), BATCH):
        chunk = rows[i:i + BATCH]
        exec_sql(f"INSERT INTO {TABLE} ({cols}) VALUES " + ", ".join(chunk))
    print("  ok")


def main():
    print(f"=== Seeding {TABLE} ===")
    ensure_table()
    truncate_table()
    rows = build_rows()
    insert_rows(rows)
    res = exec_sql(
        f"SELECT currency, COUNT(*) AS n, MIN(calc_date) AS first_d, MAX(calc_date) AS last_d "
        f"FROM {TABLE} GROUP BY currency ORDER BY currency"
    )
    print("\nVerification:")
    for r in res["result"]["data_array"]:
        print(f"  {r[0]:<5}  rows={r[1]:>4}   {r[2]} → {r[3]}")


if __name__ == "__main__":
    main()
