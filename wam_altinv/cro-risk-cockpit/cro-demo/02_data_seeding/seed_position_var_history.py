"""Seed `position_var_history` — daily snapshot of risk per (position, calc_date).

This unlocks time-windowed dimensional aggregations like:
  - "VaR by sector over the last 30 days"
  - "ES 97.5% by issuer_type trending over 90 days"
  - "DV01 by currency, weekly"

Schema is denormalized (every dimensional column copied from positions) so
GROUP BY on any combination is a single-table scan.

Idempotent: drops + reseeds 252 calendar days ending today.

Usage:
  python seed_position_var_history.py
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

random.seed(101)

PROFILE   = "fevm-suresh"
WAREHOUSE = "cf2f0bfeff1b2c61"
CATALOG   = "serverless_stable_suresh_catalog.cro_demo"
TABLE     = f"{CATALOG}.position_var_history"
AS_OF     = date.today()
LOOKBACK  = 252  # business days approximated as calendar days for demo
BATCH     = 200


def exec_sql(sql: str, wait: str = "50s") -> dict:
    out = _spark_exec(sql)
    state = out.get("status", {}).get("state")
    if state != "SUCCEEDED":
        raise RuntimeError(f"SQL failed: {out.get('status')}\nSQL: {sql[:500]}")
    return out


def ensure_table():
    print("→ CREATE TABLE IF NOT EXISTS position_var_history …")
    exec_sql(f"""
        CREATE TABLE IF NOT EXISTS {TABLE} (
            fund_id          STRING NOT NULL,
            ticker           STRING NOT NULL,
            calc_date        DATE   NOT NULL,
            market_value     DOUBLE,
            var_contribution DOUBLE,
            es_contribution  DOUBLE,
            dv01             DOUBLE,
            cs01             DOUBLE,
            asset_class      STRING,
            sector           STRING,
            region           STRING,
            issuer           STRING,
            issuer_type      STRING,
            rating           STRING,
            maturity_bucket  STRING,
            currency         STRING,
            method           STRING,
            updated_at       TIMESTAMP
        ) USING DELTA
        PARTITIONED BY (calc_date)
    """)
    print("  ok")


def truncate_table():
    print("→ TRUNCATE position_var_history …")
    exec_sql(f"DELETE FROM {TABLE}")
    print("  ok")


def fetch_positions() -> list[dict]:
    """Pull current positions snapshot — these are the seeds for the history."""
    print("→ Fetching current positions for seed …")
    res = exec_sql(f"""
        SELECT fund_id, ticker, market_value, var_contribution,
               COALESCE(dv01, 0) AS dv01, COALESCE(cs01, 0) AS cs01,
               asset_class, sector, region,
               issuer, issuer_type, rating, maturity_bucket, currency
        FROM {CATALOG}.positions
        WHERE market_value IS NOT NULL
    """)
    cols = [c["name"] for c in res["manifest"]["schema"]["columns"]]
    rows = [dict(zip(cols, r)) for r in res["result"]["data_array"]]
    print(f"  {len(rows)} positions")
    return rows


def _esc(s):
    return "NULL" if s is None else "'" + str(s).replace("'", "''") + "'"


def _num(x):
    if x is None: return "NULL"
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "NULL"
    if math.isnan(v) or math.isinf(v):
        return "NULL"
    return f"{v}"


def build_history(positions: list[dict]):
    """For each position, generate 252 daily snapshots with realistic walk."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    rows: list[str] = []

    # Vol regime: a sinusoidal modulation over the year so aggregations show seasonality
    def regime(day_offset: int) -> float:
        return 1.0 + 0.18 * math.sin(day_offset / 28.0)

    for p in positions:
        # Anchor today's value, walk backward ±5% per day
        var_today = float(p["var_contribution"] or 0)
        dv01_today = float(p["dv01"] or 0)
        cs01_today = float(p["cs01"] or 0)
        mv_today = float(p["market_value"] or 0)

        var_v  = var_today
        dv01_v = dv01_today
        cs01_v = cs01_today
        mv_v   = mv_today
        for k in range(LOOKBACK):
            d = AS_OF - timedelta(days=k)
            r = regime(k)
            # Day-to-day fluctuation (random walk multiplicative around current level)
            var_v  *= (1 + random.gauss(0, 0.04)) * (1.0 / r if k else 1.0)
            dv01_v *= (1 + random.gauss(0, 0.02))
            cs01_v *= (1 + random.gauss(0, 0.03))
            mv_v   *= (1 + random.gauss(0.0001, 0.005))
            es = float(var_v) * 1.25 if var_v else 0
            row = (
                f"({_esc(p['fund_id'])}, {_esc(p['ticker'])}, DATE'{d}', "
                f"{_num(mv_v)}, {_num(var_v)}, {_num(es)}, "
                f"{_num(dv01_v)}, {_num(cs01_v)}, "
                f"{_esc(p['asset_class'])}, {_esc(p['sector'])}, {_esc(p['region'])}, "
                f"{_esc(p['issuer'])}, {_esc(p['issuer_type'])}, {_esc(p['rating'])}, "
                f"{_esc(p['maturity_bucket'])}, {_esc(p['currency'])}, "
                f"'Historical', TIMESTAMP'{now}')"
            )
            rows.append(row)

    # Re-anchor to today's actual value (overwrite the synthetic walk endpoint)
    return rows


def insert_in_batches(rows: list[str]):
    cols = (
        "fund_id, ticker, calc_date, market_value, var_contribution, es_contribution, "
        "dv01, cs01, asset_class, sector, region, issuer, issuer_type, rating, "
        "maturity_bucket, currency, method, updated_at"
    )
    print(f"→ INSERT {len(rows)} rows in batches of {BATCH} …")
    for i in range(0, len(rows), BATCH):
        chunk = rows[i:i + BATCH]
        exec_sql(f"INSERT INTO {TABLE} ({cols}) VALUES " + ", ".join(chunk))
        if (i // BATCH) % 20 == 0:
            print(f"  …{i + len(chunk)} / {len(rows)}")
    print("  ok")


def main():
    print(f"=== Seeding {TABLE} (lookback {LOOKBACK} days, as of {AS_OF}) ===")
    ensure_table()
    truncate_table()
    positions = fetch_positions()
    if not positions:
        print("No positions found — nothing to seed.")
        return
    rows = build_history(positions)
    insert_in_batches(rows)

    res = exec_sql(
        f"SELECT fund_id, COUNT(*) AS n, MIN(calc_date) AS first_d, MAX(calc_date) AS last_d "
        f"FROM {TABLE} GROUP BY fund_id ORDER BY n DESC LIMIT 8"
    )
    print("\nVerification (top 8 funds by row count):")
    print(f"  {'fund_id':<22} {'rows':>6}  range")
    for r in res["result"]["data_array"]:
        print(f"  {r[0]:<22} {r[1]:>6}  {r[2]} → {r[3]}")


if __name__ == "__main__":
    main()
