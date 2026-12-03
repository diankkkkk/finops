"""
Meridian Capital — synthetic FP&A data generator.

Buy-side asset manager ($180B AUM). Generates an internally-consistent dataset where
every driver TIES OUT, so every AI narrative the demo shows is literally true of the data:

  * The GL (fact_gl) is the master ledger. Everything reconciles to it.
  * Compensation GL lines decompose exactly into active employees (dim_employee / fact_headcount).
  * Technology & Cloud GL lines decompose exactly into cloud-billing rows + software licenses.
  * Allocations (fact_allocation) reconcile to the GL to the cent (largest-remainder rounding).
  * The Q2-2026 expense-ratio uptick decomposes additively into: an AUM (denominator) effect
    from net outflows, plus per-category cost effects — dominated by a research-team headcount
    bump (comp up) that ALSO drove a model-training compute spike (cloud up).

Grain: monthly, 2024-01 .. 2026-06 (30 months). Current quarter = Q2 2026; prior = Q1 2026.
Deterministic: fully seeded, reproducible.

Output: parquet files under data/output/ (one per table) + a reconciliation report.
Loading into Unity Catalog is a separate, mechanical step (load_to_uc.py).
"""
from __future__ import annotations
import os
import math
import json
import hashlib
import numpy as np
import pandas as pd
from datetime import date

SEED = 20260727
rng = np.random.default_rng(SEED)


def stable_seed(*parts) -> int:
    """Deterministic per-key seed independent of PYTHONHASHSEED (Python's built-in hash() is
    salted per process, which would make the 'every number ties out' data non-reproducible)."""
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()
    return int(h[:8], 16)

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "output")
os.makedirs(OUT, exist_ok=True)

# ----------------------------------------------------------------------------------------
# Calendar
# ----------------------------------------------------------------------------------------
PERIODS = pd.period_range("2023-01", "2026-06", freq="M")   # 42 months of history for rich trends
PERIOD_STRS = [str(p) for p in PERIODS]           # 'YYYY-MM'
Q1_2026 = ["2026-01", "2026-02", "2026-03"]
Q2_2026 = ["2026-04", "2026-05", "2026-06"]

def period_first_day(p: str) -> date:
    y, m = map(int, p.split("-"))
    return date(y, m, 1)

# ----------------------------------------------------------------------------------------
# Dimensions: strategies, funds, custodians
# Fund universe mirrors the sibling FundOps demo for cross-demo consistency.
# ----------------------------------------------------------------------------------------
STRATEGIES = [
    # strategy, asset_class, fee_bps (mgmt fee), cost_intensity, perf_fee_rate (carry/incentive),
    # net_interest_bps (annualized net interest income on AUM — private credit / distressed only)
    # fee_bps re-tuned to realistic active-manager levels (blended ≈ 55 bps) so the firm's
    # comp ratio (~32%) and operating margin (~40%) read like a real $180B AWM manager rather
    # than a hedge fund. Alternatives keep a premium; passive-ish IG/EM sit low. Opex is
    # untouched, so the ~56 bps expense ratio and every GL/vendor tie-out are preserved.
    ("Global Equity",        "Public Equity",     42, 1.00, 0.00,   0),
    ("Long/Short Equity",    "Hedge",             72, 1.55, 0.20,   0),
    ("Growth Equity",        "Public Equity",     46, 1.10, 0.00,   0),
    ("Multi-Strategy",       "Multi-Asset",       58, 1.35, 0.15,   0),
    ("Event-Driven",         "Hedge",             70, 1.45, 0.20,   0),
    ("Emerging Market Debt", "Fixed Income",      38, 1.20, 0.00,   0),
    ("Investment Grade",     "Fixed Income",      22, 0.70, 0.00,   0),
    ("Distressed Debt",      "Credit",            66, 1.40, 0.15,  35),
    ("Private Credit",       "Private Credit",    55, 1.25, 0.15,  90),
    ("Buyout",               "Private Equity",    92, 1.60, 0.20,   0),
    ("Real Estate",          "Real Assets",       66, 1.30, 0.15,  20),
    ("Infrastructure",       "Real Assets",       60, 1.15, 0.10,  15),
]

FUNDS = [
    # fund_name, strategy, custodian, base_aum_billions (Jan-2024 starting AUM)
    ("Harbor Global Equity Fund",     "Global Equity",        "State Street",    26.0),
    ("Summit Long/Short Equity Fund", "Long/Short Equity",    "BNY Mellon",      17.5),
    ("Harbor Growth Equity Fund",     "Growth Equity",        "Citco",           10.5),
    ("Summit Multi-Strategy Fund",    "Multi-Strategy",       "BNY Mellon",      21.0),
    ("Summit Event-Driven Fund",      "Event-Driven",         "BNY Mellon",       7.5),
    ("Summit EM Debt Fund",           "Emerging Market Debt", "State Street",     8.5),
    ("Harbor Investment Grade Fund",  "Investment Grade",     "Northern Trust",  12.0),
    ("Harbor Distressed Debt Fund",   "Distressed Debt",      "Northern Trust",  11.5),
    ("Meridian Private Credit Fund",  "Private Credit",       "State Street",    21.0),
    ("Meridian Buyout Partners V",    "Buyout",               "Citco",           19.5),
    ("Summit Real Estate Fund III",   "Real Estate",          "BNY Mellon",      15.5),
    ("Harbor Infrastructure Fund",    "Infrastructure",       "Northern Trust",  13.0),
]
# Total base AUM ~= $183B; drifts to ~$180B with Q2 outflows.

strat_df = pd.DataFrame(STRATEGIES, columns=["strategy", "asset_class", "fee_bps", "cost_intensity",
                                             "perf_fee_rate", "net_interest_bps"])
strat_df.insert(0, "strategy_id", [f"STR{ i+1:02d}" for i in range(len(strat_df))])

fund_df = pd.DataFrame(FUNDS, columns=["fund_name", "strategy", "custodian", "base_aum_b"])
fund_df.insert(0, "fund_id", [f"FND{i+1:02d}" for i in range(len(fund_df))])
fund_df = fund_df.merge(strat_df[["strategy", "strategy_id", "asset_class", "fee_bps", "cost_intensity",
                                  "perf_fee_rate", "net_interest_bps"]],
                        on="strategy", how="left")

# ----------------------------------------------------------------------------------------
# fact_aum — monthly AUM per fund. Gentle market drift + fund-specific flows.
# Q2-2026: a mild, brief market wobble that recovers — AUM stays essentially flat-to-up, so
# the story is a resilient franchise, not a shrinking one.
# ----------------------------------------------------------------------------------------
def build_aum() -> pd.DataFrame:
    rows = []
    n = len(PERIOD_STRS)
    # market factor: near-flat drift with volatility (keeps total AUM near the $180B story),
    # then a mild Q2-2026 dip that recovers by June via q2_headwind.
    market = np.cumprod(1 + rng.normal(0.0006, 0.011, n))
    for pi, p in enumerate(PERIOD_STRS):
        # Q2-2026: a shallow mid-quarter dip that recovers (net ~flat by June)
        q2_headwind = 1.0
        if p in Q2_2026:
            idx = Q2_2026.index(p)
            q2_headwind = [0.995, 0.992, 1.001][idx]   # brief dip, recovered by Jun
        for _, f in fund_df.iterrows():
            # fund-specific organic flow trend (bps of AUM per month), private funds grow, some equity bleeds
            trend = {
                "Public Equity": 0.0000, "Hedge": 0.0012, "Fixed Income": 0.0000,
                "Credit": 0.0018, "Private Credit": 0.0038, "Private Equity": 0.0034,
                "Real Assets": 0.0022, "Multi-Asset": 0.0008,
            }[f["asset_class"]]
            flow = (1 + trend) ** pi
            noise = 1 + rng.normal(0, 0.006)
            aum = f["base_aum_b"] * 1e9 * market[pi] * flow * noise * q2_headwind
            rows.append((p, f["fund_id"], round(aum, 2)))
    return pd.DataFrame(rows, columns=["period", "fund_id", "aum_usd"])

aum_df = build_aum()

def total_aum(period: str) -> float:
    return aum_df.loc[aum_df.period == period, "aum_usd"].sum()

def avg_aum(periods: list[str]) -> float:
    return np.mean([total_aum(p) for p in periods])

# ----------------------------------------------------------------------------------------
# fact_flows — monthly gross inflows/outflows/net flows by fund (drives ORGANIC GROWTH, the
# flagship Investor Day metric). Net flow rate tracks the asset-class organic trend used in AUM,
# so flows and AUM are consistent; gross in/out decomposes net with realistic churn.
# ----------------------------------------------------------------------------------------
_ORG_TREND = {"Public Equity": 0.0000, "Hedge": 0.0012, "Fixed Income": 0.0000,
              "Credit": 0.0018, "Private Credit": 0.0038, "Private Equity": 0.0034,
              "Real Assets": 0.0022, "Multi-Asset": 0.0008}
flows_rows = []
for p in PERIOD_STRS:
    for _, f in fund_df.iterrows():
        fid = f["fund_id"]
        aum = float(aum_df[(aum_df.period == p) & (aum_df.fund_id == fid)]["aum_usd"].iloc[0])
        base_net_rate = _ORG_TREND[f["asset_class"]]
        # Q2-2026: modest equity/FI softness, but private markets inflows more than offset it —
        # the firm runs slightly POSITIVE organic growth (a healthy net-inflow story).
        if p in Q2_2026 and f["asset_class"] in ("Public Equity", "Fixed Income", "Multi-Asset"):
            base_net_rate -= 0.0015
        loc = np.random.default_rng(stable_seed(fid, p, "flow"))
        net_rate = base_net_rate + loc.normal(0, 0.0015)
        net = aum * net_rate
        # gross churn: gross_out sized to make net = in - out; redemption rate ~1-2%/mo of AUM
        gross_out = aum * (0.012 + abs(loc.normal(0, 0.004)))
        gross_in = gross_out + net
        flows_rows.append([p, period_first_day(p).isoformat(), fid,
                           round(max(0.0, gross_in), 2), round(gross_out, 2), round(net, 2)])
flows_df = pd.DataFrame(flows_rows, columns=["period", "period_date", "fund_id",
                                             "gross_inflow_usd", "gross_outflow_usd", "net_flow_usd"])

