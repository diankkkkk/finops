"""Seed two Fixed Income portfolios (US_CORE_AGG, GLOBAL_CREDIT_OPP) into the
Global Risk Cockpit Delta tables.

Idempotent: DELETE existing rows for these fund_ids before inserting.

Tables touched:
  fund_metrics, positions, var_history, risk_limits

Usage:
  python seed_fi_funds.py
Profile: fevm-suresh  Warehouse: cf2f0bfeff1b2c61
"""
from __future__ import annotations
import json
import math
import random
import subprocess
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

random.seed(17)

PROFILE = "fevm-suresh"
WAREHOUSE = "cf2f0bfeff1b2c61"
CATALOG = "serverless_stable_suresh_catalog.cro_demo"
AS_OF = date(2026, 4, 22)
UPDATED = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def exec_sql(sql: str, wait: str = "50s") -> dict:
    out = _spark_exec(sql)
    state = out.get("status", {}).get("state")
    if state != "SUCCEEDED":
        raise RuntimeError(f"SQL failed: {out.get('status')}\nSQL: {sql[:500]}")
    return out


# ── Fund definitions ────────────────────────────────────────────────────────
FUNDS = [
    {
        "fund_id": "US_CORE_AGG",
        "fund_name": "US Core Aggregate Bond Fund",
        "nav": 521_400_000.0,
        "daily_return": 0.00042,
        "ytd_return": 0.0295,
        "sharpe": 0.92,
        "max_drawdown": -0.048,
        "var_95_pct": 0.0078,
        "active_risk": 0.0134,
        "benchmark": "Bloomberg US Aggregate",
        # (ticker, name, sector, region, wt_pct, beta)
        "positions": [
            ("UST2Y",     "US Treasury 2Y",               "Sovereign",   "NA",   5.5,  0.02),
            ("UST5Y",     "US Treasury 5Y",               "Sovereign",   "NA",   7.0,  0.05),
            ("UST10Y",    "US Treasury 10Y",              "Sovereign",   "NA",   8.5,  0.09),
            ("UST30Y",    "US Treasury 30Y",              "Sovereign",   "NA",   5.5,  0.15),
            ("TIPS10Y",   "US Treasury TIPS 10Y",         "Sovereign",   "NA",   4.0,  0.07),
            ("FNMA30_55", "FNMA MBS 30Y 5.5% 2054",       "Agency MBS",  "NA",   9.5,  0.12),
            ("FNMA15_45", "FNMA MBS 15Y 4.5% 2039",       "Agency MBS",  "NA",   4.5,  0.08),
            ("GNMA30_60", "GNMA MBS 30Y 6.0% 2054",       "Agency MBS",  "NA",   4.0,  0.11),
            ("FHLB5Y",    "FHLB Agency Note 5Y",          "Agency",      "NA",   3.0,  0.06),
            ("MSFT33",    "Microsoft Corp 3.90% 2033",    "Corporate IG","NA",   3.2,  0.18),
            ("AAPL31",    "Apple Inc 3.25% 2031",         "Corporate IG","NA",   2.6,  0.17),
            ("JPM34",     "JPMorgan Chase 4.20% 2034",    "Corporate IG","NA",   3.0,  0.22),
            ("BAC29",     "Bank of America 3.85% 2029",   "Corporate IG","NA",   2.8,  0.20),
            ("BRK33",     "Berkshire Hathaway 3.55% 2033","Corporate IG","NA",   2.4,  0.16),
            ("JNJ30",     "Johnson & Johnson 3.50% 2030", "Corporate IG","NA",   2.2,  0.14),
            ("VZ32",      "Verizon Comm 4.10% 2032",      "Corporate IG","NA",   2.4,  0.21),
            ("XOM31",     "Exxon Mobil 3.60% 2031",       "Corporate IG","NA",   2.2,  0.18),
            ("WFC30",     "Wells Fargo 3.95% 2030",       "Corporate IG","NA",   2.3,  0.20),
            ("T32",       "AT&T Inc 4.25% 2032",          "Corporate IG","NA",   2.2,  0.23),
            ("CMBS_A",    "CMBS A-Tranche 10Y",           "Securitized", "NA",   4.2,  0.13),
            ("ABS_AUTO",  "Auto ABS AAA 3Y",              "Securitized", "NA",   3.0,  0.08),
            ("UST_BILL3M","US Treasury Bill 3M (cash)",   "Cash",        "NA",   3.5,  0.01),
            ("AGG_TAIL",  "Bloomberg Agg Diversified Tail","Corporate IG","NA",  14.5,  0.15),
        ],
        # Factor risk profile
        "factor_risk": {
            "benchmark_label": "Bloomberg US Agg",
            "total_risk": 5.21,
            "active_risk": 1.34,
            "sharpe": 0.92,
            "info_ratio": 0.38,
            "beta": 0.98,
            "factor_groups": [
                {"group": "Rates",      "risk": 4.18, "contribution_pct": 62.1, "active_risk": 0.82, "systematic": True},
                {"group": "Credit",     "risk": 1.74, "contribution_pct": 15.4, "active_risk": 0.54, "systematic": True},
                {"group": "Carry",      "risk": 0.91, "contribution_pct": 6.2,  "active_risk": 0.28, "systematic": True},
                {"group": "Curve",      "risk": 1.12, "contribution_pct": 8.9,  "active_risk": 0.43, "systematic": True},
                {"group": "Convexity",  "risk": 0.61, "contribution_pct": 4.2,  "active_risk": 0.19, "systematic": True},
                {"group": "Specific",   "risk": 0.48, "contribution_pct": 3.2,  "active_risk": 0.14, "systematic": False},
            ],
            "style_exposures": [
                {"factor": "Duration (yrs)",    "portfolio":  6.20, "benchmark":  6.10, "active":  0.10},
                {"factor": "Spread Duration",   "portfolio":  3.40, "benchmark":  3.20, "active":  0.20},
                {"factor": "Credit Quality",    "portfolio":  0.18, "benchmark":  0.22, "active": -0.04},
                {"factor": "Curve Slope (2s10s)","portfolio": 0.35, "benchmark":  0.30, "active":  0.05},
                {"factor": "Convexity",         "portfolio": -0.12, "benchmark": -0.10, "active": -0.02},
                {"factor": "Carry (OAS)",       "portfolio":  0.92, "benchmark":  0.78, "active":  0.14},
                {"factor": "Liquidity",         "portfolio":  0.88, "benchmark":  0.90, "active": -0.02},
            ],
            "mctr": [
                {"ticker": "UST10Y",    "asset_class": "Fixed Income", "mctr": 0.42, "risk_contribution": 1.84},
                {"ticker": "UST30Y",    "asset_class": "Fixed Income", "mctr": 0.58, "risk_contribution": 1.62},
                {"ticker": "FNMA30_55", "asset_class": "Fixed Income", "mctr": 0.38, "risk_contribution": 1.54},
                {"ticker": "UST5Y",     "asset_class": "Fixed Income", "mctr": 0.28, "risk_contribution": 1.12},
                {"ticker": "JPM34",     "asset_class": "Fixed Income", "mctr": 0.24, "risk_contribution": 0.87},
                {"ticker": "GNMA30_60", "asset_class": "Fixed Income", "mctr": 0.34, "risk_contribution": 0.76},
                {"ticker": "VZ32",      "asset_class": "Fixed Income", "mctr": 0.22, "risk_contribution": 0.58},
                {"ticker": "TIPS10Y",   "asset_class": "Fixed Income", "mctr": 0.18, "risk_contribution": 0.42},
            ],
        },
        # Benchmark overrides per BENCHMARKS (active_risk, info_ratio, beta vs each)
        "bm_overrides": {
            "MSCI_WORLD":    (19.84, 0.08,  0.14),
            "SP500":         (20.12, 0.07,  0.12),
            "MSCI_ACWI":     (19.42, 0.09,  0.15),
            "MSCI_EM":       (21.03, 0.05,  0.08),
            "NASDAQ100":     (22.54, 0.04,  0.09),
            "RUSSELL2000":   (21.87, 0.05,  0.11),
            "BLOOMBERG_AGG": (1.34,  0.38,  0.98),
            "FTSE100":       (19.73, 0.07,  0.13),
            "EURO_STOXX50":  (20.12, 0.06,  0.12),
            "NIKKEI225":     (20.84, 0.05,  0.10),
        },
        # Risk limits (5) — limit_name, limit_type, limit_value, current_value
        "limits": [
            ("Portfolio VaR 99% 1-Day",   "VaR",           0.015, 0.0104),
            ("Single Name Concentration", "Concentration", 0.05,  0.032),
            ("Sector Exposure Limit",     "Sector",        0.35,  0.285),
            ("Gross Leverage Limit",      "Leverage",      1.1,   1.02),
            ("Portfolio Duration Limit",  "Duration",      7.5,   6.2),
        ],
    },
    {
        "fund_id": "GLOBAL_CREDIT_OPP",
        "fund_name": "Global Credit Opportunities Fund",
        "nav": 284_700_000.0,
        "daily_return": 0.00078,
        "ytd_return": 0.0580,
        "sharpe": 1.24,
        "max_drawdown": -0.069,
        "var_95_pct": 0.0143,
        "active_risk": 0.0321,
        "benchmark": "Bloomberg Global HY",
        "positions": [
            ("UST5Y",        "US Treasury 5Y (hedge)",          "Sovereign",     "NA",     7.5,  0.05),
            ("T32",          "AT&T Inc 4.25% 2032",             "Corporate IG",  "NA",     3.8,  0.23),
            ("F30HY",        "Ford Motor 6.95% 2030",           "Corporate HY",  "NA",     5.2,  0.42),
            ("CHTR32HY",     "Charter Comm 6.50% 2032",         "Corporate HY",  "NA",     4.8,  0.38),
            ("OXY30HY",      "Occidental Petroleum 7.50% 2030", "Corporate HY",  "NA",     4.2,  0.45),
            ("DISH28HY",     "DISH DBS 7.75% 2028",             "Corporate HY",  "NA",     3.5,  0.52),
            ("CCL30HY",      "Carnival Corp 7.625% 2030",       "Corporate HY",  "NA",     3.8,  0.48),
            ("ALLY31HY",     "Ally Financial 6.25% 2031",       "Corporate HY",  "NA",     3.2,  0.36),
            ("NFLX30HY",     "Netflix Inc 5.875% 2030",         "Corporate HY",  "NA",     4.0,  0.34),
            ("TDG_TLB",      "TransDigm Term Loan B",           "Bank Loans",    "NA",     4.2,  0.31),
            ("COT_TLB",      "Cotiviti Term Loan B",            "Bank Loans",    "NA",     3.6,  0.33),
            ("ASUR_TLB",     "Asurion Term Loan B",             "Bank Loans",    "NA",     3.0,  0.30),
            ("BRAZIL33",     "Brazil Sovereign 4.75% 2033",     "EM Sovereign",  "LATAM",  5.5,  0.58),
            ("MEXICO34",     "Mexico Sovereign 4.40% 2034",     "EM Sovereign",  "LATAM",  4.2,  0.46),
            ("INDO33",       "Indonesia Sovereign 4.85% 2033",  "EM Sovereign",  "APAC",   3.6,  0.52),
            ("PBR32",        "Petrobras 6.50% 2032",            "EM Corporate",  "LATAM",  3.6,  0.64),
            ("PEMEX32",      "Pemex 6.875% 2032",               "EM Corporate",  "LATAM",  3.0,  0.72),
            ("CDX_HY_SHORT", "CDX.HY Protection Buyer",         "Derivatives",   "NA",    -2.5, -0.85),
            ("JPM_PREF",     "JPMorgan Preferred 5.875%",       "Preferred",     "NA",     3.8,  0.28),
            ("DB_AT1",       "Deutsche Bank AT1 CoCo 7.5%",     "Preferred",     "EMEA",   5.2,  0.55),
            ("UST_BILL3M",   "US Treasury Bill 3M (cash)",      "Cash",          "NA",     3.0,  0.01),
            ("HY_TAIL",      "Global HY Diversified Tail",      "Corporate HY",  "NA",    19.3,  0.40),
        ],
        "factor_risk": {
            "benchmark_label": "Bloomberg Global HY",
            "total_risk": 8.74,
            "active_risk": 3.21,
            "sharpe": 1.24,
            "info_ratio": 0.82,
            "beta": 0.71,
            "factor_groups": [
                {"group": "Rates",      "risk": 2.14, "contribution_pct": 14.8, "active_risk": 0.62, "systematic": True},
                {"group": "Credit",     "risk": 5.87, "contribution_pct": 54.3, "active_risk": 2.14, "systematic": True},
                {"group": "Carry",      "risk": 2.43, "contribution_pct": 11.2, "active_risk": 0.94, "systematic": True},
                {"group": "EM / FX",    "risk": 2.87, "contribution_pct": 9.8,  "active_risk": 1.21, "systematic": True},
                {"group": "Convexity",  "risk": 0.74, "contribution_pct": 2.4,  "active_risk": 0.28, "systematic": True},
                {"group": "Specific",   "risk": 2.98, "contribution_pct": 7.5,  "active_risk": 1.12, "systematic": False},
            ],
            "style_exposures": [
                {"factor": "Duration (yrs)",    "portfolio":  4.10, "benchmark":  4.30, "active": -0.20},
                {"factor": "Spread Duration",   "portfolio":  5.20, "benchmark":  4.80, "active":  0.40},
                {"factor": "Credit Quality",    "portfolio": -0.35, "benchmark": -0.28, "active": -0.07},
                {"factor": "Curve Slope (2s10s)","portfolio": 0.22, "benchmark":  0.28, "active": -0.06},
                {"factor": "EM Exposure",       "portfolio":  0.31, "benchmark":  0.08, "active":  0.23},
                {"factor": "Carry (OAS)",       "portfolio":  4.15, "benchmark":  3.80, "active":  0.35},
                {"factor": "Liquidity",         "portfolio":  0.52, "benchmark":  0.68, "active": -0.16},
            ],
            "mctr": [
                {"ticker": "DB_AT1",      "asset_class": "Fixed Income", "mctr": 0.68, "risk_contribution": 2.14},
                {"ticker": "F30HY",       "asset_class": "Fixed Income", "mctr": 0.54, "risk_contribution": 1.87},
                {"ticker": "BRAZIL33",    "asset_class": "Fixed Income", "mctr": 0.58, "risk_contribution": 1.76},
                {"ticker": "CHTR32HY",    "asset_class": "Fixed Income", "mctr": 0.48, "risk_contribution": 1.54},
                {"ticker": "OXY30HY",     "asset_class": "Fixed Income", "mctr": 0.52, "risk_contribution": 1.42},
                {"ticker": "PEMEX32",     "asset_class": "Fixed Income", "mctr": 0.64, "risk_contribution": 1.31},
                {"ticker": "PBR32",       "asset_class": "Fixed Income", "mctr": 0.58, "risk_contribution": 1.24},
                {"ticker": "CDX_HY_SHORT","asset_class": "Derivatives",  "mctr": -0.32,"risk_contribution": -0.84},
            ],
        },
        "bm_overrides": {
            "MSCI_WORLD":    (14.52, 0.18,  0.32),
            "SP500":         (15.21, 0.16,  0.29),
            "MSCI_ACWI":     (14.12, 0.19,  0.33),
            "MSCI_EM":       (11.84, 0.26,  0.42),
            "NASDAQ100":     (17.42, 0.11,  0.21),
            "RUSSELL2000":   (13.74, 0.21,  0.38),
            "BLOOMBERG_AGG": (5.82,  0.48,  0.54),
            "FTSE100":       (13.92, 0.20,  0.35),
            "EURO_STOXX50":  (14.32, 0.18,  0.31),
            "NIKKEI225":     (15.63, 0.14,  0.24),
        },
        "limits": [
            ("Portfolio VaR 99% 1-Day",   "VaR",           0.030, 0.0238),
            ("Single Name Concentration", "Concentration", 0.075, 0.052),
            ("Sector Exposure Limit",     "Sector",        0.45,  0.398),
            ("Gross Leverage Limit",      "Leverage",      1.25,  1.18),
            ("Portfolio Duration Limit",  "Duration",      6.0,   4.1),
        ],
    },
]


