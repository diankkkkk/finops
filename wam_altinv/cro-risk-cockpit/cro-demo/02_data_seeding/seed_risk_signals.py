"""Seed `risk_signals` — pre-calculated AI-driven alerts tied to portfolio impact.

Signal types modeled (per Patrick Chan's feedback — generic + relatable, focused
on macro events with mapped dollar impact):
  - Rate shock      : "+50bp 10Y move → est −$2.41M on book"
  - Curve flatten   : "2s10s flattening 18bp → est −$840K"
  - Sovereign event : "Mexico downgrade outlook → $52.5M MEX-10Y exposed"
  - Sector signal   : "EM Credit risk-off → est −$2.0M on LATAM book"
  - News-driven     : "Pemex bond spread widens 25bp → est −$331K on PEMEX-10Y"

Each signal references affected positions and a calculated dollar impact —
the difference between "we have alerts" and "we have alerts grounded in
position-level dollar exposure."

Idempotent: TRUNCATE + INSERT.

Usage:
  python seed_risk_signals.py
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

random.seed(7)

PROFILE   = "fevm-suresh"
WAREHOUSE = "cf2f0bfeff1b2c61"
CATALOG   = "serverless_stable_suresh_catalog.cro_demo"
TABLE     = f"{CATALOG}.risk_signals"
NOW_UTC   = datetime.now(timezone.utc)


def exec_sql(sql: str, wait: str = "50s") -> dict:
    out = _spark_exec(sql)
    state = out.get("status", {}).get("state")
    if state != "SUCCEEDED":
        raise RuntimeError(f"SQL failed: {out.get('status')}\nSQL: {sql[:300]}")
    return out


def ensure_table():
    print("→ CREATE TABLE IF NOT EXISTS risk_signals …")
    exec_sql(f"""
        CREATE TABLE IF NOT EXISTS {TABLE} (
            signal_id              STRING NOT NULL,
            fund_id                STRING NOT NULL,
            signal_type            STRING NOT NULL,
            severity               STRING NOT NULL,
            headline               STRING NOT NULL,
            source_event           STRING,
            source_kind            STRING,
            calculated_impact_usd  DOUBLE,
            impact_direction       STRING,
            affected_positions     STRING,
            affected_count         INT,
            valid_at               TIMESTAMP NOT NULL,
            generated_by           STRING,
            generated_at           TIMESTAMP NOT NULL,
            acknowledged           BOOLEAN
        ) USING DELTA
    """)
    print("  ok")


def truncate_table():
    print("→ TRUNCATE risk_signals …")
    exec_sql(f"DELETE FROM {TABLE}")
    print("  ok")


def _esc(s):
    return "NULL" if s is None else "'" + str(s).replace("'", "''") + "'"


def _num(x):
    if x is None: return "NULL"
    return f"{float(x)}"


# Pre-computed signals — these would be generated nightly by a Lakeflow Job
# in production (combining curve scenarios + news_sentiment + position-level
# DV01/CS01 lookup). For the demo, they're seeded directly.
SIGNALS = [
    # ── SCOTIA_GBM_RATES — multi-currency rates book ──────────────────────
    {
        "fund_id": "SCOTIA_GBM_RATES",
        "signal_type": "rate_shock",
        "severity": "warning",
        "headline": "Fed hawkish pivot risk: +50bp parallel shift on USD curve",
        "source_event": "FOMC minutes signal restrictive bias; dot plot revised higher",
        "source_kind": "macro",
        "calculated_impact_usd": -2_410_000,
        "impact_direction": "loss",
        "affected_tickers": ["UST-2Y", "UST-10Y", "UST-30Y", "USD-10Y-SS"],
    },
    {
        "fund_id": "SCOTIA_GBM_RATES",
        "signal_type": "curve_steepener",
        "severity": "info",
        "headline": "2s10s steepener: 18bp move → +$840K on long-end exposure",
        "source_event": "BoC pause + inflation data → bull steepening expected",
        "source_kind": "macro",
        "calculated_impact_usd": 840_000,
        "impact_direction": "gain",
        "affected_tickers": ["CAN-10Y", "CAN-30Y"],
    },
    {
        "fund_id": "SCOTIA_GBM_RATES",
        "signal_type": "fx_basis",
        "severity": "info",
        "headline": "JPY swap basis widens: ¥250M JGB-10Y exposure flagged",
        "source_event": "BoJ yield-curve control adjustment speculation",
        "source_kind": "macro",
        "calculated_impact_usd": -180_000,
        "impact_direction": "loss",
        "affected_tickers": ["JGB-10Y"],
    },
    {
        "fund_id": "SCOTIA_GBM_RATES",
        "signal_type": "limit_proximity",
        "severity": "warning",
        "headline": "Aggregate DV01 at 72% of limit — 2 trades from breach band",
        "source_event": "Internal limit framework",
        "source_kind": "internal",
        "calculated_impact_usd": None,
        "impact_direction": None,
        "affected_tickers": [],
    },

    # ── SCOTIA_GBM_LATAM — EM credit book ────────────────────────────────
    {
        "fund_id": "SCOTIA_GBM_LATAM",
        "signal_type": "sovereign_credit",
        "severity": "critical",
        "headline": "Mexico ratings outlook revised negative — $52.5M MEX-10Y exposed",
        "source_event": "S&P shifts Mexico outlook to negative on fiscal trajectory concerns",
        "source_kind": "rating_action",
        "calculated_impact_usd": -1_840_000,
        "impact_direction": "loss",
        "affected_tickers": ["MEX-10Y", "PEMEX-10Y", "MEX-CDS-5Y"],
    },
    {
        "fund_id": "SCOTIA_GBM_LATAM",
        "signal_type": "sector_signal",
        "severity": "warning",
        "headline": "EM Credit risk-off: spreads wider 18bp YTD → est −$2.0M on book",
        "source_event": "DXY rally + Treasury volatility = textbook EM risk-off pattern",
        "source_kind": "macro",
        "calculated_impact_usd": -2_010_000,
        "impact_direction": "loss",
        "affected_tickers": ["MEX-10Y", "BRA-10Y", "COL-10Y", "ARG-30Y", "PEMEX-10Y", "PBR-10Y"],
    },
    {
        "fund_id": "SCOTIA_GBM_LATAM",
        "signal_type": "issuer_news",
        "severity": "warning",
        "headline": "Petrobras Q1 earnings miss → spread widens 25bp on PBR-10Y",
        "source_event": "Reuters: Petrobras EBITDA misses consensus; capex guidance raised",
        "source_kind": "earnings",
        "calculated_impact_usd": -331_000,
        "impact_direction": "loss",
        "affected_tickers": ["PBR-10Y"],
    },
    {
        "fund_id": "SCOTIA_GBM_LATAM",
        "signal_type": "hedge_efficacy",
        "severity": "info",
        "headline": "CDS hedge ratio: 84% of net long exposure — tracking vs target band",
        "source_event": "Internal hedge framework",
        "source_kind": "internal",
        "calculated_impact_usd": None,
        "impact_direction": None,
        "affected_tickers": ["CDX-EM-5Y", "ARG-CDS-5Y", "MEX-CDS-5Y"],
    },
    {
        "fund_id": "SCOTIA_GBM_LATAM",
        "signal_type": "argentina_event",
        "severity": "critical",
        "headline": "Argentina IMF program risk: ARG-30Y CCC at risk of CC",
        "source_event": "IMF mission delayed; program disbursement at risk",
        "source_kind": "rating_action",
        "calculated_impact_usd": -680_000,
        "impact_direction": "loss",
        "affected_tickers": ["ARG-30Y", "ARG-CDS-5Y"],
    },
]


def build_inserts() -> list[str]:
    """Each signal becomes one INSERT row, with affected positions joined to a JSON string."""
    rows = []
    valid_at_iso  = NOW_UTC.strftime("%Y-%m-%d %H:%M:%S")
    generated_iso = (NOW_UTC - timedelta(hours=random.randint(1, 12))).strftime("%Y-%m-%d %H:%M:%S")
    for s in SIGNALS:
        sid     = "sig-" + uuid.uuid4().hex[:12]
        affected = json.dumps(s["affected_tickers"])
        row = (
            f"({_esc(sid)}, {_esc(s['fund_id'])}, {_esc(s['signal_type'])}, "
            f"{_esc(s['severity'])}, {_esc(s['headline'])}, "
            f"{_esc(s.get('source_event'))}, {_esc(s.get('source_kind'))}, "
            f"{_num(s.get('calculated_impact_usd'))}, "
            f"{_esc(s.get('impact_direction'))}, "
            f"{_esc(affected)}, {len(s['affected_tickers'])}, "
            f"TIMESTAMP'{valid_at_iso}', "
            f"'lakeflow-job:risk-signals-nightly', "
            f"TIMESTAMP'{generated_iso}', "
            f"FALSE)"
        )
        rows.append(row)
    return rows


def main():
    print(f"=== Seeding {TABLE} ===")
    ensure_table()
    truncate_table()
    rows = build_inserts()
    cols = (
        "signal_id, fund_id, signal_type, severity, headline, source_event, "
        "source_kind, calculated_impact_usd, impact_direction, affected_positions, "
        "affected_count, valid_at, generated_by, generated_at, acknowledged"
    )
    print(f"→ INSERT {len(rows)} signals …")
    exec_sql(f"INSERT INTO {TABLE} ({cols}) VALUES " + ", ".join(rows))
    print("  ok")

    res = exec_sql(
        f"SELECT fund_id, severity, COUNT(*) AS n, "
        f"  ROUND(SUM(COALESCE(calculated_impact_usd, 0)), 0) AS total_impact "
        f"FROM {TABLE} GROUP BY fund_id, severity ORDER BY fund_id, severity"
    )
    print("\nVerification:")
    print(f"  {'fund':<22} {'severity':<10} {'n':>3} {'total impact':>15}")
    for r in res["result"]["data_array"]:
        impact = f"${float(r[3]):,.0f}" if r[3] else "—"
        print(f"  {r[0]:<22} {r[1]:<10} {r[2]:>3} {impact:>15}")


if __name__ == "__main__":
    main()