# ----------------------------------------------------------------------------------------
# Cost centers (function -> cost center) and vendors
# ----------------------------------------------------------------------------------------
COST_CENTERS = [
    # cc_id, name, function, business_unit
    ("CC10", "Portfolio Management",   "Investment Management", "Investment Management"),
    ("CC11", "Quant Research",         "Investment Management", "Investment Management"),
    ("CC12", "Trading & Execution",    "Investment Management", "Investment Management"),
    ("CC20", "Sales & Distribution",   "Distribution",          "Distribution"),
    ("CC21", "Marketing & Brand",      "Distribution",          "Distribution"),
    ("CC22", "Client Service",         "Distribution",          "Distribution"),
    ("CC30", "Fund Operations",        "Operations",            "Operations"),
    ("CC31", "Technology & Data",      "Operations",            "Technology"),
    ("CC32", "Finance & Compliance",   "Operations",            "Corporate"),
]
cc_df = pd.DataFrame(COST_CENTERS, columns=["cost_center_id", "cost_center", "function", "business_unit"])

VENDORS = [
    # vendor_name, vendor_category, cost_category
    ("AWS",                    "Cloud",        "Technology & Cloud"),
    ("Databricks",             "Cloud",        "Technology & Cloud"),
    ("Legacy data warehouse",  "Cloud",        "Technology & Cloud"),
    ("Microsoft Azure",        "Cloud",        "Technology & Cloud"),
    ("Workday (ERP & HRIS)",   "Enterprise",   "Technology & Cloud"),
    ("BlackLine (financial close)", "Enterprise", "Technology & Cloud"),
    ("ServiceNow (ITSM)",      "Enterprise",   "Technology & Cloud"),
    ("GitHub Enterprise",      "Software",     "Technology & Cloud"),
    ("Atlassian",              "Software",     "Technology & Cloud"),
    ("Bloomberg Terminal",     "Market Data",  "Market Data"),
    ("Refinitiv (LSEG)",       "Market Data",  "Market Data"),
    ("FactSet",                "Market Data",  "Market Data"),
    ("MSCI",                   "Market Data",  "Market Data"),
    ("S&P Global Market Intel","Market Data",  "Market Data"),
    ("Gerson Lehrman (GLG)",   "Research",     "Research"),
    ("Third Bridge",           "Research",     "Research"),
    ("Morningstar",            "Research",     "Research"),
    ("Broadridge",             "Fund Admin",   "Operations"),
    ("SS&C",                   "Fund Admin",   "Operations"),
    ("State Street (custody)", "Custody",      "Operations"),
    ("Salesforce",             "Software",     "Distribution"),
    ("LinkedIn / Events",      "Marketing",    "Distribution"),
    ("Payroll & Benefits",     "Comp",         "Compensation"),
]
vendor_df = pd.DataFrame(VENDORS, columns=["vendor_name", "vendor_category", "cost_category"])
vendor_df.insert(0, "vendor_id", [f"V{i+1:03d}" for i in range(len(vendor_df))])

COST_CATEGORIES = ["Compensation", "Technology & Cloud", "Market Data",
                   "Research", "Distribution", "Operations"]

# ----------------------------------------------------------------------------------------
# Target monthly OpEx by category (top-down), tuned so the annualized expense ratio moves
# from ~48 bps (Q1-2026) to ~52 bps (Q2-2026). Q2 ramp is concentrated in Compensation and
# Technology & Cloud (the research-team story). Everything else drifts organically.
# ----------------------------------------------------------------------------------------
# Baseline category share of a ~ $72.8M/month Q1 OpEx run-rate.
BASE_MONTHLY = 72_800_000.0
BASE_SHARE = {
    "Compensation":        0.550,
    "Technology & Cloud":  0.140,
    "Market Data":         0.100,
    "Operations":          0.090,
    "Distribution":        0.080,
    "Research":            0.040,
}
assert abs(sum(BASE_SHARE.values()) - 1.0) < 1e-9

# The research-team ramp: 45 quant/ML researchers hired starting 2026-04.
RESEARCH_HIRES = 45
RESEARCH_HIRE_COMP = 400_000            # avg all-in annual comp of a new quant researcher
RESEARCH_COMP_RAMP_MO = RESEARCH_HIRES * RESEARCH_HIRE_COMP / 12.0   # ≈ $1.5M/month once fully ramped
# Their model-training / backtesting compute adds a moderate, well-governed cloud step-up:
RESEARCH_CLOUD_RAMP_MO = 900_000        # ≈ $0.9M/month incremental compute in Q2 (moderate)

def research_ramp_factor(period: str) -> float:
    """0 outside Q2-2026; ramps 0.55→0.85→1.00 across Apr→Jun as hires onboard."""
    if period in Q2_2026:
        return [0.55, 0.85, 1.00][Q2_2026.index(period)]
    return 0.0

def category_base_target(period: str, category: str) -> float:
    """Baseline monthly target $ for a category, BEFORE the research ramp."""
    pi = PERIOD_STRS.index(period)
    infl = (1 + 0.04 / 12) ** pi                      # ~4%/yr organic inflation
    base = BASE_MONTHLY * BASE_SHARE[category] * infl
    local = np.random.default_rng(stable_seed(period, category))   # deterministic noise
    # Realistic month-to-month lumpiness (accrual timing, true-ups, one-offs). Larger for the
    # smaller discretionary lines; comp is smoother (payroll). Keeps rows from looking synthetic.
    vol = {"Compensation": 0.018, "Technology & Cloud": 0.045, "Market Data": 0.05,
           "Research": 0.07, "Distribution": 0.055, "Operations": 0.05}.get(category, 0.04)
    base *= 1 + local.normal(0, vol)
    return round(base, 2)

def category_target(period: str, category: str) -> float:
    """Total monthly target $ = baseline + Q2 research ramp (comp & cloud only)."""
    base = category_base_target(period, category)
    ramp = research_ramp_factor(period)
    if category == "Compensation":
        base += RESEARCH_COMP_RAMP_MO * ramp
    elif category == "Technology & Cloud":
        base += RESEARCH_CLOUD_RAMP_MO * ramp
    return round(base, 2)

# ----------------------------------------------------------------------------------------
# Largest-remainder allocation: split `total` cents across weights so parts sum EXACTLY.
# ----------------------------------------------------------------------------------------
def allocate_exact(total_usd: float, weights: np.ndarray) -> np.ndarray:
    """Return a vector (USD, 2dp) summing exactly to round(total_usd, 2)."""
    total_cents = int(round(total_usd * 100))
    w = np.asarray(weights, dtype=float)
    if w.sum() <= 0:
        w = np.ones_like(w)
    w = w / w.sum()
    raw = w * total_cents
    floor = np.floor(raw).astype(np.int64)
    remainder = total_cents - int(floor.sum())
    frac = raw - floor
    order = np.argsort(-frac)
    for i in range(remainder):
        floor[order[i % len(floor)]] += 1
    return floor / 100.0

# ----------------------------------------------------------------------------------------
# dim_employee + fact_headcount — Compensation decomposes into people.
# ----------------------------------------------------------------------------------------
TEAM_TO_CC = {
    "Portfolio Management": "CC10", "Quant Research": "CC11", "Trading": "CC12",
    "Sales": "CC20", "Marketing": "CC21", "Client Service": "CC22",
    "Fund Operations": "CC30", "Technology": "CC31", "Finance & Compliance": "CC32",
}
# baseline headcount by team (pre-ramp)
TEAM_BASE_HC = {
    "Portfolio Management": 95, "Quant Research": 120, "Trading": 55,
    "Sales": 90, "Marketing": 40, "Client Service": 70,
    "Fund Operations": 130, "Technology": 110, "Finance & Compliance": 70,
}
TEAM_COMP = {  # avg all-in annual comp by team
    "Portfolio Management": 720_000, "Quant Research": 410_000, "Trading": 480_000,
    "Sales": 360_000, "Marketing": 220_000, "Client Service": 180_000,
    "Fund Operations": 165_000, "Technology": 260_000, "Finance & Compliance": 210_000,
}

def build_employees() -> pd.DataFrame:
    rows = []
    eid = 0
    for team, hc in TEAM_BASE_HC.items():
        for _ in range(hc):
            eid += 1
            # start dates spread historically; most predate the window
            start_off = int(rng.integers(-2500, 0))     # days before 2024-01-01
            base_comp = max(90_000, rng.normal(TEAM_COMP[team], TEAM_COMP[team] * 0.22))
            rows.append([f"E{eid:04d}", team, TEAM_TO_CC[team], base_comp,
                         (date(2024, 1, 1) + pd.Timedelta(days=start_off)).isoformat(), None,
                         "baseline"])
    # The Q2-2026 research ramp: 45 quant researchers, staggered April→June
    hire_months = (["2026-04"] * 20) + (["2026-05"] * 15) + (["2026-06"] * 10)
    for i, hm in enumerate(hire_months):
        eid += 1
        base_comp = max(300_000, rng.normal(RESEARCH_HIRE_COMP, 60_000))
        rows.append([f"E{eid:04d}", "Quant Research", "CC11", base_comp,
                     period_first_day(hm).isoformat(), None, "research expansion 2026"])
    df = pd.DataFrame(rows, columns=["employee_id", "team", "cost_center_id",
                                     "annual_comp_usd", "start_date", "end_date", "cohort"])
    return df

emp_df = build_employees()

def active_employees(period: str) -> pd.DataFrame:
    first = period_first_day(period)
    start = pd.to_datetime(emp_df["start_date"]).dt.date
    return emp_df[start <= first]