def _util_status(util: float) -> str:
    if util < 0.80:
        return "Normal"
    if util <= 1.00:
        return "Warning"
    return "Breach"


def _esc(s: str) -> str:
    return s.replace("'", "''")


def build_fund_metrics_sql() -> str:
    # Note: existing app data uses percent units for daily_return/ytd_return/active_risk
    # and dollar units for var_95 (not decimals, despite the schema comment).
    values = []
    for f in FUNDS:
        daily_pnl = f["nav"] * f["daily_return"]
        daily_return_pct = f["daily_return"] * 100.0
        ytd_return_pct = f["ytd_return"] * 100.0
        active_risk_pct = f["active_risk"] * 100.0
        var_95_usd = f["nav"] * f["var_95_pct"]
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


def build_positions_sql() -> str:
    # Note: existing convention: weight_pct in percent units (5.5 = 5.5%),
    # var_contribution in USD (not decimal of NAV).
    values = []
    for f in FUNDS:
        nav = f["nav"]
        for (tk, name, sector, region, wt, beta) in f["positions"]:
            mv = nav * (wt / 100.0)
            weight_pct_value = wt                     # already percent units
            daily_pnl = mv * random.gauss(0, 0.0025)  # FI: smaller daily moves
            unrealized = mv * random.uniform(-0.04, 0.06)
            # var_contribution in USD: ~0.02%-0.15% of position MV
            var_contrib_usd = abs(mv) * random.uniform(0.0002, 0.0015)
            if wt < 0:
                daily_pnl = -daily_pnl
                var_contrib_usd *= 1.2
            row = (
                f"('{f['fund_id']}', '{_esc(tk)}', '{_esc(name)}', 'Fixed Income', "
                f"'{_esc(sector)}', '{_esc(region)}', "
                f"{mv:.2f}, {weight_pct_value:.4f}, {daily_pnl:.2f}, {unrealized:.2f}, "
                f"{var_contrib_usd:.2f}, {beta}, DATE'{AS_OF}', TIMESTAMP'{UPDATED}')"
            )
            values.append(row)
    return (
        f"INSERT INTO {CATALOG}.positions "
        f"(fund_id, ticker, asset_name, asset_class, sector, region, "
        f"market_value, weight_pct, daily_pnl, unrealized_pnl, var_contribution, "
        f"beta, as_of_date, updated_at) VALUES " + ", ".join(values)
    )


