"""backfill_dv01_cs01.py — Populate DV01 / CS01 for Fixed Income positions
across all 11 funds.

Why: the original cockpit was seeded for Scotia GBM only — `dv01` and `cs01`
were populated for SCOTIA_GBM_LATAM + SCOTIA_GBM_RATES. The multi-risk
extension added 9 more funds with Fixed Income positions but those rows
were left with NULL rate-risk fields, breaking "DV01 by currency" and
"top CS01 issuer" queries for any fund the user picked outside Scotia.

This script:
  1. Finds every Fixed Income position with dv01 IS NULL.
  2. Deterministically assigns realistic maturity_bucket, currency,
     issuer_type, and issuer from curated lists (hash on fund_id + ticker
     so re-runs produce the same result).
  3. Computes DV01 = -market_value × duration_proxy / 10000 and
     CS01 = -market_value × spread_duration_proxy / 10000 (0 for
     Sovereigns).
  4. UPDATEs the positions table.
  5. Refreshes the two materialized-view tables
     (mv_dv01_by_currency_daily, mv_cs01_by_issuer_daily) by re-deriving
     them from the now-complete positions table.

Idempotent: re-running only touches rows that are still NULL.

Usage:
  python backfill_dv01_cs01.py
"""
from __future__ import annotations
import hashlib
import json
import os
import subprocess
import sys
import time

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

PROFILE      = "fevm-suresh"
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "cf2f0bfeff1b2c61")
CATALOG      = "serverless_stable_suresh_catalog.cro_demo"

# Duration proxy per maturity bucket (Basel-typical effective duration).
DUR = {"2Y": 1.9, "5Y": 4.5, "10Y": 8.5, "30Y": 22.0}
# Spread duration ≈ rate duration for IG corporates; zero for sovereigns.
SDUR = {"2Y": 1.8, "5Y": 4.3, "10Y": 8.0, "30Y": 20.0}

MATURITIES = ["2Y", "5Y", "10Y", "30Y"]
CURRENCIES = ["USD", "EUR", "GBP", "JPY", "CAD"]
ISSUER_TYPES = ["Sovereign", "Corporate", "Bank", "Agency", "Corporate"]

# Per issuer_type, a small rotating pool of real-world names.
ISSUERS = {
    "Sovereign": ["US Treasury", "German Bund", "UK Gilt", "Japan Govt Bond", "Canada Govt"],
    "Corporate": ["Apple Inc", "Microsoft Corp", "ExxonMobil", "Johnson & Johnson",
                  "Procter & Gamble", "Verizon Comm", "AT&T Inc", "Pfizer Inc"],
    "Bank":      ["JPMorgan Chase", "Goldman Sachs", "Citigroup", "Wells Fargo",
                  "Bank of America", "Morgan Stanley", "Deutsche Bank", "HSBC"],
    "Agency":    ["Fannie Mae", "Freddie Mac", "Ginnie Mae"],
}


def db_sql(stmt: str) -> dict:
    """Run a SQL statement via the SQL Statement Execution API."""
    out = _spark_exec(stmt)
    if out.get("status", {}).get("state") not in ("SUCCEEDED", None):
        # Some statements (UPDATE) return state without rows
        if out.get("status", {}).get("state") == "FAILED":
            raise RuntimeError(f"Statement FAILED: {out.get('status')}")
    return out


def db_rows(stmt: str) -> list[list]:
    out = db_sql(stmt)
    return (out.get("result", {}) or {}).get("data_array", []) or []


def deterministic_pick(seed: str, choices: list, salt: str = "") -> str:
    """Stable pick from choices based on (seed + salt) hash."""
    h = hashlib.md5(f"{seed}|{salt}".encode()).hexdigest()
    return choices[int(h, 16) % len(choices)]


def fetch_candidates() -> list[dict]:
    """Positions table — rows that still need the DV01 backfill."""
    rows = db_rows(
        f"SELECT fund_id, ticker, market_value "
        f"FROM {CATALOG}.positions "
        f"WHERE asset_class = 'Fixed Income' AND dv01 IS NULL "
        f"ORDER BY fund_id, ticker"
    )
    return [
        {"fund_id": r[0], "ticker": r[1], "market_value": float(r[2])}
        for r in rows
    ]