# ----------------------------------------------------------------------------------------
# Build the GL (master ledger). For each period × category, hit the category target and
# decompose into cost-center × vendor lines. Compensation lines are anchored to the actual
# active-employee comp (scaled to the target); Technology & Cloud carves out a cloud portion.
# ----------------------------------------------------------------------------------------
def cc_weights_for_category(category: str) -> pd.Series:
    """Relative weight of each cost center's spend within a category."""
    W = {
        "Compensation": {  # every cost center has comp; weight by headcount*avgcomp
            cc: TEAM_BASE_HC.get(team, 0) * TEAM_COMP.get(team, 0)
            for team, cc in TEAM_TO_CC.items()
        },
        "Technology & Cloud": {"CC31": 0.62, "CC11": 0.24, "CC10": 0.06, "CC30": 0.05, "CC12": 0.03},
        "Market Data":        {"CC10": 0.34, "CC11": 0.30, "CC12": 0.18, "CC32": 0.10, "CC30": 0.08},
        "Research":           {"CC11": 0.55, "CC10": 0.35, "CC12": 0.10},
        "Distribution":       {"CC20": 0.42, "CC21": 0.28, "CC22": 0.30},
        "Operations":         {"CC30": 0.46, "CC32": 0.30, "CC31": 0.14, "CC12": 0.10},
    }[category]
    return pd.Series(W, dtype=float)

def vendors_for_category(category: str) -> pd.DataFrame:
    return vendor_df[vendor_df.cost_category == category]

gl_rows = []
cloud_rows = []
headcount_rows = []
gl_id = 0

for p in PERIOD_STRS:
    # --- Compensation: anchor to active employees, scale to target -------------------
    comp_target = category_target(p, "Compensation")
    act = active_employees(p).copy()
    act["monthly_comp"] = act["annual_comp_usd"] / 12.0
    scale = comp_target / act["monthly_comp"].sum()
    act["monthly_comp"] *= scale
    # headcount fact (by team / cost center)
    hc = (act.groupby(["team", "cost_center_id"])
             .agg(headcount=("employee_id", "count"),
                  comp_usd=("monthly_comp", "sum")).reset_index())
    # reconcile comp to target to the cent across teams
    exact = allocate_exact(comp_target, hc["comp_usd"].to_numpy())
    hc["comp_usd"] = exact
    for _, r in hc.iterrows():
        headcount_rows.append([p, r["team"], r["cost_center_id"], int(r["headcount"]),
                               round(r["comp_usd"], 2)])
    # GL: one Compensation line per cost center (vendor = Payroll & Benefits)
    payroll_vid = vendor_df.loc[vendor_df.vendor_name == "Payroll & Benefits", "vendor_id"].iloc[0]
    for _, r in hc.iterrows():
        gl_id += 1
        gl_rows.append([f"GL{gl_id:06d}", p, r["cost_center_id"], "Compensation",
                        payroll_vid, round(r["comp_usd"], 2),
                        f"Payroll — {r['team']}"])

    # --- Technology & Cloud: carve cloud portion into cloud_billing, rest = software -
    # Baseline tech spend is distributed by fixed cost-center weights; the Q2 research
    # compute ramp is added ENTIRELY to the Quant Research cost center (CC11), so the
    # cloud spike is literally traceable to the research-team expansion.
    tech_base = category_base_target(p, "Technology & Cloud")
    tech_ramp = RESEARCH_CLOUD_RAMP_MO * research_ramp_factor(p)
    cc_w = cc_weights_for_category("Technology & Cloud")
    cc_amounts = pd.Series(allocate_exact(tech_base, cc_w.to_numpy()), index=cc_w.index)
    cc_amounts["CC11"] = round(cc_amounts["CC11"] + tech_ramp, 2)
    # Within tech, three buckets: ~62% cloud compute/storage, ~24% enterprise apps
    # (ERP/HRIS, financial close, ITSM), ~14% software/dev tools — a realistic AWM tech stack.
    cloud_vendors = vendor_df[(vendor_df.cost_category == "Technology & Cloud") &
                              (vendor_df.vendor_category == "Cloud")]
    ent_vendors = vendor_df[(vendor_df.cost_category == "Technology & Cloud") &
                            (vendor_df.vendor_category == "Enterprise")]
    sw_vendors = vendor_df[(vendor_df.cost_category == "Technology & Cloud") &
                           (vendor_df.vendor_category == "Software")]
    for cc_id, amt in cc_amounts.items():
        cloud_amt = round(amt * 0.62, 2)
        ent_amt = round(amt * 0.24, 2)
        sw_amt = round(amt - cloud_amt - ent_amt, 2)
        # cloud split across cloud vendors. Databricks is a MODERATE, well-governed line — not
        # the biggest vendor. AWS infra leads; the legacy on-prem warehouse is the redundant
        # spend the efficiency story targets (retire onto the lakehouse).
        if cc_id == "CC11":
            cw = np.array([0.58, 0.24, 0.05, 0.13])   # AWS, Databricks, Legacy DW, Azure
        else:
            cw = np.array([0.42, 0.20, 0.22, 0.16])   # AWS, Databricks, Legacy DW, Azure
        cvals = allocate_exact(cloud_amt, cw)
        for j, vrow in enumerate(cloud_vendors.itertuples()):
            usage = round(cvals[j] / 12.5, 2)   # synthetic DBU/compute-unit proxy
            cloud_rows.append([p, vrow.vendor_id, vrow.vendor_name, cc_id,
                               "compute/storage", usage, "unit", round(float(cvals[j]), 2)])
        # GL line: cloud total for this cost center (per cloud vendor)
        for j, vrow in enumerate(cloud_vendors.itertuples()):
            if cvals[j] <= 0:
                continue
            gl_id += 1
            gl_rows.append([f"GL{gl_id:06d}", p, cc_id, "Technology & Cloud",
                            vrow.vendor_id, round(float(cvals[j]), 2),
                            f"{vrow.vendor_name} cloud usage"])
        # GL line: enterprise applications (ERP/HRIS, financial close, ITSM)
        ent_w = np.array([0.45, 0.30, 0.25])   # Workday, BlackLine, ServiceNow
        evals = allocate_exact(ent_amt, ent_w)
        for j, vrow in enumerate(ent_vendors.itertuples()):
            gl_id += 1
            gl_rows.append([f"GL{gl_id:06d}", p, cc_id, "Technology & Cloud",
                            vrow.vendor_id, round(float(evals[j]), 2),
                            f"{vrow.vendor_name} subscription"])
        # GL line: software licenses / dev tools
        sw_w = np.ones(len(sw_vendors))
        svals = allocate_exact(sw_amt, sw_w)
        for j, vrow in enumerate(sw_vendors.itertuples()):
            gl_id += 1
            gl_rows.append([f"GL{gl_id:06d}", p, cc_id, "Technology & Cloud",
                            vrow.vendor_id, round(float(svals[j]), 2),
                            f"{vrow.vendor_name} licenses"])

    # --- Other categories: decompose target into cost-center × vendor lines ----------
    for category in ["Market Data", "Research", "Distribution", "Operations"]:
        target = category_target(p, category)
        cc_w = cc_weights_for_category(category)
        cc_amounts = pd.Series(allocate_exact(target, cc_w.to_numpy()), index=cc_w.index)
        vs = vendors_for_category(category)
        for cc_id, amt in cc_amounts.items():
            vw = np.ones(len(vs))
            vvals = allocate_exact(amt, vw)
            for j, vrow in enumerate(vs.itertuples()):
                gl_id += 1
                gl_rows.append([f"GL{gl_id:06d}", p, cc_id, category,
                                vrow.vendor_id, round(float(vvals[j]), 2),
                                f"{vrow.vendor_name}"])

gl_df = pd.DataFrame(gl_rows, columns=["gl_id", "period", "cost_center_id", "cost_category",
                                       "vendor_id", "amount_usd", "memo"])
cloud_df = pd.DataFrame(cloud_rows, columns=["period", "vendor_id", "vendor_name",
                                             "cost_center_id", "service", "usage_qty",
                                             "usage_unit", "amount_usd"])
headcount_df = pd.DataFrame(headcount_rows, columns=["period", "team", "cost_center_id",
                                                     "headcount", "comp_usd"])

# ----------------------------------------------------------------------------------------
# fact_allocation — distribute each (period, category) GL total across funds by drivers.
# Driver basis per category; reconciles to GL to the cent.
# ----------------------------------------------------------------------------------------
def fund_driver_weights(period: str, category: str) -> pd.Series:
    """Weight per fund for allocating a category's cost."""
    a = aum_df[aum_df.period == period].set_index("fund_id")["aum_usd"]
    fw = fund_df.set_index("fund_id")
    if category in ("Distribution", "Operations", "Market Data"):
        # AUM-weighted
        w = a
    elif category in ("Compensation", "Research", "Technology & Cloud"):
        # AUM weighted by cost intensity (complex strategies consume more research/comp/compute)
        w = a * fw["cost_intensity"]
    else:
        w = a
    return w

alloc_rows = []
BASIS = {"Distribution": "AUM", "Operations": "AUM", "Market Data": "AUM",
         "Compensation": "AUM×cost-intensity", "Research": "AUM×cost-intensity",
         "Technology & Cloud": "AUM×cost-intensity"}
for p in PERIOD_STRS:
    cat_totals = gl_df[gl_df.period == p].groupby("cost_category")["amount_usd"].sum()
    for category, total in cat_totals.items():
        w = fund_driver_weights(p, category)
        w = w.reindex(fund_df["fund_id"]).fillna(0.0)
        vals = allocate_exact(float(total), w.to_numpy())
        for fid, val, drv in zip(fund_df["fund_id"], vals, w.to_numpy()):
            alloc_rows.append([p, category, fid, BASIS[category], round(float(drv), 2),
                               round(float(val), 2)])
alloc_df = pd.DataFrame(alloc_rows, columns=["period", "cost_category", "fund_id",
                                             "basis", "driver_value", "allocated_amount_usd"])

# ----------------------------------------------------------------------------------------
# fact_plan_budget — the plan assumed a flat ~48 bps and AUM GROWTH (no outflows, no ramp).
# So actuals miss plan on both cost (research ramp) and AUM (outflows) → unfavorable variance.
# ----------------------------------------------------------------------------------------
plan_rows = []
for p in PERIOD_STRS:
    pi = PERIOD_STRS.index(p)
    infl = (1 + 0.03 / 12) ** pi          # plan assumed a leaner 3%/yr cost inflation
    for category in COST_CATEGORIES:
        base = BASE_MONTHLY * BASE_SHARE[category] * infl   # plan = baseline, NO Q2 ramp
        plan_rows.append([p, category, round(base, 2)])
plan_df = pd.DataFrame(plan_rows, columns=["period", "cost_category", "budget_amount_usd"])