def build_var_history_sql() -> str:
    """252 business days per fund."""
    values = []
    for f in FUNDS:
        base_nav = f["nav"] * 0.92          # started ~8% lower a year ago
        base_var95 = f["nav"] * f["var_95_pct"]
        for day_offset in range(252):
            d = AS_OF - timedelta(days=252 - day_offset)
            base_nav *= (1 + random.gauss(0.00025, 0.003))   # gentler FI drift
            vol_regime = 1 + 0.22 * math.sin(day_offset / 28)
            var95 = base_var95 * vol_regime * random.uniform(0.92, 1.08)
            var99 = var95 * random.uniform(1.45, 1.65)
            cvar95 = var95 * random.uniform(1.20, 1.40)
            cvar99 = var99 * random.uniform(1.15, 1.30)
            # var_95/var_99/cvar_* stored in USD (match existing convention)
            row = (
                f"('{f['fund_id']}', DATE'{d}', "
                f"{var95:.2f}, {var99:.2f}, "
                f"{cvar95:.2f}, {cvar99:.2f}, "
                f"{base_nav:.2f}, 'Parametric')"
            )
            values.append(row)
    # Chunk to stay under SQL size limit
    chunks = []
    BATCH = 100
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
            util = cval / lval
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


def delete_existing():
    fids = ", ".join(f"'{f['fund_id']}'" for f in FUNDS)
    for tbl in ("fund_metrics", "positions", "var_history", "risk_limits", "risk_limit_breaches"):
        sql = f"DELETE FROM {CATALOG}.{tbl} WHERE fund_id IN ({fids})"
        print(f"  DELETE {tbl} … ", end="", flush=True)
        exec_sql(sql)
        print("ok")


