"""Seed two Scotia-flavored synthetic portfolios into the Global Risk Cockpit
Delta tables — tailored for a Head of Market Risk demo at Scotiabank.

Funds added:
  SCOTIA_GBM_RATES   — GBM Global Rates Book   (~$680M, 12 positions, multi-CCY rates)
  SCOTIA_GBM_LATAM   — GBM LatAm Credit Book   (~$420M, 14 positions, EM sovereign + corp credit)

Positions populate the new dv01 / cs01 columns (sensitivity per +1bp shift).

Idempotent: also runs ALTER TABLE ADD COLUMN IF NOT EXISTS for dv01/cs01,
then DELETEs existing rows for these fund_ids before inserting.

Usage:
  python seed_scotia_funds.py
Profile: fevm-suresh   Warehouse: cf2f0bfeff1b2c61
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

random.seed(42)

PROFILE   = "fevm-suresh"
WAREHOUSE = "cf2f0bfeff1b2c61"
CATALOG   = "serverless_stable_suresh_catalog.cro_demo"
AS_OF     = date(2026, 5, 5)
UPDATED   = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def exec_sql(sql: str, wait: str = "50s") -> dict:
    out = _spark_exec(sql)
    state = out.get("status", {}).get("state")
    if state != "SUCCEEDED":
        raise RuntimeError(f"SQL failed: {out.get('status')}\nSQL: {sql[:500]}")
    return out


# ── Fund definitions ────────────────────────────────────────────────────────
# positions tuple:
# (ticker, asset_name, sub_class, region, weight_pct, dv01, cs01,
#  issuer, issuer_type, rating, maturity_bucket, currency, coupon)
FUNDS = [
    {
        "fund_id":      "SCOTIA_GBM_RATES",
        "fund_name":    "GBM Global Rates Book",
        "nav":          680_000_000.0,
        "daily_return": -0.00038,
        "ytd_return":   0.0312,
        "sharpe":       1.08,
        "max_drawdown": -0.041,
        "var_95_pct":   0.0086,
        "active_risk":  0.0094,
        "benchmark":    "Bloomberg Global Aggregate Treasuries",
        "positions": [
            # CAD govvies
            ("CAN-2Y",   "Canada Govt 2Y Note",   "Rates", "CA", 12.5,  18_500,    0,  "Government of Canada",         "Sovereign", "AAA",  "2Y",  "CAD", 3.50),
            ("CAN-5Y",   "Canada Govt 5Y Bond",   "Rates", "CA", 14.0,  42_300,    0,  "Government of Canada",         "Sovereign", "AAA",  "5Y",  "CAD", 3.25),
            ("CAN-10Y",  "Canada Govt 10Y Bond",  "Rates", "CA", 16.5,  78_400,    0,  "Government of Canada",         "Sovereign", "AAA",  "10Y", "CAD", 3.00),
            ("CAN-30Y",  "Canada Govt 30Y Bond",  "Rates", "CA",  6.0,  92_100,    0,  "Government of Canada",         "Sovereign", "AAA",  "30Y", "CAD", 2.75),
            # US treasuries
            ("UST-2Y",   "US Treasury 2Y",        "Rates", "US",  9.0,  14_200,    0,  "US Treasury",                  "Sovereign", "AA+",  "2Y",  "USD", 4.25),
            ("UST-10Y",  "US Treasury 10Y",       "Rates", "US", 11.0,  61_500,    0,  "US Treasury",                  "Sovereign", "AA+",  "10Y", "USD", 4.00),
            ("UST-30Y",  "US Treasury 30Y Bond",  "Rates", "US",  4.5,  88_700,    0,  "US Treasury",                  "Sovereign", "AA+",  "30Y", "USD", 4.00),
            # European + Asia
            ("DBR-10Y",  "German Bund 10Y",       "Rates", "EU",  7.5,  53_900,    0,  "Federal Republic of Germany",  "Sovereign", "AAA",  "10Y", "EUR", 2.50),
            ("UKT-10Y",  "UK Gilt 10Y",           "Rates", "UK",  5.0,  41_200,    0,  "UK Government",                "Sovereign", "AA",   "10Y", "GBP", 4.25),
            ("JGB-10Y",  "Japan JGB 10Y",         "Rates", "JP",  4.5,  27_800,    0,  "Government of Japan",          "Sovereign", "A+",   "10Y", "JPY", 1.10),
            # Swap spread positions
            ("CAD-5Y-SS",  "CAD 5Y Swap Spread",  "Rates", "CA",  4.5,  22_100,    0,  "Swap Spread",                  "Swap",      None,   "5Y",  "CAD", None),
            ("USD-10Y-SS", "USD 10Y Swap Spread", "Rates", "US",  5.0,  31_400,    0,  "Swap Spread",                  "Swap",      None,   "10Y", "USD", None),
        ],
        "limits": [
            ("Aggregate DV01 Limit",      "DV01",          800_000,  573_100),
            ("CAD Curve DV01 Limit",      "DV01",          300_000,  231_300),
            ("VaR 95% Limit",             "VaR",           7_000_000, 5_848_000),
            ("Stressed ES Limit",         "Stressed ES",   12_000_000, 9_840_000),
            ("Gross Leverage Limit",      "Leverage",      1.50,     1.21),
        ],
    },
    {
        "fund_id":      "SCOTIA_GBM_LATAM",
        "fund_name":    "GBM LatAm Credit Book",
        "nav":          420_000_000.0,
        "daily_return":  0.00084,
        "ytd_return":    0.0681,
        "sharpe":        1.34,
        "max_drawdown": -0.058,
        "var_95_pct":    0.0142,   # ~1.42% of NAV (higher; EM credit)
        "active_risk":   0.0186,
        "benchmark":    "JPM EMBI Global Diversified",
        "positions": [
            # USD sovereign EM
            ("MEX-10Y",  "Mexico USD Sovereign 10Y",   "Credit", "Mexico",     12.5, 28_400, 31_200,  "United Mexican States",         "Sovereign", "BBB",  "10Y", "USD", 4.50),
            ("BRA-10Y",  "Brazil USD Sovereign 10Y",   "Credit", "Brazil",     11.0, 25_100, 34_800,  "Federative Republic of Brazil", "Sovereign", "BB-",  "10Y", "USD", 5.625),
            ("COL-10Y",  "Colombia USD Sovereign 10Y", "Credit", "Colombia",    7.5, 16_800, 23_500,  "Republic of Colombia",          "Sovereign", "BB+",  "10Y", "USD", 4.125),
            ("CHL-10Y",  "Chile USD Sovereign 10Y",    "Credit", "Chile",       6.5, 14_900, 11_200,  "Republic of Chile",             "Sovereign", "A",    "10Y", "USD", 3.50),
            ("ARG-30Y",  "Argentina USD Sovereign 30Y","Credit", "Argentina",   4.0,  9_800, 38_400,  "Republic of Argentina",         "Sovereign", "CCC",  "30Y", "USD", 8.00),
            # EM corporates (state-owned + private)
            ("PEMEX-10Y","Pemex 10Y USD Senior",       "Credit", "Mexico",      6.0, 13_200, 19_700,  "Petróleos Mexicanos",           "Corporate", "BB",   "10Y", "USD", 6.50),
            ("PBR-10Y",  "Petrobras 10Y USD Senior",   "Credit", "Brazil",      5.5, 12_400, 17_900,  "Petrobras",                     "Corporate", "BB",   "10Y", "USD", 5.75),
            ("CODELCO",  "Codelco 10Y USD Senior",     "Credit", "Chile",       4.5,  9_600,  8_100,  "Codelco",                       "Corporate", "A",    "10Y", "USD", 4.25),
            # Canadian bank credit (cross-border DM exposure)
            ("RY-5Y",    "Royal Bank of Canada 5Y",    "Credit", "CA",          7.0,  8_100,  4_300,  "Royal Bank of Canada",          "Bank",      "AA",   "5Y",  "USD", 4.50),
            ("TD-5Y",    "TD Bank 5Y Senior",          "Credit", "CA",          6.0,  6_900,  3_700,  "Toronto-Dominion Bank",         "Bank",      "AA",   "5Y",  "USD", 4.375),
            ("BNS-10Y",  "Scotiabank 10Y Senior",      "Credit", "CA",          5.5, 11_200,  6_800,  "Bank of Nova Scotia",           "Bank",      "AA-",  "10Y", "USD", 4.625),
            # CDS hedges (long protection)
            ("CDX-EM-5Y","CDX EM 5Y Index (long prot)","Credit", "Global EM",  -3.5, -6_200,-18_400,  "CDX EM Index",                  "Index",     None,   "5Y",  "USD", None),
            ("ARG-CDS-5Y","Argentina CDS 5Y (long prot)","Credit","Argentina", -2.0, -3_100,-22_500,  "Argentina CDS",                 "Hedge",     None,   "5Y",  "USD", None),
            ("MEX-CDS-5Y","Mexico CDS 5Y (long prot)", "Credit", "Mexico",     -3.5, -7_800,-12_900,  "Mexico CDS",                    "Hedge",     None,   "5Y",  "USD", None),
        ],
        "limits": [
            ("Aggregate CS01 Limit",      "CS01",         220_000,  150_500),
            ("Single Issuer CS01 Limit",  "CS01",          50_000,   38_400),
            ("VaR 95% Limit",             "VaR",        7_500_000, 5_964_000),
            ("Stressed ES Limit",         "Stressed ES", 14_000_000,11_312_000),
            ("Argentina Concentration",   "Concentration",  0.08,    0.060),
        ],
    },
]


def _util_status(util: float) -> str:
    if util < 0.80: return "Normal"
    if util <= 1.00: return "Warning"
    return "Breach"


def _esc(s: str) -> str:
    return s.replace("'", "''")


def ensure_columns():
    """Idempotent ALTER TABLE — add new dimensional columns + drop NOT NULL on beta.
    Delta SQL does not support `ADD COLUMN IF NOT EXISTS`, so check first."""
    res = exec_sql(f"DESCRIBE TABLE {CATALOG}.positions")
    existing = {row[0].lower() for row in res["result"]["data_array"] if row and row[0]}
    new_cols = (
        ("dv01",            "DOUBLE"),
        ("cs01",            "DOUBLE"),
        ("quantity",        "DOUBLE"),
        ("issuer",          "STRING"),
        ("issuer_type",     "STRING"),  # Sovereign / Sub-sovereign / Corporate / Bank / Index / Hedge
        ("rating",          "STRING"),
        ("maturity_bucket", "STRING"),
        ("currency",        "STRING"),
        ("coupon",          "DOUBLE"),
    )
    for col, sqltype in new_cols:
        if col in existing:
            print(f"  positions.{col} already present — skip")
            continue
        print(f"  ALTER positions ADD {col} … ", end="", flush=True)
        exec_sql(f"ALTER TABLE {CATALOG}.positions ADD COLUMN {col} {sqltype}")
        print("ok")
    # Allow beta to be NULL for fixed-income positions
    print(f"  ALTER positions ALTER beta DROP NOT NULL … ", end="", flush=True)
    try:
        exec_sql(f"ALTER TABLE {CATALOG}.positions ALTER COLUMN beta DROP NOT NULL")
        print("ok")
    except RuntimeError as e:
        if "is already nullable" in str(e).lower() or "not_null" in str(e).lower():
            print("already nullable")
        else:
            raise


def delete_existing():
    fids = ", ".join(f"'{f['fund_id']}'" for f in FUNDS)
    for tbl in ("fund_metrics", "positions", "var_history", "risk_limits", "risk_limit_breaches"):
        sql = f"DELETE FROM {CATALOG}.{tbl} WHERE fund_id IN ({fids})"
        print(f"  DELETE {tbl} … ", end="", flush=True)
        exec_sql(sql)
        print("ok")


def build_fund_metrics_sql() -> str:
    values = []
    for f in FUNDS:
        daily_pnl = f["nav"] * f["daily_return"]
        daily_return_pct = f["daily_return"] * 100.0
        ytd_return_pct   = f["ytd_return"] * 100.0
        active_risk_pct  = f["active_risk"] * 100.0
        var_95_usd       = f["nav"] * f["var_95_pct"]
        row = (
            f"('{f['fund_id']}', '{_esc(f['fund_name'])}', "
            f"{f['nav']}, {daily_pnl:.2f}, {daily_return_pct:.4f}, "
            f"{ytd_return_pct:.4f}, {f['sharpe']}, {f['max_drawdown']}, "
            f"{var_95_usd:.2f}, {active_risk_pct:.4f}, "
            f"'{_esc(f['benchmark'])}', DATE'{AS_OF}', TIMESTAMP'{UPDATED}')"
        )
        values.append(row)
    return (
        f"INSERT INTO {CATALOG}.fund_metrics "
        f"(fund_id, fund_name, nav, daily_pnl, daily_return, ytd_return, "
        f"sharpe_ratio, max_drawdown, var_95, active_risk, benchmark, "
        f"as_of_date, updated_at) VALUES " + ", ".join(values)
    )


def _sql_str(s):
    return "NULL" if s is None else f"'{_esc(s)}'"


def _sql_num(x):
    return "NULL" if x is None else f"{x}"


def build_positions_sql() -> str:
    values = []
    for f in FUNDS:
        nav = f["nav"]
        ac  = "Fixed Income"
        for (tk, name, sub_ac, region, wt, dv01, cs01,
             issuer, issuer_type, rating, maturity_bucket, currency, coupon) in f["positions"]:
            mv = nav * (wt / 100.0)
            quantity    = round(mv / 1000.0)
            daily_pnl   = mv * random.gauss(0, 0.0028)
            unrealized  = mv * random.uniform(-0.05, 0.07)
            var_contrib = abs(mv) * random.uniform(0.0003, 0.0018)
            if wt < 0:
                daily_pnl   = -daily_pnl
                var_contrib *= 1.25
            sector = sub_ac
            row = (
                f"('{f['fund_id']}', '{_esc(tk)}', '{_esc(name)}', '{ac}', "
                f"'{_esc(sector)}', '{_esc(region)}', "
                f"{mv:.2f}, {wt:.4f}, {daily_pnl:.2f}, {unrealized:.2f}, "
                f"{var_contrib:.2f}, NULL, "
                f"{dv01}, {cs01}, {quantity}, "
                f"{_sql_str(issuer)}, {_sql_str(issuer_type)}, "
                f"{_sql_str(rating)}, {_sql_str(maturity_bucket)}, "
                f"{_sql_str(currency)}, {_sql_num(coupon)}, "
                f"DATE'{AS_OF}', TIMESTAMP'{UPDATED}')"
            )
            values.append(row)
    return (
        f"INSERT INTO {CATALOG}.positions "
        f"(fund_id, ticker, asset_name, asset_class, sector, region, "
        f"market_value, weight_pct, daily_pnl, unrealized_pnl, var_contribution, "
        f"beta, dv01, cs01, quantity, "
        f"issuer, issuer_type, rating, maturity_bucket, currency, coupon, "
        f"as_of_date, updated_at) VALUES " + ", ".join(values)
    )


def build_var_history_sql() -> list[str]:
    values = []
    for f in FUNDS:
        base_nav  = f["nav"] * 0.94
        base_var95 = f["nav"] * f["var_95_pct"]
        for day_offset in range(252):
            d = AS_OF - timedelta(days=252 - day_offset)
            base_nav *= (1 + random.gauss(0.00030, 0.0035))
            vol_regime = 1 + 0.25 * math.sin(day_offset / 31)
            var95  = base_var95 * vol_regime * random.uniform(0.90, 1.10)
            var99  = var95 * random.uniform(1.45, 1.65)
            cvar95 = var95 * random.uniform(1.20, 1.40)   # ≈ ES 97.5
            cvar99 = var99 * random.uniform(1.15, 1.30)
            row = (
                f"('{f['fund_id']}', DATE'{d}', "
                f"{var95:.2f}, {var99:.2f}, {cvar95:.2f}, {cvar99:.2f}, "
                f"{base_nav:.2f}, 'Historical')"
            )
            values.append(row)
    chunks, BATCH = [], 100
    for i in range(0, len(values), BATCH):
        chunks.append(
            f"INSERT INTO {CATALOG}.var_history "
            f"(fund_id, calc_date, var_95, var_99, cvar_95, cvar_99, "
            f"portfolio_value, method) VALUES " + ", ".join(values[i:i+BATCH])
        )
    return chunks


def build_risk_limits_sql() -> str:
    values = []
    for f in FUNDS:
        for (lname, ltype, lval, cval) in f["limits"]:
            util   = cval / lval if lval else 0
            status = _util_status(util)
            row = (
                f"('{f['fund_id']}', '{_esc(lname)}', '{_esc(ltype)}', "
                f"{lval}, {cval}, {util:.6f}, '{status}', "
                f"DATE'{AS_OF}', TIMESTAMP'{UPDATED}')"
            )
            values.append(row)
    return (
        f"INSERT INTO {CATALOG}.risk_limits "
        f"(fund_id, limit_name, limit_type, limit_value, current_value, "
        f"utilization_pct, status, effective_date, updated_at) VALUES "
        + ", ".join(values)
    )


def main():
    print("=== Seeding Scotia portfolios: SCOTIA_GBM_RATES, SCOTIA_GBM_LATAM ===")
    print("→ Ensuring dv01/cs01 columns exist on positions …")
    ensure_columns()

    print("→ Deleting any existing rows for these fund_ids …")
    delete_existing()

    print("→ INSERT fund_metrics …", end=" ", flush=True)
    exec_sql(build_fund_metrics_sql()); print("ok")

    print("→ INSERT positions …",    end=" ", flush=True)
    exec_sql(build_positions_sql()); print("ok")

    print("→ INSERT var_history (batched) …", end=" ", flush=True)
    for chunk in build_var_history_sql():
        exec_sql(chunk)
    print("ok")

    print("→ INSERT risk_limits …", end=" ", flush=True)
    exec_sql(build_risk_limits_sql()); print("ok")

    print("\nVerification counts:")
    fids_csv = "'SCOTIA_GBM_RATES','SCOTIA_GBM_LATAM'"
    res = exec_sql(
        f"SELECT 'fund_metrics' AS t, COUNT(*) AS n FROM {CATALOG}.fund_metrics WHERE fund_id IN ({fids_csv}) "
        f"UNION ALL SELECT 'positions',   COUNT(*) FROM {CATALOG}.positions   WHERE fund_id IN ({fids_csv}) "
        f"UNION ALL SELECT 'var_history', COUNT(*) FROM {CATALOG}.var_history WHERE fund_id IN ({fids_csv}) "
        f"UNION ALL SELECT 'risk_limits', COUNT(*) FROM {CATALOG}.risk_limits WHERE fund_id IN ({fids_csv})"
    )
    for row in res["result"]["data_array"]:
        print(f"  {row[0]:15s} {row[1]}")


if __name__ == "__main__":
    main()