# plan AUM: anchored to the actual starting total, assumed steady ~4%/yr growth to ~$188B by
# mid-2026 (no Q2-2026 drawdown) — so actual diverges below plan in 2026 (outflow story).
_aum_start = total_aum(PERIOD_STRS[0])
plan_aum_rows = []
for pi, p in enumerate(PERIOD_STRS):
    plan_total_aum = _aum_start * (1 + 0.04 / 12) ** pi
    plan_aum_rows.append([p, round(plan_total_aum, 2)])
plan_aum_df = pd.DataFrame(plan_aum_rows, columns=["period", "plan_aum_usd"])

# ----------------------------------------------------------------------------------------
# fact_revenue — full buy-side revenue model by period × fund:
#   management fee (AUM × fee_bps), performance fee (lumpy, crystallizes on quarter-ends for
#   strategies with a perf_fee_rate, gated by a synthetic gross-return signal), and net interest
#   income (private credit / distressed / real assets). All monthly.
# ----------------------------------------------------------------------------------------
fund_by_id = fund_df.set_index("fund_id")
rev_rows = []
for p in PERIOD_STRS:
    pi = PERIOD_STRS.index(p)
    _, mth = map(int, p.split("-"))
    quarter_end = mth in (3, 6, 9, 12)
    for fid in fund_df["fund_id"]:
        f = fund_by_id.loc[fid]
        aum = float(aum_df[(aum_df.period == p) & (aum_df.fund_id == fid)]["aum_usd"].iloc[0])
        mgmt = aum * f["fee_bps"] / 10000 / 12
        # net interest: annualized bps on AUM, accrued monthly — with rate/timing wobble so the
        # line isn't a dead-flat synthetic-looking number month to month.
        _ni = np.random.default_rng(stable_seed(fid, p, "netint"))
        net_int = aum * f["net_interest_bps"] / 10000 / 12 * (1 + _ni.normal(0, 0.06))
        # performance fee: only crystallizes at quarter-end, only if perf_fee_rate>0, scaled by a
        # deterministic per-(fund,quarter) gross-return draw; Q2-2026 markets weak → fewer perf fees.
        perf = 0.0
        if quarter_end and f["perf_fee_rate"] > 0:
            local = np.random.default_rng(stable_seed(fid, p))
            gross_ret = local.normal(0.020, 0.030)          # quarterly gross return over hurdle
            if p in Q2_2026:
                gross_ret -= 0.030                           # weak Q2 markets → perf fees compress
            if gross_ret > 0:
                perf = aum * f["perf_fee_rate"] * max(0.0, gross_ret) * 0.22  # crystallized share
        rev_rows.append([p, period_first_day(p).isoformat(), fid,
                         round(mgmt, 2), round(perf, 2), round(net_int, 2),
                         round(mgmt + perf + net_int, 2)])
rev_df = pd.DataFrame(rev_rows, columns=["period", "period_date", "fund_id",
                                         "mgmt_fee_usd", "perf_fee_usd", "net_interest_usd", "revenue_usd"])

# ----------------------------------------------------------------------------------------
# fact_pnl — the firm P&L by period × line_item with three scenarios: Plan / Reforecast / Actual.
# Revenue lines from fact_revenue; expense lines from the GL by cost category. Reforecast = a
# monthly re-estimate that sits between plan and actual (captures the research ramp earlier than
# plan but slightly under-calls the AUM outflow). This powers the Live P&L Tracker (Scene 2).
# ----------------------------------------------------------------------------------------
REV_LINES = ["Management fees", "Performance fees", "Net interest income"]
EXP_LINES = ["Compensation", "Technology & data", "Market data", "Research", "Distribution", "Operations"]
_gl_cat_to_line = {"Compensation": "Compensation", "Technology & Cloud": "Technology & data",
                   "Market Data": "Market data", "Research": "Research",
                   "Distribution": "Distribution", "Operations": "Operations"}

def _actual_pnl(period):
    r = rev_df[rev_df.period == period]
    lines = {"Management fees": r["mgmt_fee_usd"].sum(), "Performance fees": r["perf_fee_usd"].sum(),
             "Net interest income": r["net_interest_usd"].sum()}
    g = gl_df[gl_df.period == period].groupby("cost_category")["amount_usd"].sum()
    for cat, ln in _gl_cat_to_line.items():
        lines[ln] = float(g.get(cat, 0.0))
    return lines

pnl_rows = []
# Plan multipliers anchored to actuals, so variances land in a realistic, story-driven band.
# Story: in 2026 mgmt fees run BELOW plan (AUM outflows), perf fees BELOW plan (weak markets),
# and expenses run ABOVE plan (research ramp) — an unfavorable operating-margin quarter.
def _plan_mult(ln, is2026):
    if not is2026:
        # historical: plan tracks actual closely (small symmetric noise handled below)
        return {"Management fees": 1.01, "Performance fees": 1.05, "Net interest income": 1.00}.get(ln, 0.99)
    return {  # 2026: a realistic MIX — mostly on/ahead of plan, with performance fees the one
              # genuine soft spot (weak markets) and the expense ratio the improvable item.
        "Management fees": 0.99,        # actual ~1% AHEAD of plan (AUM holding, net inflows)
        "Performance fees": 1.16,       # actual ~14% below plan — the one soft spot (weak Q2 markets)
        "Net interest income": 0.96,    # actual ~4% ahead of plan (credit spreads held)
        "Compensation": 0.99,           # actual ~1% above plan (research ramp mostly budgeted)
        "Technology & data": 0.975,     # actual ~2-3% above plan — moderate, in line
        "Market data": 1.00, "Research": 0.99, "Distribution": 1.00, "Operations": 1.00,
    }.get(ln, 0.99)
for p in PERIOD_STRS:
    pi = PERIOD_STRS.index(p)
    yr = int(p.split('-')[0])
    act = _actual_pnl(p)
    for ln in REV_LINES + EXP_LINES:
        a = round(act.get(ln, 0.0), 2)
        is_rev = ln in REV_LINES
        mult = _plan_mult(ln, yr >= 2026)
        # deterministic small noise on the plan so historical months aren't a perfect match
        noise = np.random.default_rng(stable_seed(p, ln)).normal(0, 0.015)
        plan = a * mult * (1 + noise)
        # Reforecast: a mid-period re-estimate ~55% of the way from plan to actual
        refc = plan + (a - plan) * 0.55
        pnl_rows.append([p, period_first_day(p).isoformat(), ln, "Revenue" if is_rev else "Expense",
                         round(plan, 2), round(refc, 2), a])
pnl_df = pd.DataFrame(pnl_rows, columns=["period", "period_date", "line_item", "line_type",
                                         "plan_usd", "reforecast_usd", "actual_usd"])

# ----------------------------------------------------------------------------------------
# fact_assumption — governed planning assumptions (Scene 1). Each has owner/timestamp/approval/
# version/comment. These are the inputs the CFO governs; the app can edit + write back.
# ----------------------------------------------------------------------------------------
ASSUMPTIONS = [
    # id, category, name, value, prior_value, unit, owner, business_line, status,
    #   impact_usd (annual P&L $ of the change), impact_bps (expense-ratio bps of the change),
    #   basis (what the assumption is applied to), comment
    ("A01", "Revenue",   "Blended management fee", 50.0, 50.0, "bps", "Priya Shah", "Distribution", "approved",
     0, 0.0, "Applied to average AUM across all funds", "Held flat vs prior quarter"),
    ("A02", "Revenue",   "AUM net flow (annual)", -4.0, -2.0, "%", "Priya Shah", "Distribution", "pending",
     -7_100_000, 1.9, "Net subscriptions/redemptions as % of opening AUM", "Revised down −2%→−4%: passive outflows accelerated in international equity — awaiting CFO sign-off"),
    ("A03", "Revenue",   "Performance fee probability", 55.0, 70.0, "%", "Marcus Lee", "Investment Management", "pending",
     -24_600_000, 0.0, "Probability that hedge/PE/credit strategies clear their hurdle and crystallize carry", "Revised down 70%→55%: weak Q2 markets lowered crystallization odds"),
    ("A04", "Revenue",   "Net interest margin (credit)", 90.0, 90.0, "bps", "Marcus Lee", "Investment Management", "approved",
     0, 0.0, "Net spread on private-credit / distressed AUM", "Private credit spread assumption; held"),
    ("A05", "Expenses",  "Compensation ratio", 50.0, 50.0, "% of rev", "Dana Ruiz", "Corporate", "approved",
     0, 0.0, "Total compensation as % of total revenue", "Comp as % of revenue; held"),
    ("A06", "Expenses",  "Research headcount adds", 45.0, 0.0, "FTE", "Marcus Lee", "Investment Management", "pending",
     18_000_000, 1.1, "Incremental quant/ML researchers at ~$400K all-in each", "2026 quant/ML research expansion (0→45 FTE) — awaiting CFO sign-off"),
    ("A07", "Expenses",  "Technology & data spend growth", 12.0, 8.0, "%", "Ken Ito", "Technology", "pending",
     2_000_000, 1.2, "YoY growth on the technology & data cost base", "Data-vendor spend revised UP $2M — awaiting CFO sign-off"),
    ("A08", "Expenses",  "Cloud compute unit cost", -8.0, -3.0, "%", "Ken Ito", "Technology", "pending",
     -1_400_000, -0.8, "Blended $/compute-unit change from committed-rate mix", "Committed-rate savings deepened −3%→−8% — awaiting CFO sign-off"),
    ("A09", "Expenses",  "Distribution cost per $ flow", 15.0, 15.0, "bps", "Priya Shah", "Distribution", "approved",
     0, 0.0, "Client-acquisition cost on gross flows", "CAC on gross flows; held"),
    ("A10", "Headcount", "Total headcount", 870.0, 825.0, "FTE", "Dana Ruiz", "Corporate", "pending",
     18_000_000, 1.1, "Firm-wide FTE (drives compensation)", "Revised up 825→870 FTE incl. 45 research adds — awaiting CFO sign-off"),
    ("A11", "Headcount", "Fund operations FTEs", 130.0, 138.0, "FTE", "Elena Novak", "Operations", "pending",
     -2_100_000, -1.3, "Fund-accounting & ops FTE (consolidation candidate)", "Consolidation could cut 8 FTE as automation lands"),
    ("A12", "Expenses",  "Vendor consolidation savings", 3.2, 0.0, "bps", "Ken Ito", "Technology", "proposed",
     -6_100_000, -3.2, "Expense-ratio savings from retiring overlapping vendors", "Legacy warehouse→lakehouse + market-data rationalization; agent-proposed"),
]
assumption_df = pd.DataFrame(ASSUMPTIONS, columns=[
    "assumption_id", "category", "name", "value", "prior_value", "unit", "owner", "business_line",
    "status", "impact_usd", "impact_bps", "basis", "comment"])