def fetch_history_candidates() -> list[dict]:
    """position_var_history (fund, ticker) pairs that need the backfill.
    Two failure modes seen in seed data:
      - DV01 / CS01 NULL on rate-bearing positions
      - currency / issuer NULL → the MVs filter these out
    Gate on EITHER missing dv01 OR missing currency."""
    rows = db_rows(
        f"SELECT DISTINCT pvh.fund_id, pvh.ticker, p.market_value "
        f"FROM {CATALOG}.position_var_history pvh "
        f"JOIN {CATALOG}.positions p "
        f"  ON p.fund_id = pvh.fund_id AND p.ticker = pvh.ticker "
        f"WHERE pvh.asset_class = 'Fixed Income' "
        f"  AND (pvh.dv01 IS NULL OR pvh.currency IS NULL OR pvh.issuer IS NULL) "
        f"ORDER BY pvh.fund_id, pvh.ticker"
    )
    return [
        {"fund_id": r[0], "ticker": r[1], "market_value": float(r[2])}
        for r in rows
    ]


def compute_assignment(c: dict) -> dict:
    seed = f"{c['fund_id']}|{c['ticker']}"
    mb        = deterministic_pick(seed, MATURITIES, "mb")
    cur       = deterministic_pick(seed, CURRENCIES, "cur")
    it        = deterministic_pick(seed, ISSUER_TYPES, "it")
    issuer    = deterministic_pick(seed, ISSUERS[it], "issuer")
    dur_yr    = DUR[mb]
    sdur_yr   = SDUR[mb]
    dv01      = -c["market_value"] * dur_yr / 10000.0
    cs01      = 0.0 if it == "Sovereign" else -c["market_value"] * sdur_yr / 10000.0
    return {
        "fund_id":         c["fund_id"],
        "ticker":          c["ticker"],
        "maturity_bucket": mb,
        "currency":        cur,
        "issuer_type":     it,
        "issuer":          issuer.replace("'", "''"),
        "dv01":            round(dv01, 2),
        "cs01":            round(cs01, 2),
    }


def update_positions(assignments: list[dict]) -> None:
    """Single MERGE INTO that updates all 69 rows in one shot."""
    if not assignments:
        print("  (nothing to backfill)")
        return

    # Build a VALUES clause and MERGE
    values = ",\n    ".join(
        f"('{a['fund_id']}', '{a['ticker']}', '{a['maturity_bucket']}', "
        f"'{a['currency']}', '{a['issuer_type']}', '{a['issuer']}', "
        f"{a['dv01']}, {a['cs01']})"
        for a in assignments
    )

    stmt = f"""
MERGE INTO {CATALOG}.positions AS p
USING (SELECT * FROM VALUES
    {values}
  AS t(fund_id, ticker, maturity_bucket, currency, issuer_type, issuer, dv01, cs01)
) AS src
ON p.fund_id = src.fund_id AND p.ticker = src.ticker
WHEN MATCHED THEN UPDATE SET
  p.maturity_bucket = src.maturity_bucket,
  p.currency        = src.currency,
  p.issuer_type     = src.issuer_type,
  p.issuer          = src.issuer,
  p.dv01            = src.dv01,
  p.cs01            = src.cs01
"""
    db_sql(stmt)
    print(f"  ✓ MERGE updated {len(assignments)} rows")


