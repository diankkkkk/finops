# Databricks notebook source
import os
"""
Self-contained data generation for the Fund Operations Demo
(Buy-Side Office of the CFO — PRD 1: NAV, Reconciliation & Performance Attribution).

Firm: Summit Harbor Capital — a fictional multi-strategy alternative asset manager
(~$85B AUM across 12 funds). Data backs four demo scenes:

  Scene 1  Fund Operations Dashboard — real-time NAV traced to source
  Scene 2  AI-powered break detection & resolution
  Scene 3  Performance attribution with full lineage
  Scene 4  Audit-ready NAV pack + approval workflow

The model is bottom-up: reference tables -> holdings/positions -> NAV components ->
daily NAV (internal vs custodian) -> reconciliation breaks -> performance attribution
-> NAV packs. Everything is seeded and idempotent (tables are overwritten).

Run on a Databricks cluster with Unity Catalog access. Parameters come from
notebook widgets (catalog_name, schema_name) or CATALOG_NAME / SCHEMA_NAME env vars.
"""

import numpy as np
import pandas as pd
from datetime import date, datetime, timedelta
from pyspark.sql import SparkSession

spark = SparkSession.builder.getOrCreate()

# Catalog / schema: notebook widget > env var > default
try:
    CATALOG = dbutils.widgets.get("catalog_name")
    print(f"Using catalog from widget: {CATALOG}")
except Exception:
    CATALOG = os.environ.get("CATALOG_NAME", "fund_ops_demo_catalog")
    print(f"Using catalog from env/default: {CATALOG}")

try:
    SCHEMA = dbutils.widgets.get("schema_name")
    print(f"Using schema from widget: {SCHEMA}")
except Exception:
    SCHEMA = os.environ.get("SCHEMA_NAME", "fund_ops_demo")
    print(f"Using schema from env/default: {SCHEMA}")

FQ = f"{CATALOG}.{SCHEMA}"
SEED = 42
np.random.seed(SEED)

print(f"\nCreating schema: {FQ}")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {FQ}")


def write_table(df: pd.DataFrame, table_name: str) -> None:
    sdf = spark.createDataFrame(df)
    sdf.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{FQ}.{table_name}")
    count = spark.table(f"{FQ}.{table_name}").count()
    print(f"  [OK] {FQ}.{table_name}: {count:,} rows")


# ---------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------
# Rolling window: anchor to the most recent completed business day (yesterday,
# stepped back to Friday on weekends). This makes a scheduled daily run advance
# the window so the demo always looks current. Override with LATEST_DATE env var
# (YYYY-MM-DD) for a fixed/reproducible window.
def _latest_business_day() -> date:
    override = os.environ.get("LATEST_DATE", "").strip()
    if override:
        try:
            return datetime.strptime(override, "%Y-%m-%d").date()
        except ValueError:
            print(f"  [warn] LATEST_DATE='{override}' not YYYY-MM-DD; using computed date")
    d = date.today() - timedelta(days=1)   # most recent completed day
    while d.weekday() >= 5:                 # step back over Sat/Sun to Friday
        d -= timedelta(days=1)
    return d

LATEST_DATE = _latest_business_day()   # most recent completed business day
N_BIZ_DAYS = 120                       # trailing window for daily NAV
print(f"Anchoring NAV window to LATEST_DATE = {LATEST_DATE}")

business_days = []
d = LATEST_DATE
while len(business_days) < N_BIZ_DAYS:
    if d.weekday() < 5:  # Mon-Fri
        business_days.append(d)
    d -= timedelta(days=1)
business_days = sorted(business_days)
FIRST_DATE = business_days[0]
# Breaks older than this are candidates to still be open (keeps open inventory
# recent + small; older breaks are all reconciled). ~5 business days gives enough
# recent breaks to fill the small open/escalated caps.
RECENT_CUTOFF = business_days[-5] if len(business_days) >= 5 else business_days[0]
print(f"NAV window: {FIRST_DATE} -> {LATEST_DATE} ({len(business_days)} business days)")