assumption_df["last_updated"] = "2026-06-27"
assumption_df["version"] = 3

# fact_assumption_detail — the line-item COMPONENTS behind each assumption, so the CFO sees
# exactly what a change is made of before approving it.
ASSUMPTION_DETAIL = [
    # assumption_id, component, driver, delta_usd (annual), note
    ("A07", "Bloomberg terminal seats (+18)", "Investment team growth", 1_200_000, "Additional PM/analyst seats for the research expansion"),
    ("A07", "Credit-data subscription (new)", "Private Credit fund launch", 500_000, "Moody's/S&P credit analytics for the new strategy"),
    ("A07", "MSCI ESG & risk analytics", "ESG mandate coverage", 300_000, "Expanded ESG data for client reporting"),
    ("A03", "Long/Short Equity carry", "Weak Q2 equity markets", -11_400_000, "Below high-water mark; no crystallization"),
    ("A03", "Event-Driven carry", "Deal spreads compressed", -7_800_000, "Fewer catalysts cleared the hurdle"),
    ("A03", "Buyout / PE carry timing", "Exit slippage to H2", -5_400_000, "Realizations pushed to later quarters"),
    ("A02", "International Equity redemptions", "3 large institutional redemptions", -5_600_000, "Reallocation to passive"),
    ("A02", "Private Credit inflows (offset)", "New commitments", 1_900_000, "Partial offset from credit demand"),
    ("A02", "EM Debt net outflow", "Risk-off flows", -3_400_000, "Emerging-market debt bleed"),
    ("A12", "Legacy on-prem warehouse retirement", "Lakehouse consolidation", -3_700_000, "Duplicate warehouse eliminated"),
    ("A12", "Refinitiv/S&P overlap", "Market-data rationalization", -2_400_000, "Overlapping coverage at renewal"),
    ("A06", "20 researchers (Apr cohort)", "Quant platform build-out", 8_000_000, "Onboarded April 2026"),
    ("A06", "15 researchers (May cohort)", "ML backtesting team", 6_000_000, "Onboarded May 2026"),
    ("A06", "10 researchers (Jun cohort)", "GenAI research", 4_000_000, "Onboarded June 2026"),
]
assumption_detail_df = pd.DataFrame(ASSUMPTION_DETAIL, columns=[
    "assumption_id", "component", "driver", "delta_usd", "note"])

# ----------------------------------------------------------------------------------------
# fact_scenario — parameterized scenarios (Scene 4): Base / AUM Stress / Efficiency Target.
# Outputs computed from the actual Q2 baseline so they're internally consistent.
# ----------------------------------------------------------------------------------------
_q2p = Q2_2026
_q2_opex = gl_df[gl_df.period.isin(_q2p)]["amount_usd"].sum()
_q2_rev = rev_df[rev_df.period.isin(_q2p)]["revenue_usd"].sum()
_q2_aum_avg = np.mean([total_aum(p) for p in _q2p])
def _scen(aum_delta, perf_mult, cost_delta):
    aum = _q2_aum_avg * (1 + aum_delta)
    # revenue scales: mgmt+net-int with AUM, perf fees by perf_mult
    perf_q2 = rev_df[rev_df.period.isin(_q2p)]["perf_fee_usd"].sum()
    nonperf = (_q2_rev - perf_q2) * (1 + aum_delta)
    rev = nonperf + perf_q2 * perf_mult
    opex = _q2_opex * (1 + cost_delta)
    er = opex * 4 / aum * 10000
    return round(er, 2), round(rev, 2), round(opex, 2), round(aum, 2)
scen_rows = []
for name, ad, pm, cd, note in [
    ("Base Case", 0.0, 1.0, 0.0, "Current trajectory"),
    ("AUM Stress", -0.15, 0.0, 0.0, "AUM −15%, performance fees → 0"),
    ("Efficiency Target", 0.0, 1.0, -0.10, "10% cost reduction program"),
]:
    er, rev, opex, aum = _scen(ad, pm, cd)
    scen_rows.append([name, note, round(ad*100,1), round(pm*100,1), round(cd*100,1), er, rev, opex, aum])
scenario_df = pd.DataFrame(scen_rows, columns=[
    "scenario", "note", "aum_delta_pct", "perf_fee_mult_pct", "cost_delta_pct",
    "expense_ratio_bps", "revenue_usd", "opex_usd", "avg_aum_usd"])

# ----------------------------------------------------------------------------------------
# fact_investor_day_target — the multi-year (2026→2029) financial framework the CFO commits to
# at Investor Day. Each metric: current baseline + Base / Downside / Upside 3-yr target, framed
# the way real AWM managers frame it, and each tied to a governed source. Grounded in the real
# Meridian numbers (Q2 annualized) + docs/research/investor-day.md benchmark ranges.
# ----------------------------------------------------------------------------------------
_q2_rev_ann = _q2_rev * 4
_q2_opex_ann = _q2_opex * 4
_q2_margin = (_q2_rev_ann - _q2_opex_ann) / _q2_rev_ann * 100
_q2_mgmt_ann = rev_df[rev_df.period.isin(_q2p)]["mgmt_fee_usd"].sum() * 4
_blended_fee_bps = _q2_mgmt_ann / _q2_aum_avg * 10000
# current organic growth = annualized Q2 net flow / beginning AUM
_q2_netflow_ann = flows_df[flows_df.period.isin(_q2p)]["net_flow_usd"].sum() * 4
_org_growth = _q2_netflow_ann / total_aum("2026-03") * 100
INVESTOR_DAY = [
    # metric, unit, current, base_target, downside, upside, framing, source
    ("Organic base fee growth", "% / yr", round(_org_growth,1), 5.0, 2.0, 7.0,
     "through the market cycle", "fact_flows net flows ÷ beginning AUM"),
    ("AUM", "$B", round(_q2_aum_avg/1e9,0), 245.0, 205.0, 275.0,
     "by FY2029, assuming flat markets with upside", "fact_aum + net-flow compounding"),
    # Revenue scales roughly with AUM growth (+33%) plus perf-fee normalization off a weak-market
    # trough — a credible ~$2.1B, not a fee-expansion story. Fee rate is DEFENDED near current
    # (mix shift to alternatives offsets passive compression), not expanded.
    ("Total revenue", "$B / yr", round(_q2_rev_ann/1e9,2), 2.1, 1.8, 2.4,
     "by FY2029, on AUM growth + perf-fee normalization", "fact_revenue annualized + growth"),
    ("Effective fee rate", "bps", round(_blended_fee_bps,1), 57.0, 53.0, 60.0,
     "defend rate via mix shift to alternatives amid passive compression", "management fee ÷ average AUM"),
    # Margin expands from a trough quarter (weak markets, research ramp) through normalization
    # and operating leverage to a peer-competitive ~42%.
    ("Adjusted operating margin", "%", round(_q2_margin,1), 42.0, 38.0, 45.0,
     "through the cycle via operating leverage (vs ~45% peer)", "P&L operating margin + operating leverage"),
    ("Adjusted opex growth", "% / yr", 6.0, 5.0, 7.0, 4.0,
     "cost discipline; below revenue growth", "fact_pnl expense lines"),
    ("Adjusted EPS growth", "% / yr", 9.0, 12.0, 6.0, 16.0,
     "compound annual to FY2029", "operating income ÷ shares"),
    ("Capital return (payout)", "% of FCF", 70.0, 75.0, 65.0, 85.0,
     "dividend + buyback", "capital plan"),
    ("Private markets % of revenue", "%", 18.0, 30.0, 25.0, 34.0,
     "the growth engine", "fact_tech_initiative + revenue mix"),
]
investor_day_df = pd.DataFrame(INVESTOR_DAY, columns=[
    "metric", "unit", "current_value", "base_target", "downside_target", "upside_target",
    "framing", "source"])
investor_day_df["horizon"] = "FY2029"

# investor_day_signoff — governed write-back for the CFO Investor Day approval (starts empty-ish).
investor_day_signoff_df = pd.DataFrame([
    ["IDPKG-2026", "Investor Day 2026 — path to FY2029", "draft", None, None, None]
], columns=["package_id", "title", "status", "approved_by", "approved_at", "note"])

# ----------------------------------------------------------------------------------------
# fact_investor_day_trajectory — yearly FY2024→FY2029 series powering the signature AWM
# Investor Day slides: AUM by mix (with the shift to alternatives/private), revenue by type
# (base mgmt fees / performance fees / net interest), net flows & organic growth, and the
# capital-return history (dividends, buybacks, dividend/share). FY24-25 ~ actuals, FY26 = this
# year, FY27-29 = the committed base-case path (ties to fact_investor_day_target endpoints).
# ----------------------------------------------------------------------------------------
_YEARS = [2024, 2025, 2026, 2027, 2028, 2029]
# AUM path ($B): flat-ish base then rising to the 245 base target.
_aum_path = [176, 181, 190, 208, 225, 245]
# Alternatives/private share of AUM rises (the mix-shift story): liquid active gives way to
# private credit / PE / real assets / hedge over the horizon.
_alts_share = [0.34, 0.36, 0.39, 0.43, 0.47, 0.52]      # alternatives + private markets
_pe_share   = [0.15, 0.16, 0.18, 0.21, 0.24, 0.27]      # of which private markets (subset)
# Effective fee rate defended ~flat despite passive compression (bps).
_fee_bps    = [60.5, 59.5, 58.8, 58.2, 57.6, 57.0]
# Organic growth %: the turnaround from outflows to +5% through the cycle.
_org_pct    = [-1.8, -0.6, 1.2, 3.0, 4.2, 5.0]
# Operating margin expansion.
_margin_pct = [36.5, 37.8, 37.3, 39.0, 40.8, 42.0]
# FCF payout ratio building 70% -> 75%.
_payout_pct = [68, 69, 70, 72, 74, 75]