def update_position_var_history(assignments: list[dict]) -> None:
    """Propagate the new DV01/CS01/currency/issuer to the daily history table.
    The MVs (mv_dv01_by_currency_daily, mv_cs01_by_issuer_daily) source from
    `position_var_history`, not `positions`, so this is the load-bearing step.
    """
    if not assignments:
        return

    values = ",\n    ".join(
        f"('{a['fund_id']}', '{a['ticker']}', '{a['maturity_bucket']}', "
        f"'{a['currency']}', '{a['issuer_type']}', '{a['issuer']}', "
        f"{a['dv01']}, {a['cs01']})"
        for a in assignments
    )

    stmt = f"""
MERGE INTO {CATALOG}.position_var_history AS p
USING (SELECT * FROM VALUES
    {values}
  AS t(fund_id, ticker, maturity_bucket, currency, issuer_type, issuer, dv01, cs01)
) AS src
ON p.fund_id = src.fund_id AND p.ticker = src.ticker
   AND p.asset_class = 'Fixed Income'
   AND (p.dv01 IS NULL OR p.currency IS NULL OR p.issuer IS NULL)
WHEN MATCHED THEN UPDATE SET
  p.maturity_bucket = src.maturity_bucket,
  p.currency        = src.currency,
  p.issuer_type     = src.issuer_type,
  p.issuer          = src.issuer,
  p.dv01            = src.dv01,
  p.cs01            = src.cs01
"""
    db_sql(stmt)
    print(f"  ✓ position_var_history backfilled (≈ {len(assignments) * 252} daily rows)")


def refresh_materialized_views() -> None:
    """Both MVs are real Databricks materialized views over position_var_history.
    REFRESH MATERIALIZED VIEW recomputes them."""
    for mv in ("mv_dv01_by_currency_daily", "mv_cs01_by_issuer_daily"):
        # MV refresh is a long-running async job — fire and forget.
        try:
            out = _spark_exec(f"REFRESH MATERIALIZED VIEW {CATALOG}.{mv}")
            stmt_id = (out.get("statement_id") or "?")
            print(f"  ✓ kicked refresh of {mv} (async, statement_id={stmt_id[:12]}…)")
        except Exception as e:
            print(f"  ⚠ refresh of {mv} failed: {str(e)[:200]}")


def verify() -> None:
    print("\n=== Verification ===")
    rows = db_rows(
        f"SELECT fund_id, COUNT(*), SUM(CASE WHEN dv01 IS NOT NULL THEN 1 ELSE 0 END), "
        f"SUM(CASE WHEN cs01 IS NOT NULL THEN 1 ELSE 0 END) "
        f"FROM {CATALOG}.positions WHERE asset_class = 'Fixed Income' "
        f"GROUP BY fund_id ORDER BY fund_id"
    )
    for r in rows:
        print(f"  {r[0]:25}  total_FI={r[1]:>3}  with_dv01={r[2]:>3}  with_cs01={r[3]:>3}")


def main() -> int:
    print(f"Backfilling DV01/CS01 in {CATALOG}.positions")
    print(f"Profile: {PROFILE}  ·  Warehouse: {WAREHOUSE_ID}\n")

    # Positions table
    candidates = fetch_candidates()
    print(f"  positions: {len(candidates)} Fixed Income rows with NULL DV01")
    if candidates:
        assignments = [compute_assignment(c) for c in candidates]
        print("\n  Sample assignments:")
        for a in assignments[:5]:
            print(f"    {a['fund_id']:20} {a['ticker']:15} {a['maturity_bucket']:3} "
                  f"{a['currency']:3} {a['issuer_type']:9} dv01={a['dv01']:>12.0f} "
                  f"cs01={a['cs01']:>12.0f} issuer='{a['issuer']}'")
        if len(assignments) > 5:
            print(f"    ... and {len(assignments) - 5} more")
        print("\n  Updating positions…")
        update_positions(assignments)
    else:
        print("  (positions already complete)")

    # position_var_history — the MV-source. Recompute assignments from current
    # state so the backfill is idempotent.
    hist_candidates = fetch_history_candidates()
    print(f"\n  position_var_history: {len(hist_candidates)} (fund, ticker) "
          f"pairs need backfill (~{len(hist_candidates) * 252} daily rows)")
    if hist_candidates:
        hist_assignments = [compute_assignment(c) for c in hist_candidates]
        update_position_var_history(hist_assignments)
    else:
        print("  (history already complete)")

    print("\n  Refreshing materialized views…")
    refresh_materialized_views()

    verify()
    print("\nDone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