# Monthly periods (last 12 closed months, ending 2026-06) for attribution + NAV packs
MONTHS = ["2025-07", "2025-08", "2025-09", "2025-10", "2025-11", "2025-12",
          "2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]
LATEST_MONTH = MONTHS[-1]


# ===================================================================
# PHASE 0: REFERENCE TABLES
# ===================================================================
print("\n" + "=" * 60)
print("PHASE 0: Reference tables")
print("=" * 60)

# --- Custodians ---
custodians = [
    ("CUST01", "State Street", "Boston, USA", "Global Custody"),
    ("CUST02", "BNY Mellon", "New York, USA", "Global Custody"),
    ("CUST03", "Northern Trust", "Chicago, USA", "Global Custody"),
    ("CUST04", "Citco", "Toronto, CAN", "Fund Administration"),
]
custodians_df = pd.DataFrame(custodians, columns=["custodian_id", "custodian_name", "location", "custodian_type"])
write_table(custodians_df, "custodians")

# --- Accounting systems ---
acct_systems = [
    ("ACS01", "Geneva", "Advent"),
    ("ACS02", "SimCorp Dimension", "SimCorp"),
    ("ACS03", "Charles River IMS", "State Street"),
]
acct_systems_df = pd.DataFrame(acct_systems, columns=["system_id", "system_name", "vendor"])
write_table(acct_systems_df, "accounting_systems")

# --- Pricing sources ---
pricing_sources = [
    ("PS01", "Bloomberg BVAL", "Market Data", "Real-time"),
    ("PS02", "Refinitiv", "Market Data", "Real-time"),
    ("PS03", "ICE Data Services", "Evaluated Pricing", "End-of-day"),
    ("PS04", "Markit", "Evaluated Pricing", "End-of-day"),
    ("PS05", "Internal Model", "Fair Value", "End-of-day"),
]
pricing_sources_df = pd.DataFrame(pricing_sources, columns=["pricing_source_id", "source_name", "source_type", "frequency"])
write_table(pricing_sources_df, "pricing_sources")

# --- Benchmarks ---
benchmarks = [
    ("BM01", "MSCI World", "Global developed-market equities"),
    ("BM02", "MSCI Emerging Markets", "Emerging-market equities"),
    ("BM03", "S&P 500", "US large-cap equities"),
    ("BM04", "Bloomberg US Aggregate", "US investment-grade bonds"),
    ("BM05", "HFRI Fund Weighted", "Hedge fund composite"),
    ("BM06", "Credit Suisse Leveraged Loan", "US leveraged loans"),
    ("BM07", "NCREIF ODCE", "US private real estate"),
]
benchmarks_df = pd.DataFrame(benchmarks, columns=["benchmark_id", "benchmark_name", "description"])
write_table(benchmarks_df, "benchmarks")

# --- Funds ---
# (fund_id, name, strategy, fund_type, custodian_id, system_id, benchmark_id, currency, aum_mm)
funds_raw = [
    ("F01", "Harbor Global Equity Fund",      "Global Equity",        "Long-Only",      "CUST01", "ACS02", "BM01", "USD", 12400),
    ("F02", "Summit Long/Short Equity Fund",  "Long/Short Equity",    "Hedge Fund",     "CUST02", "ACS03", "BM03", "USD",  8600),
    ("F03", "Meridian Private Credit Fund",   "Private Credit",       "Private Credit", "CUST01", "ACS01", "BM06", "USD",  9800),
    ("F04", "Harbor Distressed Debt Fund",    "Distressed Debt",      "Private Credit", "CUST03", "ACS01", "BM06", "USD",  5200),
    ("F05", "Summit Real Estate Fund III",    "Real Estate",          "Closed-End",     "CUST02", "ACS02", "BM07", "USD",  7300),
    ("F06", "Harbor Infrastructure Fund",     "Infrastructure",       "Closed-End",     "CUST03", "ACS02", "BM07", "USD",  6100),
    ("F07", "Summit Multi-Strategy Fund",     "Multi-Strategy",       "Hedge Fund",     "CUST02", "ACS03", "BM05", "USD", 10200),
    ("F08", "Meridian Buyout Partners V",     "Buyout",               "Private Equity", "CUST04", "ACS01", "BM03", "USD",  8900),
    ("F09", "Harbor Growth Equity Fund",      "Growth Equity",        "Private Equity", "CUST04", "ACS01", "BM01", "USD",  4700),
    ("F10", "Summit EM Debt Fund",            "Emerging Market Debt", "Long-Only",      "CUST01", "ACS02", "BM02", "USD",  3800),
    ("F11", "Harbor Investment Grade Fund",   "Investment Grade",     "Long-Only",      "CUST03", "ACS02", "BM04", "USD",  5400),
    ("F12", "Summit Event-Driven Fund",       "Event-Driven",         "Hedge Fund",     "CUST02", "ACS03", "BM05", "USD",  3200),
]
funds_df = pd.DataFrame(funds_raw, columns=[
    "fund_id", "fund_name", "strategy", "fund_type", "custodian_id",
    "system_id", "benchmark_id", "base_currency", "aum_millions",
])
funds_df["inception_date"] = [date(2014 + (i % 8), 1 + (i % 12), 1) for i in range(len(funds_df))]
funds_df["status"] = "Active"
funds_df["aum_millions"] = funds_df["aum_millions"].astype(float)
# Portfolio managers — a small roster, each running 2-3 funds
PORTFOLIO_MANAGERS = [
    "Priya Nair", "Daniel Rossi", "Amara Okonkwo", "Thomas Lindqvist", "Sofia Reyes",
]
funds_df["portfolio_manager"] = [PORTFOLIO_MANAGERS[i % len(PORTFOLIO_MANAGERS)] for i in range(len(funds_df))]
write_table(funds_df, "funds")

FUND_IDS = funds_df["fund_id"].tolist()
FUND_PM = dict(zip(funds_df["fund_id"], funds_df["portfolio_manager"]))
FUND_AUM = dict(zip(funds_df["fund_id"], funds_df["aum_millions"]))
FUND_STRAT = dict(zip(funds_df["fund_id"], funds_df["strategy"]))
FUND_CUST = dict(zip(funds_df["fund_id"], funds_df["custodian_id"]))
FUND_SYS = dict(zip(funds_df["fund_id"], funds_df["system_id"]))
FUND_BM = dict(zip(funds_df["fund_id"], funds_df["benchmark_id"]))

# --- Securities ---
SECTORS = ["Technology", "Financials", "Healthcare", "Energy", "Industrials",
           "Consumer", "Utilities", "Real Estate"]
ASSET_CLASSES = ["Equity", "Corporate Bond", "Bank Loan", "Government Bond", "Private Equity"]
sec_rows = []
rng = np.random.default_rng(SEED)
tickers = ["AAPL", "MSFT", "JPM", "BAC", "UNH", "PFE", "XOM", "CVX", "GE", "CAT",
           "AMZN", "PG", "NEE", "DUK", "PLD", "SPG", "GOOGL", "META", "WFC", "MRK",
           "COP", "HON", "TSLA", "KO", "SO", "AMT", "NVDA", "V", "MS", "LLY",
           "SLB", "MMM", "HD", "PEP", "D", "EQIX", "ORCL", "ABBV", "GS", "TMO"]
for i, tk in enumerate(tickers):
    sec_rows.append((
        f"SEC{i+1:03d}", tk, f"{tk} Holdings",
        ASSET_CLASSES[i % len(ASSET_CLASSES)],
        SECTORS[i % len(SECTORS)],
        "US" if i % 3 else "GB",
        "USD",
        pricing_sources[i % len(pricing_sources)][0],
    ))
securities_df = pd.DataFrame(sec_rows, columns=[
    "security_id", "ticker", "security_name", "asset_class", "sector",
    "country", "currency", "pricing_source_id",
])
write_table(securities_df, "securities")
SEC_IDS = securities_df["security_id"].tolist()
SEC_SECTOR = dict(zip(securities_df["security_id"], securities_df["sector"]))
SEC_PS = dict(zip(securities_df["security_id"], securities_df["pricing_source_id"]))


# ===================================================================
# PHASE 1: DAILY NAV (internal vs custodian) + COMPONENTS
# ===================================================================
print("\n" + "=" * 60)
print("PHASE 1: Daily NAV, components, holdings")
print("=" * 60)

STRAT_VOL = {  # daily-return sigma proxy by strategy
    "Global Equity": 0.011, "Long/Short Equity": 0.007, "Private Credit": 0.0015,
    "Distressed Debt": 0.004, "Real Estate": 0.002, "Infrastructure": 0.0018,
    "Multi-Strategy": 0.005, "Buyout": 0.003, "Growth Equity": 0.009,
    "Emerging Market Debt": 0.006, "Investment Grade": 0.0025, "Event-Driven": 0.005,
}
STRAT_DRIFT = {  # small positive daily drift
    "Global Equity": 0.0004, "Long/Short Equity": 0.0003, "Private Credit": 0.0003,
    "Distressed Debt": 0.0002, "Real Estate": 0.00015, "Infrastructure": 0.0002,
    "Multi-Strategy": 0.00035, "Buyout": 0.0004, "Growth Equity": 0.0005,
    "Emerging Market Debt": 0.0002, "Investment Grade": 0.00012, "Event-Driven": 0.0003,
}

# Build NAV paths so the LATEST date equals the fund's stated AUM.
nav_paths = {}   # fund_id -> {date: nav_usd}
for fid in FUND_IDS:
    strat = FUND_STRAT[fid]
    rets = rng.normal(STRAT_DRIFT[strat], STRAT_VOL[strat], size=len(business_days))
    mult = np.cumprod(1 + rets)
    latest_aum = FUND_AUM[fid] * 1_000_000
    navs = mult * (latest_aum / mult[-1])
    nav_paths[fid] = dict(zip(business_days, navs))

SHARES = {fid: round(FUND_AUM[fid] * 1_000_000 / (100 + (i * 7))) for i, fid in enumerate(FUND_IDS)}

# Pre-decide which fund/date pairs carry a material custodian NAV disagreement.
material_diff_keys = set()
for fid in FUND_IDS:
    chosen = rng.choice(len(business_days), size=4, replace=False)
    for c in chosen:
        material_diff_keys.add((fid, business_days[c]))
material_diff_keys.add(("F02", LATEST_DATE))
material_diff_keys.add(("F07", LATEST_DATE))

nav_rows = []
for fid in FUND_IDS:
    prior = None
    for dt in business_days:
        nav = float(nav_paths[fid][dt])
        prior_nav = float(prior) if prior is not None else nav
        daily_change = nav - prior_nav
        daily_change_pct = (daily_change / prior_nav * 100) if prior_nav else 0.0
        # Custodian NAV deviation, in bps. Widened so the internal vs custodian
        # lines separate visibly on the drill-down chart while staying realistic
        # (sub-0.5%). Material-difference days deviate more.
        if (fid, dt) in material_diff_keys:
            diff_bps = float(rng.uniform(40, 90)) * (1 if rng.random() > 0.5 else -1)
        else:
            diff_bps = float(rng.normal(0, 25))
        custodian_nav = nav * (1 + diff_bps / 10000.0)
        nav_diff = nav - custodian_nav
        shares = SHARES[fid]
        recon_status = "breaks_open" if abs(diff_bps) >= 35 else "clean"
        nav_rows.append((
            fid, dt, round(nav, 2), round(prior_nav, 2), round(daily_change, 2),
            round(daily_change_pct, 4), round(custodian_nav, 2), round(nav_diff, 2),
            round(diff_bps, 2), shares, round(nav / shares, 4), recon_status,
        ))
        prior = nav

nav_daily_df = pd.DataFrame(nav_rows, columns=[
    "fund_id", "as_of_date", "nav_usd", "prior_nav_usd", "daily_change_usd",
    "daily_change_pct", "custodian_nav_usd", "nav_diff_usd", "nav_diff_bps",
    "shares_outstanding", "nav_per_share", "recon_status",
])
write_table(nav_daily_df, "nav_daily")

# --- NAV components (lineage): each fund/date decomposed into 4 governed inputs ---
COMPONENTS = [
    ("Long Positions", 0.92, "market"),
    ("Accrued Income", 0.04, "accrual"),
    ("Cash & Equivalents", 0.05, "cash"),
    ("Accrued Fees & Expenses", -0.01, "fee"),
]
comp_rows = []
for fid in FUND_IDS:
    sys_id = FUND_SYS[fid]
    for dt in business_days:
        nav = float(nav_paths[fid][dt])
        for comp_name, weight, ctype in COMPONENTS:
            if ctype == "market":
                src = "PS01" if fid[-1] in "13579" else "PS03"
                src_kind = "Pricing Source"
            elif ctype == "cash":
                src = FUND_CUST[fid]
                src_kind = "Custodian Feed"
            else:
                src = sys_id
                src_kind = "Accounting System"
            value = nav * weight * (1 + rng.normal(0, 0.01))
            comp_rows.append((
                f"{fid}-{dt.isoformat()}-{ctype}", fid, dt, comp_name, ctype,
                round(value, 2), src, src_kind,
                datetime.combine(dt, datetime.min.time()) + timedelta(hours=2, minutes=int(rng.integers(0, 59))),
            ))
nav_components_df = pd.DataFrame(comp_rows, columns=[
    "component_id", "fund_id", "as_of_date", "component_name", "component_type",
    "value_usd", "source_id", "source_kind", "source_timestamp",
])
write_table(nav_components_df, "nav_components")

# --- Holdings snapshot (latest date) for lineage drill-down + position breaks ---
hold_rows = []
for fid in FUND_IDS:
    n_sec = int(rng.integers(18, 30))
    secs = rng.choice(SEC_IDS, size=n_sec, replace=False)
    latest_nav = float(nav_paths[fid][LATEST_DATE])
    weights = rng.dirichlet(np.ones(n_sec)) * 0.92
    for sid, w in zip(secs, weights):
        mv_internal = latest_nav * w
        qty = round(mv_internal / float(rng.uniform(20, 480)), 2)
        price_internal = round(mv_internal / qty, 4) if qty else 0.0
        px_diff_bps = float(rng.normal(0, 2)) if rng.random() > 0.08 else float(rng.uniform(20, 90))
        price_custodian = round(price_internal * (1 + px_diff_bps / 10000.0), 4)
        hold_rows.append((
            f"{fid}-{sid}", fid, sid, LATEST_DATE, qty,
            price_internal, price_custodian, round(mv_internal, 2),
            round(qty * price_custodian, 2), SEC_PS[sid], SEC_SECTOR[sid],
        ))
positions_df = pd.DataFrame(hold_rows, columns=[
    "position_id", "fund_id", "security_id", "as_of_date", "quantity",
    "price_internal", "price_custodian", "market_value_internal",
    "market_value_custodian", "pricing_source_id", "sector",
])
write_table(positions_df, "positions")


# ===================================================================
# PHASE 2: RECONCILIATION BREAKS (Scene 2)
# ===================================================================
print("\n" + "=" * 60)
print("PHASE 2: Reconciliation breaks")
print("=" * 60)

BREAK_TYPES = ["pricing", "position", "cash", "corporate_action"]
ROOT_CAUSES = {
    "pricing": [
        ("Vendor price staleness - custodian used prior-day close", "Repriced against Bloomberg BVAL real-time feed; NAV component corrected."),
        ("Evaluated price disagreement between ICE and internal model", "Adopted ICE evaluated price per pricing hierarchy; documented override."),
        ("FX rate timing mismatch (WM/Reuters 4pm vs custodian intraday)", "Aligned to WM/Reuters 4pm London fix; cash and position revalued."),
    ],
    "position": [
        ("Trade booked T+0 internally but T+1 at custodian", "Matched trade to custodian settlement date; break clears on settlement."),
        ("Partial fill allocation difference across sub-accounts", "Re-allocated fills per average-price methodology; positions reconciled."),
        ("Failed trade not yet reflected in custodian records", "Confirmed fail with counterparty; flagged for settlement follow-up."),
    ],
    "cash": [
        ("Dividend received but not yet posted by custodian", "Matched to expected income schedule; accrual reversed on posting."),
        ("Management fee accrual timing difference", "Aligned fee accrual to fund calendar; cash ladder updated."),
        ("Wire in transit across cutoff", "Confirmed wire reference; auto-clears on next custodian cycle."),
    ],
    "corporate_action": [
        ("Stock split applied ex-date pricing by custodian vs record-date internally", "Reapplied split on record-date basis per corporate action master; NAV corrected."),
        ("Dividend reinvestment ratio mismatch", "Recomputed DRIP units from official ratio; position and cash reconciled."),
        ("Spin-off cost-basis allocation difference", "Applied issuer cost-basis allocation; positions realigned."),
    ],
}

break_rows = []
break_seq = 0
# Deterministic caps on the CURRENT open inventory so the demo shows a small,
# realistic queue (most breaks auto-resolve; only a handful remain open/escalated).
OPEN_TARGET = 9
ESCALATED_TARGET = 3
open_allocated = 0
esc_allocated = 0
# Process funds latest-date-first so the open/escalated allocation lands on the
# most recent breaks (freshest exceptions still awaiting resolution).
for fid in FUND_IDS:
    cust = FUND_CUST[fid]
    for dt in business_days:
        lam = 0.9 if (fid, dt) in material_diff_keys else 0.25
        n = int(rng.poisson(lam))
        for _ in range(n):
            break_seq += 1
            btype = BREAK_TYPES[int(rng.integers(0, len(BREAK_TYPES)))]
            root, resolution = ROOT_CAUSES[btype][int(rng.integers(0, 3))]
            amount = float(rng.uniform(2_000, 3_500_000))
            materiality = 250_000.0
            is_material = amount >= materiality
            severity = "high" if amount >= 1_000_000 else "medium" if amount >= 200_000 else "low"
            sid = SEC_IDS[int(rng.integers(0, len(SEC_IDS)))] if btype in ("pricing", "position", "corporate_action") else ""
            correct = rng.random() > 0.06
            predicted = btype if correct else BREAK_TYPES[int(rng.integers(0, len(BREAK_TYPES)))]
            confidence = round(float(rng.uniform(0.86, 0.995)) if correct else float(rng.uniform(0.45, 0.7)), 3)
            detected = datetime.combine(dt, datetime.min.time()) + timedelta(hours=1, minutes=int(rng.integers(0, 59)))

            # Every break is generated as resolved here; a deterministic post-pass
            # below flips exactly the N most-recent ones to open/escalated so the
            # current open inventory is small and exact (OPEN_TARGET + ESCALATED_TARGET).
            roll = rng.random()
            if roll < 0.87:
                status, resolution_source, resolved_by = "auto_resolved", "AI", "Break Resolution Model v2.3"
                resolved_at = detected + timedelta(minutes=int(rng.integers(2, 45)))
                aging_hours = round((resolved_at - detected).total_seconds() / 3600, 2)
            else:
                status, resolution_source, resolved_by = "resolved", "human", "Operations Analyst"
                resolved_at = detected + timedelta(hours=int(rng.integers(1, 6)))
                aging_hours = round((resolved_at - detected).total_seconds() / 3600, 2)

            audit = (f"Detected {detected:%Y-%m-%d %H:%M} via automated custodian recon. "
                     f"Classified as '{predicted}' (confidence {confidence:.0%}). Root cause: {root}.")
            if status in ("auto_resolved", "resolved"):
                audit += f" Resolution: {resolution} Actioned by {resolved_by} at {resolved_at:%Y-%m-%d %H:%M}."

            break_rows.append((
                f"BRK{break_seq:05d}", fid, cust, dt, btype, sid,
                round(amount, 2), materiality, is_material, severity,
                status, root, resolution, predicted, confidence,
                resolution_source, resolved_by, detected, resolved_at, aging_hours, audit,
            ))

# --- Deterministic open-inventory post-pass ---------------------------------
# Flip exactly ESCALATED_TARGET + OPEN_TARGET of the MOST RECENT breaks to
# escalated/open so the demo shows a small, exact open queue. Tuple indices:
# 3=as_of_date, 8=is_material, 10=status, 15=resolution_source, 16=resolved_by,
# 18=resolved_at, 19=aging_hours, 20=audit_trail.
order = sorted(range(len(break_rows)), key=lambda i: break_rows[i][3], reverse=True)
esc_done = 0
open_done = 0
for i in order:
    r = list(break_rows[i])
    if esc_done < ESCALATED_TARGET and r[8]:  # material -> escalated
        r[10], r[15], r[16], r[18] = "escalated", "", "", None
        r[19] = round(float(rng.uniform(4, 30)), 1)
        r[20] = (f"Detected {r[17]:%Y-%m-%d %H:%M} via automated custodian recon. "
                 f"Classified as '{r[13]}' (confidence {r[14]:.0%}). Root cause: {r[11]}. "
                 f"Escalated to Operations for human judgment — exceeds materiality threshold.")
        esc_done += 1
    elif open_done < OPEN_TARGET:
        r[10], r[15], r[16], r[18] = "open", "", "", None
        r[19] = round(float(rng.uniform(1, 12)), 1)
        r[20] = (f"Detected {r[17]:%Y-%m-%d %H:%M} via automated custodian recon. "
                 f"Classified as '{r[13]}' (confidence {r[14]:.0%}). Root cause: {r[11]}. "
                 f"AI resolution proposed — awaiting analyst review.")
        open_done += 1
    break_rows[i] = tuple(r)
    if esc_done >= ESCALATED_TARGET and open_done >= OPEN_TARGET:
        break
print(f"Open-break inventory: {open_done} open + {esc_done} escalated")

recon_breaks_df = pd.DataFrame(break_rows, columns=[
    "break_id", "fund_id", "custodian_id", "as_of_date", "break_type", "security_id",
    "amount_usd", "materiality_threshold", "is_material", "severity", "status",
    "root_cause", "proposed_resolution", "predicted_type", "confidence",
    "resolution_source", "resolved_by", "detected_at", "resolved_at", "aging_hours", "audit_trail",
])
write_table(recon_breaks_df, "recon_breaks")


# ===================================================================
# PHASE 3: PERFORMANCE ATTRIBUTION (Scene 3)
# ===================================================================
print("\n" + "=" * 60)
print("PHASE 3: Performance attribution")
print("=" * 60)

attr_rows = []
sec_attr_rows = []
attr_seq = 0
sec_attr_seq = 0
ATTR_SECTORS = SECTORS
# securities grouped by sector (for security-level drill-down)
SECS_BY_SECTOR = {}
for sid in SEC_IDS:
    SECS_BY_SECTOR.setdefault(SEC_SECTOR[sid], []).append(sid)
SEC_TICKER = dict(zip(securities_df["security_id"], securities_df["ticker"]))
SEC_NAME = dict(zip(securities_df["security_id"], securities_df["security_name"]))

for fid in FUND_IDS:
    bm = FUND_BM[fid]
    for period in MONTHS:
        for sector in ATTR_SECTORS:
            attr_seq += 1
            alloc = float(rng.normal(0, 6))
            selec = float(rng.normal(0, 10))
            inter = float(rng.normal(0, 2))
            total = alloc + selec + inter
            attr_rows.append((
                f"ATTR{attr_seq:05d}", fid, FUND_STRAT[fid], period, bm, sector,
                round(alloc, 2), round(selec, 2), round(inter, 2), round(total, 2),
            ))
            # Security-level: split this sector's SELECTION effect across a few names
            sector_secs = SECS_BY_SECTOR.get(sector, [])
            if sector_secs:
                pick = list(rng.choice(sector_secs, size=min(3, len(sector_secs)), replace=False))
                # random weights summing to 1, so per-security selection sums to sector selection
                w = rng.dirichlet(np.ones(len(pick)))
                for sid, wi in zip(pick, w):
                    sec_attr_seq += 1
                    sec_sel = selec * float(wi)
                    sec_attr_rows.append((
                        f"SATTR{sec_attr_seq:05d}", fid, period, sector, sid,
                        SEC_TICKER[sid], SEC_NAME[sid], round(sec_sel, 2),
                    ))

attribution_df = pd.DataFrame(attr_rows, columns=[
    "attr_id", "fund_id", "strategy", "period", "benchmark_id", "sector",
    "allocation_effect_bps", "selection_effect_bps", "interaction_effect_bps", "total_active_bps",
])
write_table(attribution_df, "performance_attribution")

security_attribution_df = pd.DataFrame(sec_attr_rows, columns=[
    "sec_attr_id", "fund_id", "period", "sector", "security_id",
    "ticker", "security_name", "selection_effect_bps",
])
write_table(security_attribution_df, "security_attribution")

# Fund x period returns (portfolio vs benchmark), consistent with attribution sums
ret_rows = []
for fid in FUND_IDS:
    bm = FUND_BM[fid]
    for period in MONTHS:
        active_bps = attribution_df[(attribution_df.fund_id == fid) & (attribution_df.period == period)]["total_active_bps"].sum()
        bm_ret = float(rng.normal(0.6, 1.8))
        port_ret = bm_ret + active_bps / 100.0
        ret_rows.append((fid, period, bm, round(port_ret, 4), round(bm_ret, 4), round(float(active_bps), 2)))
fund_returns_df = pd.DataFrame(ret_rows, columns=[
    "fund_id", "period", "benchmark_id", "portfolio_return_pct", "benchmark_return_pct", "active_return_bps",
])
write_table(fund_returns_df, "fund_returns")


# ===================================================================
# PHASE 4: NAV PACKS + APPROVALS (Scene 4)
# ===================================================================
print("\n" + "=" * 60)
print("PHASE 4: NAV packs and approval workflow")
print("=" * 60)

pack_rows = []
appr_rows = []
pack_seq = 0
appr_seq = 0
for fid in FUND_IDS:
    latest_nav = float(nav_paths[fid][LATEST_DATE])
    shares = SHARES[fid]
    for period in MONTHS:
        pack_seq += 1
        month_nav = latest_nav * (1 + float(rng.normal(0, 0.03)))
        prior_nav = month_nav * (1 + float(rng.normal(0, 0.02)))
        resolved = int(rng.integers(8, 60))
        open_ct = 0 if period != LATEST_MONTH else int(rng.integers(0, 4))
        if period == LATEST_MONTH:
            status = ["draft", "pending_approval", "pending_approval", "approved"][int(rng.integers(0, 4))]
        else:
            status = "approved"
        pack_rows.append((
            f"PACK{pack_seq:05d}", fid, period, round(month_nav, 2), round(prior_nav, 2),
            round(month_nav / shares, 4), shares, resolved, open_ct, 5, "NAV Model v4.1",
            status, "Fund Accounting",
            datetime(2026, 6, 30, 18, 0) if period == LATEST_MONTH else datetime(2025, 1, 1),
            "Fund Administrator; Auditor Data Room; Board Reporting",
        ))
        for role, name in [("Controller", "J. Okafor"), ("CFO", "M. Delgado")]:
            appr_seq += 1
            if status == "approved":
                a_status, decision, comment = "approved", datetime(2025, 2, 1), "Reviewed lineage and break log; figures tie to source."
            elif status == "pending_approval" and role == "Controller":
                a_status, decision, comment = "approved", datetime(2026, 7, 1, 9, 0), "Controller sign-off complete; routed to CFO."
            else:
                a_status, decision, comment = "pending", None, ""
            appr_rows.append((
                f"APPR{appr_seq:05d}", f"PACK{pack_seq:05d}", fid, period, role, name,
                a_status, decision, comment,
            ))

nav_pack_df = pd.DataFrame(pack_rows, columns=[
    "pack_id", "fund_id", "period", "final_nav_usd", "prior_nav_usd", "nav_per_share",
    "shares_outstanding", "breaks_resolved", "breaks_open", "lineage_source_count",
    "model_version", "status", "prepared_by", "prepared_at", "distribution_targets",
])
write_table(nav_pack_df, "nav_pack")

nav_pack_approvals_df = pd.DataFrame(appr_rows, columns=[
    "approval_id", "pack_id", "fund_id", "period", "approver_role", "approver_name",
    "status", "decision_at", "comment",
])
write_table(nav_pack_approvals_df, "nav_pack_approvals")


# ===================================================================
# PHASE 4b: Limited-Partner investors & capital accounts (LP Reports)
# ===================================================================
print("\n" + "=" * 60)
print("PHASE 4b: LP investors & capital accounts")
print("=" * 60)

# Investor master — institutional LPs with type + domicile.
LP_RAW = [
    ("LP01", "Maple Leaf Pension Plan",        "Public Pension",     "Canada"),
    ("LP02", "Ontario Teachers' Trust",         "Public Pension",     "Canada"),
    ("LP03", "Cedar Sovereign Wealth Fund",     "Sovereign Wealth",   "Singapore"),
    ("LP04", "Ironwood University Endowment",    "Endowment",          "United States"),
    ("LP05", "Blue Harbor Insurance",            "Insurance",          "United States"),
    ("LP06", "Alpine Family Office",             "Family Office",      "Switzerland"),
    ("LP07", "Concord Fund-of-Funds",            "Fund of Funds",      "United Kingdom"),
    ("LP08", "Northwind Foundation",             "Foundation",         "United States"),
    ("LP09", "Pacific Life Retirement",          "Corporate Pension",  "United States"),
    ("LP10", "Emerald Global Advisors",          "Asset Manager",      "Ireland"),
]
lp_investors_df = pd.DataFrame(LP_RAW, columns=["investor_id", "investor_name", "investor_type", "domicile"])
write_table(lp_investors_df, "lp_investors")
LP_IDS = [r[0] for r in LP_RAW]

# Capital accounts — each fund is held by 4-6 LPs whose ownership sums to 100%.
# Commitment/contributed/distributed roll forward to a current NAV that ties to fund AUM.
comm_rows = []
for fid in FUND_IDS:
    fund_nav = float(FUND_AUM[fid]) * 1_000_000.0
    n_lps = int(rng.integers(4, 7))
    holders = list(rng.choice(LP_IDS, size=n_lps, replace=False))
    weights = rng.dirichlet(np.ones(n_lps) * 2.0)  # ownership fractions summing to 1
    for lp, w in zip(holders, weights):
        current_nav = round(fund_nav * float(w), 2)
        # Commitment a bit above contributed; distributions a fraction of gains.
        contributed = round(current_nav / float(rng.uniform(1.05, 1.35)), 2)
        commitment = round(contributed * float(rng.uniform(1.0, 1.25)), 2)
        distributed = round(contributed * float(rng.uniform(0.0, 0.25)), 2)
        comm_rows.append((
            f"{fid}-{lp}", fid, lp, round(float(w) * 100.0, 4),
            commitment, contributed, distributed, current_nav,
            LATEST_DATE,
        ))
lp_commitments_df = pd.DataFrame(comm_rows, columns=[
    "account_id", "fund_id", "investor_id", "ownership_pct",
    "commitment_usd", "contributed_usd", "distributed_usd", "current_nav_usd", "as_of_date",
])
write_table(lp_commitments_df, "lp_commitments")


# ===================================================================
# PHASE 5: VIEWS (Databricks SQL — mirrored in sync_to_lakebase.py for PG)
# ===================================================================
print("\n" + "=" * 60)
print("PHASE 5: Views")
print("=" * 60)

spark.sql(f"""
CREATE OR REPLACE VIEW {FQ}.vw_fund_ops_summary AS
WITH latest AS (
  SELECT * FROM {FQ}.nav_daily WHERE as_of_date = (SELECT MAX(as_of_date) FROM {FQ}.nav_daily)
),
-- Break counts reflect the CURRENT OPEN INVENTORY across all dates: a break
-- stays open/escalated until it is resolved, so we do NOT filter by date here.
-- This is the single canonical definition every open-break counter uses.
brk AS (
  SELECT fund_id,
         SUM(CASE WHEN status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks,
         SUM(CASE WHEN status IN ('auto_resolved','resolved') THEN 1 ELSE 0 END) AS resolved_breaks,
         SUM(CASE WHEN status = 'escalated' THEN 1 ELSE 0 END) AS escalated_breaks
  FROM {FQ}.recon_breaks
  GROUP BY fund_id
)
SELECT l.fund_id, f.fund_name, f.strategy, f.aum_millions, f.base_currency,
       c.custodian_name, s.system_name AS accounting_system,
       l.as_of_date, l.nav_usd, l.prior_nav_usd, l.daily_change_usd, l.daily_change_pct,
       l.custodian_nav_usd, l.nav_diff_usd, l.nav_diff_bps, l.nav_per_share, l.shares_outstanding,
       COALESCE(b.open_breaks, 0) AS open_breaks,
       COALESCE(b.resolved_breaks, 0) AS resolved_breaks,
       COALESCE(b.escalated_breaks, 0) AS escalated_breaks,
       CASE WHEN COALESCE(b.escalated_breaks,0) > 0 THEN 'escalated'
            WHEN COALESCE(b.open_breaks,0) > 0 OR ABS(l.nav_diff_bps) >= 35 THEN 'breaks_open'
            ELSE 'clean' END AS recon_status
FROM latest l
JOIN {FQ}.funds f ON l.fund_id = f.fund_id
JOIN {FQ}.custodians c ON f.custodian_id = c.custodian_id
JOIN {FQ}.accounting_systems s ON f.system_id = s.system_id
LEFT JOIN brk b ON l.fund_id = b.fund_id
""")
print("  [OK] vw_fund_ops_summary")

spark.sql(f"""
CREATE OR REPLACE VIEW {FQ}.vw_break_queue AS
SELECT b.break_id, b.fund_id, f.fund_name, f.strategy, b.custodian_id, c.custodian_name,
       b.as_of_date, b.break_type, b.predicted_type, b.confidence, b.security_id,
       b.amount_usd, b.materiality_threshold, b.is_material, b.severity, b.status,
       b.root_cause, b.proposed_resolution, b.resolution_source, b.resolved_by,
       b.detected_at, b.resolved_at, b.aging_hours, b.audit_trail
FROM {FQ}.recon_breaks b
JOIN {FQ}.funds f ON b.fund_id = f.fund_id
JOIN {FQ}.custodians c ON b.custodian_id = c.custodian_id
""")
print("  [OK] vw_break_queue")

spark.sql(f"""
CREATE OR REPLACE VIEW {FQ}.vw_nav_lineage AS
SELECT n.component_id, n.fund_id, f.fund_name, n.as_of_date, n.component_name,
       n.component_type, n.value_usd, n.source_id, n.source_kind, n.source_timestamp,
       COALESCE(ps.source_name, cu.custodian_name, ac.system_name, n.source_id) AS source_name
FROM {FQ}.nav_components n
JOIN {FQ}.funds f ON n.fund_id = f.fund_id
LEFT JOIN {FQ}.pricing_sources ps ON n.source_id = ps.pricing_source_id
LEFT JOIN {FQ}.custodians cu ON n.source_id = cu.custodian_id
LEFT JOIN {FQ}.accounting_systems ac ON n.source_id = ac.system_id
""")
print("  [OK] vw_nav_lineage")

spark.sql(f"""
CREATE OR REPLACE VIEW {FQ}.vw_attribution_summary AS
SELECT a.fund_id, f.fund_name, a.strategy, f.portfolio_manager, a.period, a.benchmark_id, bm.benchmark_name,
       SUM(a.allocation_effect_bps) AS allocation_bps,
       SUM(a.selection_effect_bps) AS selection_bps,
       SUM(a.interaction_effect_bps) AS interaction_bps,
       SUM(a.total_active_bps) AS active_bps,
       MAX(r.portfolio_return_pct) AS portfolio_return_pct,
       MAX(r.benchmark_return_pct) AS benchmark_return_pct
FROM {FQ}.performance_attribution a
JOIN {FQ}.funds f ON a.fund_id = f.fund_id
JOIN {FQ}.benchmarks bm ON a.benchmark_id = bm.benchmark_id
LEFT JOIN {FQ}.fund_returns r ON a.fund_id = r.fund_id AND a.period = r.period
GROUP BY a.fund_id, f.fund_name, a.strategy, f.portfolio_manager, a.period, a.benchmark_id, bm.benchmark_name
""")
print("  [OK] vw_attribution_summary")

spark.sql(f"""
CREATE OR REPLACE VIEW {FQ}.vw_nav_trend AS
SELECT n.fund_id, f.fund_name, f.strategy, n.as_of_date, n.nav_usd, n.custodian_nav_usd,
       n.daily_change_pct, n.nav_diff_bps, n.recon_status
FROM {FQ}.nav_daily n
JOIN {FQ}.funds f ON n.fund_id = f.fund_id
""")
print("  [OK] vw_nav_trend")

spark.sql(f"""
CREATE OR REPLACE VIEW {FQ}.vw_lp_positions AS
SELECT c.account_id, c.fund_id, f.fund_name, f.strategy, f.portfolio_manager,
       c.investor_id, i.investor_name, i.investor_type, i.domicile,
       c.ownership_pct, c.commitment_usd, c.contributed_usd, c.distributed_usd,
       c.current_nav_usd,
       (c.distributed_usd + c.current_nav_usd) AS total_value_usd,
       c.as_of_date
FROM {FQ}.lp_commitments c
JOIN {FQ}.funds f ON c.fund_id = f.fund_id
JOIN {FQ}.lp_investors i ON c.investor_id = i.investor_id
""")
print("  [OK] vw_lp_positions")


# ===================================================================
# DONE
# ===================================================================
print("\n" + "=" * 60)
print("DATA GENERATION COMPLETE")
print("=" * 60)
for t in ["funds", "custodians", "securities", "nav_daily", "nav_components",
          "positions", "recon_breaks", "performance_attribution", "security_attribution",
          "fund_returns", "nav_pack", "nav_pack_approvals"]:
    print(f"  {t:<28} {spark.table(f'{FQ}.{t}').count():>8,} rows")