traj_rows = []
for i, yr in enumerate(_YEARS):
    aum_b = _aum_path[i]
    alts_b = round(aum_b * _alts_share[i], 1)
    private_b = round(aum_b * _pe_share[i], 1)
    liquid_b = round(aum_b - alts_b, 1)                  # liquid active + index
    # Revenue by type ($B): base mgmt fees = AUM × fee rate (the recurring core); performance
    # fees a modest, growing fraction of base fees as the alternatives mix rises (~15%→25%);
    # net interest small. Total lands ~$1.6B now → ~$2.1B FY29, tying to the targets.
    mgmt_b = round(aum_b * _fee_bps[i] / 10000, 2)
    perf_ratio = 0.15 + (_alts_share[i] - 0.34) * 0.5      # 15% of base fees, rising with alts mix
    perf_b = round(mgmt_b * perf_ratio, 2)
    netint_b = round(0.12 + i * 0.015, 2)                  # ~$0.12B, slowly growing
    total_rev_b = round(mgmt_b + perf_b + netint_b, 2)
    # Net flows ($B) = organic growth × beginning AUM.
    beg = _aum_path[i - 1] if i > 0 else 174
    net_flow_b = round(beg * _org_pct[i] / 100, 1)
    # Capital return: dividends + buybacks off a growing FCF; dividend/share rising.
    fcf_b = round(total_rev_b * (_margin_pct[i] / 100) * 0.74, 2)   # ~ after-tax op income proxy
    cap_return_b = round(fcf_b * _payout_pct[i] / 100, 2)
    dividends_b = round(cap_return_b * 0.58, 2)
    buybacks_b = round(cap_return_b - dividends_b, 2)
    dps = round(3.10 * (1.09 ** i), 2)                   # dividend/share compounding ~9%/yr
    traj_rows.append([yr, aum_b, alts_b, liquid_b, private_b, round(_alts_share[i] * 100, 0),
                      mgmt_b, perf_b, netint_b, total_rev_b, net_flow_b, _org_pct[i],
                      _fee_bps[i], _margin_pct[i], dividends_b, buybacks_b, cap_return_b,
                      _payout_pct[i], dps])
investor_day_trajectory_df = pd.DataFrame(traj_rows, columns=[
    "fiscal_year", "aum_b", "alts_aum_b", "liquid_aum_b", "private_aum_b", "alts_share_pct",
    "mgmt_fee_b", "perf_fee_b", "net_interest_b", "total_revenue_b", "net_flow_b", "organic_growth_pct",
    "effective_fee_bps", "operating_margin_pct", "dividends_b", "buybacks_b", "capital_return_b",
    "payout_pct", "dividend_per_share"])

# ----------------------------------------------------------------------------------------
# fact_tech_initiative — the marquee "Technology Value Lens" dataset.
# Decomposes the Technology & Cloud + Research GL (per period) into named initiatives, each
# tagged Run/Grow/Transform, AI or not, revenue-generating or KTLO, capex/opex, with
# committed/forecast/potential-savings and (for grow/transform) revenue enabled.
# The sum of forecast_usd per period EXACTLY equals the Tech&Cloud + Research GL for that period.
# ----------------------------------------------------------------------------------------
# Initiative catalog: (name, capability, spend_class, ai_flag, revenue_generating, capex_opex,
#                      base_weight, vendor_name)  — weights are relative shares within the tech+research pool
INITIATIVES = [
    # RUN — keep-the-lights-on (majority, opex, not revenue-generating)
    ("Core trading & OMS platform",       "Trading",            "Run",       False, False, "Opex", 0.085, "AWS"),
    ("Market data feeds & terminals",     "Market Data",        "Run",       False, False, "Opex", 0.080, "Bloomberg Terminal"),
    ("Reference & pricing data",          "Market Data",        "Run",       False, False, "Opex", 0.030, "Refinitiv (LSEG)"),
    ("Fund accounting & admin systems",   "Fund Operations",    "Run",       False, False, "Opex", 0.065, "SS&C"),
    ("Transfer agency & investor svcs",   "Fund Operations",    "Run",       False, False, "Opex", 0.030, "Broadridge"),
    ("Cloud infra & storage (prod)",      "Platform",           "Run",       False, False, "Opex", 0.060, "AWS"),
    ("Network & connectivity",            "Platform",           "Run",       False, False, "Opex", 0.025, "Microsoft Azure"),
    ("Security, resilience & SOC",        "Risk & Compliance",  "Run",       False, False, "Opex", 0.050, "Microsoft Azure"),
    ("Regulatory & compliance tooling",   "Risk & Compliance",  "Run",       False, False, "Opex", 0.030, "S&P Global Market Intel"),
    ("Legacy on-prem data warehouse",     "Platform",           "Run",       False, False, "Opex", 0.045, "Legacy data warehouse"),
    ("ERP, HRIS & financial close",       "Corporate",          "Run",       False, False, "Opex", 0.040, "Workday (ERP & HRIS)"),
    ("IT service management",             "Enterprise",         "Run",       False, False, "Opex", 0.020, "ServiceNow (ITSM)"),
    ("Collaboration & dev tooling",       "Enterprise",         "Run",       False, False, "Opex", 0.030, "Atlassian"),
    ("Source control & CI/CD",            "Enterprise",         "Run",       False, False, "Opex", 0.020, "GitHub Enterprise"),
    ("End-user computing & helpdesk",     "Enterprise",         "Run",       False, False, "Opex", 0.020, "Microsoft Azure"),
    # GROW — improve the business (efficiency + incremental capability)
    ("Lakehouse migration & governance",  "Platform",           "Grow",      False, False, "Capex", 0.055, "Databricks"),
    ("Distribution CRM & analytics",      "Distribution",       "Grow",      False, True,  "Opex", 0.035, "Salesforce"),
    ("Client portal & reporting",         "Client Experience",  "Grow",      False, True,  "Capex", 0.030, "Microsoft Azure"),
    ("Data quality & MDM",                "Platform",           "Grow",      False, False, "Capex", 0.025, "Databricks"),
    ("Portfolio analytics modernization", "Investment Research","Grow",      False, True,  "Capex", 0.030, "FactSet"),
    ("ESG & risk analytics",              "Risk & Compliance",  "Grow",      False, True,  "Opex", 0.020, "MSCI"),
    # TRANSFORM — new business models / AI (the differentiator; revenue-generating)
    ("AI alpha-signal research platform", "Investment Research","Transform", True,  True,  "Capex", 0.060, "Databricks"),
    ("ML model training & backtesting",   "Investment Research","Transform", True,  False, "Opex", 0.045, "AWS"),
    ("GenAI client-insights & advisory",  "Client Experience",  "Transform", True,  True,  "Capex", 0.025, "Databricks"),
    ("Agentic FP&A & finance automation", "Corporate",          "Transform", True,  True,  "Opex", 0.020, "Databricks"),
    ("Real-time risk & scenario engine",  "Risk & Compliance",  "Transform", True,  True,  "Capex", 0.020, "Databricks"),
    ("Vector search & research copilot",  "Investment Research","Transform", True,  True,  "Opex", 0.015, "Databricks"),
]
_init_names = [i[0] for i in INITIATIVES]
_init_w = np.array([i[6] for i in INITIATIVES], dtype=float)

vendor_by_name = vendor_df.set_index("vendor_name")["vendor_id"].to_dict()

tech_rows = []
for p in PERIOD_STRS:
    # tech+research pool for the period = GL for those two categories (already includes Q2 ramp)
    pool = gl_df[(gl_df.period == p) &
                 (gl_df.cost_category.isin(["Technology & Cloud", "Research"]))]["amount_usd"].sum()
    # Weights shift over time: Transform grows from ~40% of its end-weight at the start of the
    # window to full weight by 2026 (a multi-year reinvestment story), Run correspondingly eases.
    # This makes the Run/Grow/Transform stacked-area a real trend, not flat bands.
    frac = pi / max(1, len(PERIOD_STRS) - 1)          # 0 at start → 1 at end
    w = _init_w.copy()
    for idx, it in enumerate(INITIATIVES):
        sclass = it[2]
        if sclass == "Transform":
            w[idx] *= (0.35 + 0.65 * frac)             # ramps up over the window
        elif sclass == "Grow":
            w[idx] *= (0.70 + 0.30 * frac)
        else:  # Run eases slightly as a share
            w[idx] *= (1.15 - 0.15 * frac)
    ramp = research_ramp_factor(p)
    if ramp > 0:
        for idx, it in enumerate(INITIATIVES):
            if it[3]:  # ai_flag -> boost AI/Transform initiatives in Q2 (research ramp)
                w[idx] *= (1 + 0.9 * ramp)
    forecast_vals = allocate_exact(float(pool), w)
    for idx, it in enumerate(INITIATIVES):
        name, cap, sclass, ai, rev, cxox, _, vname = it
        fc = round(float(forecast_vals[idx]), 2)
        # committed = ~85-95% of forecast (contracted); potential savings for Run/legacy items
        committed = round(fc * (0.90 if sclass == "Run" else 0.80), 2)
        pot = round(fc * (0.14 if ("legacy" in name.lower() or sclass == "Run") else 0.03), 2)
        # revenue enabled: only for revenue_generating grow/transform, ~ multiple of spend
        rev_en = round(fc * (6.0 if sclass == "Transform" else 3.0), 2) if rev else 0.0
        tech_rows.append([p, period_first_day(p).isoformat(), name, cap, sclass, ai, rev, cxox,
                          vname, vendor_by_name.get(vname, None),
                          committed, fc, pot, rev_en])

tech_df = pd.DataFrame(tech_rows, columns=[
    "period", "period_date", "initiative", "business_capability", "spend_class",
    "ai_flag", "revenue_generating", "capex_opex", "vendor_name", "vendor_id",
    "committed_usd", "forecast_usd", "potential_savings_usd", "revenue_enabled_usd"])