def main():
    print("=== Seeding FI portfolios: US_CORE_AGG, GLOBAL_CREDIT_OPP ===")
    print("→ Deleting any existing rows for these fund_ids …")
    delete_existing()

    print("→ INSERT fund_metrics …", end=" ", flush=True)
    exec_sql(build_fund_metrics_sql())
    print("ok")

    print("→ INSERT positions …", end=" ", flush=True)
    exec_sql(build_positions_sql())
    print("ok")

    print("→ INSERT var_history (batched) …", end=" ", flush=True)
    for chunk in build_var_history_sql():
        exec_sql(chunk)
    print("ok")

    print("→ INSERT risk_limits …", end=" ", flush=True)
    exec_sql(build_risk_limits_sql())
    print("ok")

    print("\nVerification counts:")
    res = exec_sql(
        f"SELECT 'fund_metrics' AS t, COUNT(*) AS n FROM {CATALOG}.fund_metrics WHERE fund_id IN ('US_CORE_AGG','GLOBAL_CREDIT_OPP') "
        f"UNION ALL SELECT 'positions',      COUNT(*) FROM {CATALOG}.positions      WHERE fund_id IN ('US_CORE_AGG','GLOBAL_CREDIT_OPP') "
        f"UNION ALL SELECT 'var_history',    COUNT(*) FROM {CATALOG}.var_history    WHERE fund_id IN ('US_CORE_AGG','GLOBAL_CREDIT_OPP') "
        f"UNION ALL SELECT 'risk_limits',    COUNT(*) FROM {CATALOG}.risk_limits    WHERE fund_id IN ('US_CORE_AGG','GLOBAL_CREDIT_OPP')"
    )
    for row in res["result"]["data_array"]:
        print(f"  {row[0]:15s} {row[1]}")


if __name__ == "__main__":
    main()