# ----------------------------------------------------------------------------------------
# dim_benchmark — peer/industry benchmark constants for context bands (research-sourced).
# ----------------------------------------------------------------------------------------
benchmark_df = pd.DataFrame([
    ("expense_ratio_bps",        30.0,  "Industry avg OpEx/AUM (Strategy&/PwC 2024)"),
    ("cost_income_ratio_pct",    66.0,  "Industry avg cost-to-income (Strategy&/PwC 2024)"),
    ("operating_margin_pct",     31.0,  "Median listed manager operating margin"),
    ("comp_pct_revenue",         50.0,  "Comp as % of revenue (45-55% band midpoint)"),
    ("tech_pct_revenue",         5.0,   "Tech as % of revenue (4-6% band midpoint)"),
    ("run_pct_target",           70.0,  "Run share target (Gartner 70/20/10)"),
    ("grow_pct_target",          20.0,  "Grow share target (Gartner 70/20/10)"),
    ("transform_pct_target",     10.0,  "Transform share target (Gartner 70/20/10)"),
    ("innovation_pct_revenue",   5.0,   "Innovation spend % of revenue (traditional 3-7%)"),
    ("forecast_mape_pct",        5.0,   "World-class monthly forecast MAPE target"),
], columns=["metric", "benchmark_value", "source"])

# ----------------------------------------------------------------------------------------
# fact_agent_action — agent proposals + human write-back (seeded 'proposed'; app updates status).
# Impacts are computed from the data so they're true; bps impact relative to Q2 expense ratio.
# ----------------------------------------------------------------------------------------
_q2 = ["2026-04", "2026-05", "2026-06"]
_q2_aum = np.mean([aum_df.loc[aum_df.period == p, "aum_usd"].sum() for p in _q2])
def _bps_from_annual_savings(annual_savings):
    # bps of expense ratio = annual_savings / AUM * 10000
    return round(annual_savings / _q2_aum * 10000, 2)

# Ground the flagship actions in real figures. Every proposal is a lever the CFO actually
# owns — compensation-ratio discipline, hiring pace, third-party contract spend, capital
# reallocation — NOT infrastructure decisions (reserved instances, autoscaling, warehouse
# migrations) that belong to the CIO and mean nothing to a CFO.
agent_actions = [
    ("ACT01", "Phase the final research-hiring cohort to H2 milestones",
     "Compensation is the firm's largest line and is running above plan on the Q2 quant-research ramp. "
     "Gating the last ~12 hires to platform milestones slows the comp run-rate without cutting the strategy.",
     3_900_000.0, "Compensation", "Investment Research",
     "SELECT period, SUM(amount_usd) FROM fact_gl WHERE cost_category='Compensation' GROUP BY 1"),
    ("ACT02", "Hold the comp ratio at ~34% via variable-pool discipline",
     "Variable comp should flex down as performance fees normalize off a strong Q2. Enforcing the target "
     "comp ratio keeps the largest expense self-correcting and protects operating margin.",
     5_400_000.0, "Compensation", "Firm-wide",
     "SELECT period, SUM(amount_usd) FROM fact_gl WHERE cost_category='Compensation' GROUP BY 1"),
    ("ACT03", "Consolidate overlapping market-data contracts at renewal",
     "Two market-data vendors (Refinitiv, S&P) duplicate coverage and hit a renewal cliff in the next 12 months; "
     "consolidating at renewal trims third-party spend with no loss of a feed the desks rely on.",
     2_400_000.0, "Vendor contracts", "Market Data",
     "SELECT vendor_name, SUM(amount_usd) FROM fact_gl JOIN dim_vendor USING(vendor_id) WHERE cost_category='Market Data' GROUP BY 1"),
    ("ACT04", "Reinvest normalized savings into the distribution build-out",
     "Rather than bank the savings, redirect them into the client/distribution team funding organic net-flow "
     "growth. A budget-neutral, revenue-generating reallocation — capital allocation the CFO owns.",
     0.0, "Capital allocation", "Distribution",
     "SELECT period, SUM(net_flow_usd) FROM fact_flows GROUP BY 1"),
]
agent_rows = []
for aid, title, rationale_proposed, annual_savings, sclass, cap, sql in agent_actions:
    agent_rows.append([
        aid, title, rationale_proposed, sclass, cap,
        round(annual_savings, 2), _bps_from_annual_savings(annual_savings) if annual_savings else 0.0,
        "proposed", None, None, None, sql, "2026-06-28"
    ])
agent_df = pd.DataFrame(agent_rows, columns=[
    "action_id", "title", "description", "spend_class", "business_capability",
    "annual_savings_usd", "bps_impact", "status", "reviewer", "rationale", "decided_at",
    "evidence_sql", "proposed_at"])

# fact_agent_action_detail — the line-item COMPOSITION of each agent proposal, so the CFO
# sees exactly what she's approving (which vendor, what one-time cost, what recurring saving).
AGENT_DETAIL = [
    # action_id, item, kind ('saving'/'one_time_cost'/'assumption'), amount_usd, note
    ("ACT01", "Defer ~12 research hires to H2 milestones", "saving", 4_800_000, "Annualized comp on the final cohort gated to platform milestones"),
    ("ACT01", "Retain signed offers already extended", "one_time_cost", -900_000, "Honor accepted offers; only the unfilled seats are gated"),
    ("ACT01", "Net annualized comp deferral", "assumption", 3_900_000, "Slows the comp run-rate without cutting the strategy"),
    ("ACT02", "Flex the variable-comp pool with performance fees", "saving", 5_400_000, "Bonus accrual scales down as perf fees normalize off a strong Q2"),
    ("ACT02", "Protect base comp & benefits", "assumption", 0, "No change to fixed pay — discipline is on the variable pool only"),
    ("ACT02", "Comp ratio held at ~34%", "assumption", 5_400_000, "Keeps the largest expense self-correcting; ≈1.5 bps of margin"),
    ("ACT03", "Eliminate Refinitiv / S&P coverage overlap", "saving", 2_400_000, "Two feeds duplicate coverage the desks don't both use"),
    ("ACT03", "Bloomberg core terminal retained", "assumption", 0, "Primary market-data contract unchanged"),
    ("ACT03", "Net annualized contract saving", "assumption", 2_400_000, "At the next renewal cliff (~9 months out)"),
    ("ACT04", "Redirect normalized savings to distribution", "assumption", 0, "Budget-neutral reallocation, not incremental spend"),
    ("ACT04", "Fund 3 senior client-coverage hires", "one_time_cost", -2_100_000, "Institutional & wealth channel build-out"),
    ("ACT04", "Targeted organic net-flow uplift (Y2)", "saving", 900_000_000, "Incremental net flows → recurring management fees (est.)"),
]
agent_detail_df = pd.DataFrame(AGENT_DETAIL, columns=[
    "action_id", "item", "kind", "amount_usd", "note"])

# ----------------------------------------------------------------------------------------
# fact_balance_sheet — the firm's OWN (capital-light) balance sheet, monthly, H1 2026.
# The $190B AUM is the clients' money and sits OFF the firm's balance sheet — the firm's own
# B/S is small: cash, fees receivable, seed/co-investments in its own funds, a little goodwill
# & fixed assets, modest revolver debt, and equity. line_order preserves statement ordering.
# ----------------------------------------------------------------------------------------
# Monthly operating income ($M) from the P&L, to accrete equity/cash over H1.
_pnl_m = pnl_df[pnl_df.period.between("2026-01", "2026-06")]
_op_inc_m = {p: (_pnl_m[(_pnl_m.period == p) & (_pnl_m.line_type == "Revenue")]["actual_usd"].sum()
                 - _pnl_m[(_pnl_m.period == p) & (_pnl_m.line_type == "Expense")]["actual_usd"].sum())
             for p in PERIOD_STRS if "2026-0" in p and p <= "2026-06"}

# Opening (Dec-2025) balance sheet in $M — anchored to a ~$190B AUM manager's real proportions.
BS_LINES = [
    # (line_item, section, subsection, opening_$M, monthly_drift_$M)  drift = deterministic small move
    ("Cash & cash equivalents",        "Assets", "Current",     620.0,  None),   # plugged from cash flow
    ("Management & performance fees receivable", "Assets", "Current", 348.0, 4.0),
    ("Investments — seed & co-investment (own funds)", "Assets", "Non-current", 1_240.0, 9.0),
    ("Deferred tax & other assets",    "Assets", "Non-current", 210.0,  1.0),
    ("Goodwill & intangibles",         "Assets", "Non-current", 1_080.0, 0.0),
    ("Property, equipment & software", "Assets", "Non-current", 165.0, -1.5),
    ("Accrued compensation payable",   "Liabilities", "Current",  520.0, 6.0),
    ("Accounts payable & accrued expense", "Liabilities", "Current", 190.0, 1.0),
    ("Deferred revenue",               "Liabilities", "Current",  86.0,  0.5),
    ("Long-term debt (revolver drawn)","Liabilities", "Non-current", 600.0, -8.0),  # paying down
    ("Deferred tax & other liabilities","Liabilities","Non-current", 240.0, 0.5),
]
_H1 = ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]
bs_rows = []
# Track cash separately: cash accretes with retained operating income net of capital return.
# Capital return (dividends + buyback) ~70% of operating income; the rest builds cash/equity.
cash = 620.0
for pi, p in enumerate(_H1):
    oi = _op_inc_m.get(p, 0.0) / 1e6
    cap_return = oi * 0.70
    cash = round(cash + (oi - cap_return) - 8.0 + np.random.default_rng(stable_seed(p, "cash")).normal(0, 6), 2)
    total_assets = 0.0
    total_liab = 0.0
    period_date = period_first_day(p).isoformat()
    for order, (item, section, subsec, opening, drift) in enumerate(BS_LINES):
        if item.startswith("Cash"):
            val = cash
        else:
            noise = np.random.default_rng(stable_seed(p, item)).normal(0, abs(opening) * 0.004)
            val = round(opening + (drift or 0) * (pi + 1) + noise, 2)
        if section == "Assets":
            total_assets += val
        else:
            total_liab += val
        bs_rows.append([p, period_date, item, section, subsec, order, round(val, 2)])
    # Equity = assets − liabilities (balances exactly); split into contributed + retained.
    equity = round(total_assets - total_liab, 2)
    bs_rows.append([p, period_date, "Total shareholders' equity", "Equity", "Equity", 90, equity])
balance_sheet_df = pd.DataFrame(bs_rows, columns=[
    "period", "period_date", "line_item", "section", "subsection", "line_order", "amount_musd"])

# ----------------------------------------------------------------------------------------
# fact_cash_flow — monthly cash flow statement, H1 2026. Operating CF (net income + non-cash
# + working capital) → less capex → FREE CASH FLOW → financing (dividends, buybacks, debt).
# Ties the capital-return story (Investor Day 70-75% payout) to real cash.
# ----------------------------------------------------------------------------------------
cf_rows = []
for pi, p in enumerate(_H1):
    oi = _op_inc_m.get(p, 0.0) / 1e6
    r = np.random.default_rng(stable_seed(p, "cf"))
    net_income   = round(oi * 0.74, 2)                         # after ~26% tax
    dep_amort    = round(9.0 + r.normal(0, 0.5), 2)            # non-cash add-back
    sbc          = round(6.5 + r.normal(0, 0.4), 2)            # stock-based comp add-back
    wc_change    = round(r.normal(-2, 5), 2)                    # working-capital swing (receivables/payables)
    op_cf        = round(net_income + dep_amort + sbc + wc_change, 2)
    capex        = round(-(7.0 + abs(r.normal(0, 1.0))), 2)     # tech/software capex
    fcf          = round(op_cf + capex, 2)
    dividends    = round(-fcf * 0.45, 2)                        # ~45% of FCF to dividends
    buybacks     = round(-fcf * 0.28, 2)                        # ~28% to buybacks
    debt_repay   = -8.0                                         # revolver paydown
    fin_cf       = round(dividends + buybacks + debt_repay, 2)
    net_change   = round(op_cf + capex + fin_cf, 2)
    for order, (item, section, val) in enumerate([
        ("Net income", "Operating", net_income),
        ("Depreciation & amortization", "Operating", dep_amort),
        ("Stock-based compensation", "Operating", sbc),
        ("Change in working capital", "Operating", wc_change),
        ("Cash from operations", "Subtotal", op_cf),
        ("Capital expenditure", "Investing", capex),
        ("Free cash flow", "Subtotal", fcf),
        ("Dividends paid", "Financing", dividends),
        ("Share buybacks", "Financing", buybacks),
        ("Debt repayment", "Financing", debt_repay),
        ("Net change in cash", "Subtotal", net_change),
    ]):
        cf_rows.append([p, period_first_day(p).isoformat(), item, section, order, val])
cash_flow_df = pd.DataFrame(cf_rows, columns=[
    "period", "period_date", "line_item", "section", "line_order", "amount_musd"])

# ----------------------------------------------------------------------------------------
# Write parquet
# ----------------------------------------------------------------------------------------
TABLES = {
    "dim_strategy": strat_df,
    "dim_fund": fund_df.drop(columns=["base_aum_b"]),
    "dim_cost_center": cc_df,
    "dim_vendor": vendor_df,
    "dim_employee": emp_df,
    "dim_benchmark": benchmark_df,
    "fact_aum": aum_df,
    "fact_flows": flows_df,
    "fact_gl": gl_df,
    "fact_headcount": headcount_df,
    "fact_cloud_billing": cloud_df,
    "fact_allocation": alloc_df,
    "fact_plan_budget": plan_df,
    "fact_plan_aum": plan_aum_df,
    "fact_revenue": rev_df,
    "fact_pnl": pnl_df,
    "fact_assumption": assumption_df,
    "fact_assumption_detail": assumption_detail_df,
    "fact_scenario": scenario_df,
    "fact_investor_day_target": investor_day_df,
    "fact_investor_day_signoff": investor_day_signoff_df,
    "fact_tech_initiative": tech_df,
    "fact_agent_action": agent_df,
    "fact_agent_action_detail": agent_detail_df,
    "fact_balance_sheet": balance_sheet_df,
    "fact_cash_flow": cash_flow_df,
    "fact_investor_day_trajectory": investor_day_trajectory_df,
}
for name, df in TABLES.items():
    df.to_parquet(os.path.join(OUT, f"{name}.parquet"), index=False)

# ----------------------------------------------------------------------------------------
# Reconciliation + KPI report (the tie-out proof)
# ----------------------------------------------------------------------------------------
def opex(period: str) -> float:
    return gl_df.loc[gl_df.period == period, "amount_usd"].sum()

def opex_quarter(periods): return sum(opex(p) for p in periods)

def ratio_bps(periods):
    return opex_quarter(periods) * 4 / avg_aum(periods) * 10_000

report = {"reconciliation": {}, "kpis": {}, "waterfall": {}}

# 1) allocations reconcile to GL per period+category
alloc_by = alloc_df.groupby(["period", "cost_category"])["allocated_amount_usd"].sum()
gl_by = gl_df.groupby(["period", "cost_category"])["amount_usd"].sum()
diff = (alloc_by - gl_by).abs()
report["reconciliation"]["alloc_vs_gl_max_abs_diff_usd"] = round(float(diff.max()), 4)
report["reconciliation"]["alloc_vs_gl_ties_out"] = bool(diff.max() < 0.005)

# 2) compensation GL == headcount comp per period
comp_gl = gl_df[gl_df.cost_category == "Compensation"].groupby("period")["amount_usd"].sum()
comp_hc = headcount_df.groupby("period")["comp_usd"].sum()
cdiff = (comp_gl - comp_hc).abs()
report["reconciliation"]["comp_gl_vs_headcount_max_abs_diff_usd"] = round(float(cdiff.max()), 4)
report["reconciliation"]["comp_ties_out"] = bool(cdiff.max() < 0.01)

# 3) cloud billing == cloud portion of Technology & Cloud GL
cloud_bill = cloud_df.groupby("period")["amount_usd"].sum()
cloud_gl = gl_df[(gl_df.cost_category == "Technology & Cloud")].merge(
    vendor_df[vendor_df.vendor_category == "Cloud"][["vendor_id"]], on="vendor_id"
).groupby("period")["amount_usd"].sum()
bdiff = (cloud_bill - cloud_gl).abs()
report["reconciliation"]["cloud_billing_vs_gl_max_abs_diff_usd"] = round(float(bdiff.max()), 4)
report["reconciliation"]["cloud_ties_out"] = bool(bdiff.max() < 0.01)

# 4) tech initiatives forecast == Technology & Cloud + Research GL per period
tech_by = tech_df.groupby("period")["forecast_usd"].sum()
techgl_by = gl_df[gl_df.cost_category.isin(["Technology & Cloud", "Research"])].groupby("period")["amount_usd"].sum()
tdiff = (tech_by - techgl_by).abs()
report["reconciliation"]["tech_initiative_vs_gl_max_abs_diff_usd"] = round(float(tdiff.max()), 4)
report["reconciliation"]["tech_initiative_ties_out"] = bool(tdiff.max() < 0.01)

# KPIs
r_q1, r_q2 = ratio_bps(Q1_2026), ratio_bps(Q2_2026)
report["kpis"]["aum_q1_2026_avg_usd"] = round(avg_aum(Q1_2026), 2)
report["kpis"]["aum_q2_2026_avg_usd"] = round(avg_aum(Q2_2026), 2)
report["kpis"]["opex_q1_2026_usd"] = round(opex_quarter(Q1_2026), 2)
report["kpis"]["opex_q2_2026_usd"] = round(opex_quarter(Q2_2026), 2)
report["kpis"]["expense_ratio_q1_2026_bps"] = round(r_q1, 2)
report["kpis"]["expense_ratio_q2_2026_bps"] = round(r_q2, 2)
report["kpis"]["expense_ratio_move_bps"] = round(r_q2 - r_q1, 2)

# Waterfall decomposition (exact, additive):
# ΔR = AUM effect + Σ category cost effects
opex1, opex2 = opex_quarter(Q1_2026), opex_quarter(Q2_2026)
aum1, aum2 = avg_aum(Q1_2026), avg_aum(Q2_2026)
aum_effect = opex1 * 4 * (1 / aum2 - 1 / aum1) * 10_000
report["waterfall"]["start_q1_bps"] = round(r_q1, 2)
report["waterfall"]["aum_denominator_effect_bps"] = round(aum_effect, 2)
cat_effects = {}
cat_effects_exact = 0.0
for c in COST_CATEGORIES:
    c1 = gl_df[(gl_df.period.isin(Q1_2026)) & (gl_df.cost_category == c)]["amount_usd"].sum()
    c2 = gl_df[(gl_df.period.isin(Q2_2026)) & (gl_df.cost_category == c)]["amount_usd"].sum()
    eff = (c2 - c1) * 4 / aum2 * 10_000
    cat_effects[c] = round(eff, 2)
    cat_effects_exact += eff          # sum the UNROUNDED effects for the tie-out check
report["waterfall"]["cost_effects_bps"] = cat_effects
report["waterfall"]["end_q2_bps"] = round(r_q2, 2)
# Recompose from unrounded pieces so the check isn't defeated by per-category rounding.
recomposed = r_q1 + aum_effect + cat_effects_exact
report["waterfall"]["recomposed_end_bps"] = round(recomposed, 2)
report["waterfall"]["waterfall_ties_out"] = bool(abs(recomposed - r_q2) < 0.01)

# research-driver traceability
res_hires = emp_df[emp_df.cohort == "research expansion 2026"]
report["kpis"]["research_hires_2026"] = int(len(res_hires))
report["kpis"]["research_cc_cloud_q1_usd"] = round(float(
    cloud_df[(cloud_df.period.isin(Q1_2026)) & (cloud_df.cost_center_id == "CC11")]["amount_usd"].sum()), 2)
report["kpis"]["research_cc_cloud_q2_usd"] = round(float(
    cloud_df[(cloud_df.period.isin(Q2_2026)) & (cloud_df.cost_center_id == "CC11")]["amount_usd"].sum()), 2)

with open(os.path.join(OUT, "reconciliation_report.json"), "w") as f:
    json.dump(report, f, indent=2)

print(json.dumps(report, indent=2))
print("\nRow counts:")
for name, df in TABLES.items():
    print(f"  {name:24s} {len(df):>8,} rows")
print(f"\nWrote {len(TABLES)} tables to {os.path.abspath(OUT)}")
