"""
Managed Services Intelligence — Service Delivery demo data (v3).

An MSP runs IT & service operations for 31 clients across 4 practices.
The generator SHAPES behaviour (probabilities, rates, contract terms) so the
story emerges; it never writes a story metric. Every number the app shows is
computed downstream by the SDP pipeline from these raw facts.

Story levers (behaviour, not results):
  - Financial Services: an ISO 20022 migration ~6 weeks ago. Three clients with a
    single-stage intake (Meridian, Halstead, Northwind) start mis-triaging
    settlement-file / ISO 20022 incidents at tier-1. Mis-triage keeps creeping up
    as more counterparties migrate, so handoffs stay high, MTTR + backlog grow and
    P2 SLA attainment trends toward the MSA critical-failure floor.
    Volume stays flat. Sterling Mutual runs a two-stage intake (benchmark).
  - First-contact resolution is a customer-facing outcome, nudged down by
    mis-triage and extra handoffs (not defined by handoffs).
  - Ridgeway Health: two senior analysts ramping past 94% utilization; CSAT
    drifting on the account in the last 3 weeks.
  - VP grain: fixed-fee scope creep (effort growth) on a few HLS/FS accounts
    erodes practice margin over FY26 Q1→Q3; a portfolio architect pool is
    concentrated on three accounts; ARR expansion slows.

Usage:
  python generate_data.py           # generate + print a local sanity summary
  python generate_data.py --write   # also write parquet to the UC volume
  (DAB job: --write --catalog=<c> --schema=<s>; runs on the job's Spark session)
"""
import sys
from datetime import datetime, timedelta

import numpy as np
import pandas as pd
from faker import Faker

def _arg(name, default):
    """--name=value CLI override (used by the DAB setup job); defaults = this demo."""
    for a in sys.argv:
        if a.startswith(f"--{name}="):
            return a.split("=", 1)[1]
    return default


CATALOG = _arg("catalog", "solution_builder")
SCHEMA = _arg("schema", "demo_managed_services_incident_cockpit_d849bb")
VOL = f"/Volumes/{CATALOG}/{SCHEMA}/raw_data"
WRITE = "--write" in sys.argv

import os
NOW = datetime.now().replace(hour=6, minute=0, second=0, microsecond=0)  # daily scan time → deterministic per day
MER_I = float(os.environ.get("MER_I", "1.0"))
WEEKS = 26
STORY_START = NOW - timedelta(weeks=WEEKS)
WAVE_START = NOW - timedelta(weeks=6)

rng = np.random.default_rng(42)
fake = Faker(); Faker.seed(7)
OUT: dict[str, pd.DataFrame] = {}


def out(name, df):
    OUT[name] = df


# ============================================================ clients
# id, name, practice, tier, region, story_role, intake_design, itsm_tool,
# kb_maturity (P(kb article used)), automation (P(auto-resolve) on P3/P4),
# wave_intensity (affected only), base_fcr, handoff_lambda
clients = [
    # --- Financial Services (7) ---
    ("CLT-01", "Meridian Trust",        "Financial Services", 1, "EU", "affected",  "single-stage", "ServiceNow", 0.18, 0.22, MER_I, 0.73, 0.55),
    ("CLT-02", "Halstead Capital",      "Financial Services", 1, "EU", "affected",  "single-stage", "ServiceNow", 0.20, 0.24, 0.62, 0.73, 0.55),
    ("CLT-03", "Northwind Federal CU",  "Financial Services", 2, "US", "affected",  "single-stage", "ServiceNow", 0.19, 0.20, float(os.environ.get("NW_I","0.8")), 0.72, 0.55),
    ("CLT-04", "Sterling Mutual",       "Financial Services", 1, "EU", "benchmark", "two-stage",    "ServiceNow", 0.44, 0.44, 0.00, 0.80, 0.20),
    ("CLT-05", "Blue Harbor Bank",      "Financial Services", 2, "US", "healthy",   "single-stage", "ServiceNow", 0.31, 0.30, 0.00, 0.74, 0.45),
    ("CLT-06", "Cavendish Wealth",      "Financial Services", 2, "EU", "watch",     "single-stage", "ServiceNow", 0.27, 0.26, 0.00, 0.69, 0.55),
    ("CLT-07", "Ardent Payments",       "Financial Services", 1, "US", "healthy",   "single-stage", "ServiceNow", 0.33, 0.31, 0.00, 0.74, 0.45),
    # --- Healthcare & Life Sciences (10) ---
    ("CLT-08", "Ridgeway Health",       "Healthcare & Life Sciences", 1, "US", "watch",   "single-stage", "ServiceNow", 0.24, 0.25, 0.0, 0.68, 0.75),
    ("CLT-09", "Calder Diagnostics",    "Healthcare & Life Sciences", 2, "US", "healthy", "single-stage", "ServiceNow", 0.30, 0.30, 0.0, 0.73, 0.50),
    ("CLT-10", "Benthic BioLabs",       "Healthcare & Life Sciences", 2, "EU", "healthy", "single-stage", "Jira SM",    0.30, 0.28, 0.0, 0.73, 0.50),
    ("CLT-11", "Northstar Medical",     "Healthcare & Life Sciences", 1, "US", "watch",   "single-stage", "ServiceNow", 0.24, 0.24, 0.0, 0.67, 0.70),
    ("CLT-12", "Alpine Care Systems",   "Healthcare & Life Sciences", 2, "EU", "healthy", "two-stage",    "ServiceNow", 0.38, 0.34, 0.0, 0.76, 0.35),
    ("CLT-13", "Vireo Pharma",          "Healthcare & Life Sciences", 1, "US", "watch",   "single-stage", "ServiceNow", 0.25, 0.25, 0.0, 0.67, 0.65),
    ("CLT-14", "Hollis Scientific",     "Healthcare & Life Sciences", 3, "US", "healthy", "single-stage", "Jira SM",    0.29, 0.28, 0.0, 0.71, 0.55),
    ("CLT-15", "Marrow & Finch Health", "Healthcare & Life Sciences", 2, "EU", "healthy", "single-stage", "ServiceNow", 0.31, 0.29, 0.0, 0.74, 0.45),
    ("CLT-16", "Cedarbrook Clinics",    "Healthcare & Life Sciences", 3, "US", "healthy", "single-stage", "Jira SM",    0.29, 0.27, 0.0, 0.72, 0.55),
    ("CLT-17", "Quorum Genomics",       "Healthcare & Life Sciences", 2, "EU", "watch",   "single-stage", "ServiceNow", 0.25, 0.25, 0.0, 0.71, 0.65),
    # --- Retail & Consumer (6) ---
    ("CLT-18", "Harborline Retail",     "Retail & Consumer", 2, "US", "healthy", "single-stage", "Zendesk",    0.32, 0.36, 0.0, 0.73, 0.48),
    ("CLT-19", "Pennywhistle Co",       "Retail & Consumer", 2, "EU", "healthy", "single-stage", "Zendesk",    0.32, 0.35, 0.0, 0.73, 0.48),
    ("CLT-20", "Verge Apparel",         "Retail & Consumer", 3, "US", "healthy", "two-stage",    "Zendesk",    0.36, 0.38, 0.0, 0.75, 0.38),
    ("CLT-21", "Tidewater Grocers",     "Retail & Consumer", 2, "US", "healthy", "single-stage", "Zendesk",    0.32, 0.35, 0.0, 0.73, 0.48),
    ("CLT-22", "Lumen & Co",            "Retail & Consumer", 3, "EU", "healthy", "single-stage", "Zendesk",    0.33, 0.36, 0.0, 0.74, 0.42),
    ("CLT-23", "Maple Row Brands",      "Retail & Consumer", 3, "US", "healthy", "single-stage", "Zendesk",    0.32, 0.35, 0.0, 0.73, 0.48),
    # --- Manufacturing (8) ---
    ("CLT-24", "Ashfield Industrial",   "Manufacturing", 2, "US", "benchmark", "two-stage",    "ServiceNow", 0.42, 0.40, 0.0, 0.79, 0.22),
    ("CLT-25", "Girder & Vale",         "Manufacturing", 2, "EU", "healthy",   "two-stage",    "ServiceNow", 0.36, 0.34, 0.0, 0.75, 0.36),
    ("CLT-26", "Carrick Motors",        "Manufacturing", 1, "US", "healthy",   "two-stage",    "ServiceNow", 0.36, 0.34, 0.0, 0.75, 0.34),
    ("CLT-27", "Pindar Robotics",       "Manufacturing", 2, "EU", "healthy",   "two-stage",    "ServiceNow", 0.38, 0.36, 0.0, 0.77, 0.26),
    ("CLT-28", "Oakhead Steel",         "Manufacturing", 3, "US", "healthy",   "single-stage", "ServiceNow", 0.33, 0.31, 0.0, 0.73, 0.45),
    ("CLT-29", "Delphi Components",     "Manufacturing", 2, "EU", "healthy",   "two-stage",    "ServiceNow", 0.37, 0.35, 0.0, 0.76, 0.32),
    ("CLT-30", "Wrenfield Mfg",         "Manufacturing", 3, "US", "healthy",   "single-stage", "ServiceNow", 0.33, 0.31, 0.0, 0.73, 0.42),
    ("CLT-31", "Castle & Bryce",        "Manufacturing", 2, "EU", "healthy",   "two-stage",    "ServiceNow", 0.37, 0.35, 0.0, 0.76, 0.32),
]
CCOLS = ["client_id", "client_name", "practice", "tier", "region", "role", "intake_design",
         "itsm_tool", "kb_maturity", "automation_level", "wave_intensity", "base_fcr", "handoff_lambda"]
cl = pd.DataFrame(clients, columns=CCOLS)
# Raw client master as a CRM would hold it. `role` / `is_affected` are the
# generator's story intent, kept for back-compat; the pipeline does NOT read them
# (health + affected flags are computed from incidents in silver/gold).
cl["is_affected"] = cl["role"] == "affected"
out("clients", cl[["client_id", "client_name", "practice", "tier", "region", "role",
                   "is_affected", "intake_design", "itsm_tool"]])
by_id = {r.client_id: r for r in cl.itertuples()}

# ============================================================ client managers
CM_POOL = [
    ("CM-01", "Ian Murphy",       "ian.murphy@vantage.example",       "Financial Services"),
    ("CM-02", "Priya Shah",       "priya.shah@vantage.example",       "Healthcare & Life Sciences"),
    ("CM-03", "Daniel Okafor",    "daniel.okafor@vantage.example",    "Retail & Consumer"),
    ("CM-04", "Lena Vossberg",    "lena.vossberg@vantage.example",    "Manufacturing"),
    ("CM-05", "Marcus Reed",      "marcus.reed@vantage.example",      "Healthcare & Life Sciences"),
    ("CM-06", "Sofia Castellano", "sofia.castellano@vantage.example", "Financial Services"),
]
out("client_managers", pd.DataFrame(CM_POOL, columns=["manager_id", "manager_name", "manager_email", "practice"]))
cm_by_practice = {}
for mid, _, _, prac in CM_POOL:
    cm_by_practice.setdefault(prac, []).append(mid)
cma = []
for i, r in enumerate(cl.itertuples()):
    pool = cm_by_practice[r.practice]
    cma.append((r.client_id, r.client_name, pool[i % len(pool)]))
out("client_manager_assignments", pd.DataFrame(cma, columns=["client_id", "client_name", "manager_id"]))

# ============================================================ contracts
PRIORITIES = ["P1", "P2", "P3", "P4"]
SLA_HOURS = {"P1": 4.0, "P2": 12.0, "P3": 36.0, "P4": 72.0}
CREDIT = {"P1": 12500, "P2": 4500, "P3": 1250, "P4": 250}
MARGIN_TARGET = {"Financial Services": 28.0, "Healthcare & Life Sciences": 29.0,
                 "Retail & Consumer": 30.0, "Manufacturing": 33.0}
# Commercial terms for named accounts (the accounts the VP story is about).
ARR_FIXED = {"CLT-08": 4.1e6, "CLT-13": 2.9e6, "CLT-01": 2.4e6, "CLT-11": 2.2e6}
RENEWAL_FIXED = {"CLT-08": 110, "CLT-01": 165, "CLT-11": 140, "CLT-13": 150, "CLT-17": 120,
                 "CLT-06": 175, "CLT-02": 290, "CLT-03": 230}
NAMED_FIXED = {"CLT-08": True, "CLT-13": True, "CLT-01": False, "CLT-03": True}
contract_rows = []
for r in cl.itertuples():
    tier = r.tier
    if r.client_id == "CLT-01":
        change_window = "Standing change window — routing changes permitted without client approval"
    else:
        change_window = f"{int(rng.integers(3, 8))} business days' notice for routing changes"
    contract_rows.append(dict(
        client_id=r.client_id, client_name=r.client_name, practice=r.practice, tier=tier,
        msa_id=f"MSA-{r.client_id[-2:]}-FY26",
        sla_target_pct={1: 97.0, 2: 95.0, 3: 92.0}[tier],
        # MSA critical service-level failure floor on rolling-30-day P2 attainment.
        sla_critical_floor_pct={1: 80.0, 2: 78.0, 3: 75.0}[tier],
        fcr_target_pct={1: 75, 2: 70, 3: 65}[tier],
        dwell_target_hours={1: 8.0, 2: 12.0, 3: 18.0}[tier],
        credit_p1_usd=CREDIT["P1"], credit_p2_usd=CREDIT["P2"],
        credit_p3_usd=CREDIT["P3"], credit_p4_usd=CREDIT["P4"],
        margin_target_pct=MARGIN_TARGET[r.practice],
        change_window_rule=change_window,
        named_resource_clause=NAMED_FIXED.get(r.client_id, bool(rng.random() < 0.15)),
        arr_usd=ARR_FIXED.get(r.client_id, round(float(rng.uniform(1.2, 3.6)) * 1e6, -4)),
        renewal_in_days=RENEWAL_FIXED.get(r.client_id, int(rng.integers(200, 420))),
        effective_from=(NOW - timedelta(days=int(rng.integers(120, 600)))).date().isoformat(),
    ))
contracts = pd.DataFrame(contract_rows)
out("contracts", contracts)
contract_by_id = {r["client_id"]: r for r in contract_rows}

# ============================================================ ARR history (6 quarters)
QUARTERS = ["FY25 Q2", "FY25 Q3", "FY25 Q4", "FY26 Q1", "FY26 Q2", "FY26 Q3"]
# quarter-over-quarter ARR change per practice (expansion slowing, HLS most)
QOQ = {
    "Financial Services":          [0.028, 0.027, 0.024, 0.010, -0.020],
    "Healthcare & Life Sciences":  [0.031, 0.030, 0.026, 0.006, -0.036],
    "Retail & Consumer":           [0.022, 0.022, 0.020, 0.016, 0.004],
    "Manufacturing":               [0.026, 0.026, 0.026, 0.024, 0.018],
}
arr_rows = []
for r in cl.itertuples():
    cur = contract_by_id[r.client_id]["arr_usd"]
    vals = [cur]
    for g in reversed(QOQ[r.practice]):
        g_c = g + float(rng.normal(0, 0.006))
        vals.insert(0, vals[0] / (1 + g_c))
    for q, v in zip(QUARTERS, vals):
        arr_rows.append((r.client_id, r.client_name, r.practice, q, round(v, -3)))
out("arr_quarterly", pd.DataFrame(arr_rows, columns=["client_id", "client_name", "practice", "quarter", "arr_usd"]))

# ============================================================ engagements + quarterly P&L
# Q3 margin by practice is shaped by (a) a base margin and (b) fixed-fee effort
# growth on a few accounts. Margin decline is CAUSED by effort growth.
PRACTICE_REV_Q = {"Manufacturing": 7.1e6, "Retail & Consumer": 4.05e6,
                  "Financial Services": 6.0e6, "Healthcare & Life Sciences": 7.9e6}
BASE_MARGIN_Q1 = {"Manufacturing": 33.7, "Retail & Consumer": 29.8,
                  "Financial Services": 29.0, "Healthcare & Life Sciences": 28.9}
MARGIN_Q3 = {"Manufacturing": 34.1, "Retail & Consumer": 29.6,
             "Financial Services": 26.2, "Healthcare & Life Sciences": 24.8}
CREEP_ACCOUNTS = {"CLT-08", "CLT-11", "CLT-06", "CLT-01"}  # fixed-fee scope creep
eng = []
eid = 0
for r in cl.itertuples():
    n_eng = 2 if r.client_id in CREEP_ACCOUNTS else int(rng.integers(1, 3))
    for k in range(n_eng):
        eid += 1
        fixed = (r.client_id in CREEP_ACCOUNTS and k == 0) or bool(rng.random() < 0.3)
        eng.append(dict(engagement_id=f"ENG-{eid:04d}", client_id=r.client_id, client_name=r.client_name,
                        practice=r.practice, engagement_name=fake.catch_phrase()[:40], region=r.region,
                        is_fixed_fee=fixed, w=float(rng.uniform(0.6, 1.4)),
                        creep=(r.client_id in CREEP_ACCOUNTS and k == 0)))
eng = pd.DataFrame(eng)
q_rows = []
for prac, g in eng.groupby("practice"):
    rev_q1 = PRACTICE_REV_Q[prac] * g.w / g.w.sum()
    m1 = BASE_MARGIN_Q1[prac] + rng.normal(0, 1.5, len(g))
    cost_q1 = rev_q1 * (1 - m1 / 100)
    # Effort growth needed so Q3 practice margin lands on the shape above:
    #  - negative delta → effort growth on the creep engagements (fixed fee)
    #  - positive delta → productivity on T&M engagements
    delta_cost = (BASE_MARGIN_Q1[prac] - MARGIN_Q3[prac]) / 100 * rev_q1.sum()
    creep_mask = g.creep.values
    tm_mask = ~g.is_fixed_fee.values
    for qi, q in enumerate(["FY26 Q1", "FY26 Q2", "FY26 Q3"]):
        f = qi / 2.0
        cost = cost_q1.values.copy()
        if delta_cost > 0 and creep_mask.any():
            share = cost[creep_mask] / cost[creep_mask].sum()
            cost[creep_mask] += delta_cost * f * share
        elif delta_cost < 0 and tm_mask.any():
            share = cost[tm_mask] / cost[tm_mask].sum()
            cost[tm_mask] += delta_cost * f * share
        noise = rng.normal(1.0, 0.004, len(g))
        for (_, e), rv, c, nz in zip(g.iterrows(), rev_q1.values, cost, noise):
            effort_hours = c / 95.0  # blended delivery cost ~ $95/hr
            q_rows.append((e.engagement_id, e.client_id, e.client_name, prac, q,
                           round(rv, -2), round(c * nz, -2), round(effort_hours, 0), bool(e.is_fixed_fee)))
eq = pd.DataFrame(q_rows, columns=["engagement_id", "client_id", "client_name", "practice", "quarter",
                                   "revenue_usd", "delivered_cost_usd", "effort_hours", "is_fixed_fee"])
out("engagement_quarterly", eq)
# Engagement master = current quarter annualized (back-compat columns).
q1 = eq[eq.quarter == "FY26 Q1"].set_index("engagement_id")
q3 = eq[eq.quarter == "FY26 Q3"].set_index("engagement_id")
eng = eng.set_index("engagement_id")
eng["revenue_usd"] = q3.revenue_usd * 4
eng["delivered_cost_usd"] = q3.delivered_cost_usd * 4
eng["margin_pct"] = (100 * (1 - q3.delivered_cost_usd / q3.revenue_usd)).round(1)
eng["effort_growth_pct"] = (q3.effort_hours / q1.effort_hours - 1).round(3)
eng = eng.reset_index()
out("engagements", eng[["engagement_id", "client_id", "client_name", "practice", "engagement_name",
                        "revenue_usd", "delivered_cost_usd", "margin_pct", "is_fixed_fee",
                        "effort_growth_pct", "region"]])

# ============================================================ rate card
out("rate_card", pd.DataFrame([
    ("junior", 55.0), ("mid", 85.0), ("senior", 125.0), ("architect", 165.0)],
    columns=["seniority", "cost_per_hour_usd"]))

# ============================================================ delivery analysts (+ weekly utilization)
PYRAMID = {  # senior:mid:junior of a 14-person account team
    "Manufacturing": (1, 4, 9), "Retail & Consumer": (2, 5, 7),
    "Financial Services": (3, 5, 6), "Healthcare & Life Sciences": (3, 6, 5),
}
analysts, util_rows = [], []
aidx = 0
for r in cl.itertuples():
    s, m, j = PYRAMID[r.practice]
    levels = ["senior"] * s + ["mid"] * m + ["junior"] * j
    for i, lvl in enumerate(levels):
        aidx += 1
        aid = f"AN-{aidx:04d}"
        if r.practice == "Financial Services" and lvl in ("senior", "mid") and i < 6:
            skill = "settlements" if i % 2 == 0 else "payments"
        elif r.practice == "Healthcare & Life Sciences" and lvl in ("senior", "mid") and i < 5:
            skill = "clinical"
        elif lvl == "senior":
            skill = "specialist"
        else:
            skill = "generalist"
        # Affected clients' payments specialists all work the morning shift →
        # nobody with the skill is on 14:00-22:00 (coverage gap, computable).
        if r.role == "affected" and skill in ("settlements", "payments"):
            shift = "06:00-14:00"
        else:
            shift = rng.choice(["06:00-14:00", "14:00-22:00", "22:00-06:00"], p=[0.45, 0.4, 0.15])
        base = float(np.clip(rng.normal(77, 5), 58, 90))
        if r.role in ("healthy", "benchmark") and skill in ("settlements", "payments", "specialist"):
            base = float(rng.uniform(56, 68))
        ramp = r.client_id == "CLT-08" and lvl == "senior" and i < 2
        for w in range(WEEKS):
            wk = (STORY_START + timedelta(weeks=w)).date()
            u = base + rng.normal(0, 1.5)
            if ramp and w >= WEEKS - 9:
                u = 84 + (w - (WEEKS - 9)) * 1.6 + rng.normal(0, 0.4)
            util_rows.append((aid, r.client_id, wk.isoformat(), round(float(np.clip(u, 40, 99)), 1)))
        analysts.append(dict(analyst_id=aid, client_id=r.client_id, client_name=r.client_name,
                             name=fake.name(), seniority=lvl, skill=skill, shift_window=shift,
                             utilization_pct=util_rows[-1][3]))
out("analysts", pd.DataFrame(analysts))
out("analyst_utilization_weekly", pd.DataFrame(util_rows, columns=["analyst_id", "client_id", "week", "utilization_pct"]))

# ============================================================ portfolio architects (VP grain)
# 42 senior architects shared across accounts. Allocation drifted toward three
# accounts over the quarter; utilization rose with it.
CONC = ["CLT-08", "CLT-13", "CLT-01"]
arch, arch_asg, arch_util = [], [], []
for a in range(42):
    aid = f"AR-{a+1:03d}"
    conc = a < 14
    prac = by_id[CONC[a % 3]].practice if conc else rng.choice(list(PYRAMID))
    arch.append((aid, fake.name(), prac))
    if conc:
        primary = CONC[a % 3]
    else:
        primary = rng.choice(cl.loc[cl.practice == prac, "client_id"].values)
    others = [c for c in rng.choice(cl.client_id.values, 2, replace=False) if c != primary][:1]
    arch_asg.append((aid, primary, 0.7, True))
    for o in others:
        arch_asg.append((aid, o, 0.2, False))
    for w in range(WEEKS):
        wk = (STORY_START + timedelta(weeks=w)).date()
        drift = 0 if w < WEEKS - 13 else (w - (WEEKS - 13)) * (0.75 if conc else 0.45)
        u = 85.5 + drift + rng.normal(0, 1.2)
        arch_util.append((aid, wk.isoformat(), round(float(np.clip(u, 60, 99)), 1)))
out("architects", pd.DataFrame(arch, columns=["architect_id", "name", "home_practice"]))
out("architect_assignments", pd.DataFrame(arch_asg, columns=["architect_id", "client_id", "allocation_pct", "is_primary"]))
out("architect_utilization_weekly", pd.DataFrame(arch_util, columns=["architect_id", "week", "utilization_pct"]))

# Remediation playbook: no longer generated — it is a governed catalog in
# config/remediation_playbook.csv, published by data_generation/publish_playbook.py.

# ============================================================ incidents + activity
CATS = {
    "Financial Services": ["settlement_file", "iso_20022", "card_dispute", "onboarding", "access_request", "general"],
    "Healthcare & Life Sciences": ["hl7_interface", "ehr_access", "lab_result_sync", "phi_access", "scheduling", "general"],
    "Retail & Consumer": ["pos_outage", "inventory_sync", "ecom_checkout", "loyalty", "returns", "general"],
    "Manufacturing": ["mes_fault", "plc_telemetry", "erp_batch", "supply_edi", "access_request", "general"],
}
PAYMENTS = ["settlement_file", "iso_20022"]
Q_FS = ["Tier 1 - General", "Payments pod", "Specialist - Settlements", "Fraud & KYC", "Account team"]
Q_FS_2STAGE = ["Intake triage", "Payments pod", "Specialist - Settlements"]
Q_GEN = ["Tier 1 - General", "Specialist", "Vendor", "Account team"]
Q_GEN_2STAGE = ["Intake triage", "Specialist", "Account team"]
DOMAINS = ["ITSM & case ops", "Contact centre", "Resource & staffing",
           "SLA quality & CSAT", "Margin proxy", "CRM & account health"]
# Resolution notes are neutral, analyst-style free text drawn from the SAME
# distribution for every incident, so they carry no hint of the root cause
# (Genie must not be able to quote the answer back from the notes). Mis-triaged
# incidents draw from the main stream (len 4 keeps the draw sequence unchanged);
# all others draw from a separate stream so the story data is identical.
NOTES = ["reassigned to resolver group", "customer contacted for more detail",
         "workaround applied, monitoring", "closed per standard runbook"]
NOTE_RNG = np.random.default_rng(424242)
BASE_MTTR = {"P1": 2.4, "P2": 6.8, "P3": 20.0, "P4": 40.0}

inc, act = [], []
inc_id = 0
for ci, r in enumerate(cl.itertuples()):
    rng = np.random.default_rng(1000 + ci)   # per-client stream → clients tune independently
    is_fs = r.practice == "Financial Services"
    two = r.intake_design == "two-stage"
    queues = (Q_FS_2STAGE if two else Q_FS) if is_fs else (Q_GEN_2STAGE if two else Q_GEN)
    first_default = queues[0]
    other_cats = [c for c in CATS[r.practice] if c not in PAYMENTS]
    base_week = 95 if is_fs else int(rng.integers(45, 70))
    for w in range(WEEKS):
        week_start = STORY_START + timedelta(weeks=w)
        n_total = max(10, int(rng.normal(base_week, base_week * 0.06)))
        for k in range(n_total):
            inc_id += 1
            iid = f"INC-{inc_id:07d}"
            is_pay = is_fs and rng.random() < 0.42
            category = rng.choice(PAYMENTS) if is_pay else rng.choice(other_cats)
            created = week_start + timedelta(days=float(rng.uniform(0, 7)), hours=float(rng.uniform(0, 24)))
            if created > NOW:
                continue
            priority = rng.choice(PRIORITIES, p=[0.05, 0.25, 0.45, 0.25])
            s = (created - WAVE_START).total_seconds() / (7 * 86400)  # weeks into wave
            in_wave = r.wave_intensity > 0 and is_pay and s >= 0
            ramp = min(1.0, s / 2.5) if in_wave else 0.0
            late = max(0.0, s - 2.5) if in_wave else 0.0

            # --- intake: mis-triage probability (behaviour) ---
            if in_wave:
                p_mis = 0.05 + r.wave_intensity * (0.36 * ramp + 0.035 * late)
            elif is_pay:
                p_mis = 0.01 if two else 0.04
            else:
                p_mis = 0.0
            mis = bool(rng.random() < p_mis)

            # --- routing: handoffs ---
            lam = r.handoff_lambda + (r.wave_intensity * 0.8 * ramp if in_wave else 0.0)
            handoff = 3 + int(rng.poisson(1.1)) if mis else 1 + int(rng.poisson(lam))
            handoff = min(handoff, 7)

            # --- resolution time ---
            hour = created.hour
            mttr = BASE_MTTR[priority] * (1 + 0.12 * (handoff - 1))
            if mis:
                mttr *= 1.25
            if in_wave and 14 <= hour < 22:   # no payments specialist on shift
                mttr *= 1.3
            mttr *= float(rng.uniform(0.75, 1.25))
            if in_wave:                        # queue backs up as the wave builds
                mttr += r.wave_intensity * (4.0 if priority in ("P3", "P4") else 0.45) * s
            mttr = round(mttr, 2)
            resolved = created + timedelta(hours=mttr)
            status = "resolved" if resolved <= NOW else "open"
            tgt = SLA_HOURS[priority]
            age = (NOW - created).total_seconds() / 3600
            breached = mttr > tgt and (status == "resolved" or age > tgt)
            credit = float(contract_by_id[r.client_id][f"credit_{priority.lower()}_usd"]) if breached else 0.0

            # --- customer outcomes (only meaningful once resolved) ---
            p_fcr = r.base_fcr - 0.16 * mis - 0.03 * (handoff - 1) + rng.normal(0, 0.02)
            fcr = bool(status == "resolved" and rng.random() < p_fcr)
            reopened = bool(status == "resolved" and not fcr and rng.random() < 0.12)
            kb_p = r.kb_maturity * (0.6 if in_wave else 1.0)   # runbook predates migration
            kb_used = bool(rng.random() < kb_p)
            auto_res = bool(status == "resolved" and priority in ("P3", "P4") and not mis
                            and rng.random() < r.automation_level * 1.4)

            inc.append((iid, r.client_id, r.client_name, r.practice, r.region,
                        rng.choice(DOMAINS, p=[0.42, 0.16, 0.12, 0.14, 0.08, 0.08]),
                        category, priority, created, resolved if status == "resolved" else None,
                        mttr, fcr, reopened, tgt, breached, credit, status, is_pay,
                        rng.choice(NOTES) if mis else NOTE_RNG.choice(NOTES), kb_used, auto_res))

            # activity stream: touches; handoff_count = touches - 1 in silver
            if is_pay and mis:
                first = "Tier 1 - General"
            elif is_pay and not two and is_fs:
                first = rng.choice(["Tier 1 - General", "Payments pod"], p=[0.35, 0.65])
            else:
                first = first_default
            path = [first] + [rng.choice(queues[1:]) for _ in range(handoff)]
            t = created
            step = max(0.3, mttr / (len(path) + 1))
            for seq, q in enumerate(path):
                if seq > 0:
                    t = t + timedelta(hours=float(rng.uniform(0.3, step)))
                    if t > NOW:
                        break
                act.append((iid, r.client_id, seq, q, created if seq == 0 else t))

INC_COLS = ["incident_id", "client_id", "client_name", "practice", "region", "domain",
            "category", "priority", "created_ts", "resolved_ts", "mttr_hours",
            "fcr_flag", "reopened_flag", "sla_target_hours", "sla_breached",
            "service_credit_usd", "status", "is_payments", "resolution_note",
            "kb_article_used", "auto_resolved"]
rng = np.random.default_rng(4242)
inc_pdf = pd.DataFrame(inc, columns=INC_COLS)
out("incidents", inc_pdf)
out("incident_activity", pd.DataFrame(act, columns=["incident_id", "client_id", "seq", "queue", "entered_ts"]))

# ============================================================ interactions (CSAT)
smp = inc_pdf.sample(frac=0.6, random_state=1).reset_index(drop=True)
ts = pd.to_datetime(smp.created_ts) + pd.to_timedelta(rng.uniform(0, 6, len(smp)), unit="h")
days_ago = (NOW - ts).dt.total_seconds() / 86400
wave_s = ((ts - WAVE_START).dt.total_seconds() / (7 * 86400)).clip(lower=0)
base = np.full(len(smp), 4.15)
aff = smp.client_id.isin(cl.loc[cl.role == "affected", "client_id"]).values & smp.is_payments.values
base = np.where(aff, 4.15 - 0.12 * np.minimum(wave_s, 6), base)
base = np.where(smp.client_id.values == "CLT-08", np.where(days_ago <= 21, 3.55, 4.2), base)
# Emerging watch accounts (renewing inside two quarters): CSAT slipped in the
# last three weeks — healthy last quarter, watch now.
base = np.where(smp.client_id.values == "CLT-06", np.where(days_ago <= 21, 3.7, 4.15), base)
base = np.where(smp.client_id.values == "CLT-17", np.where(days_ago <= 21, 3.75, 4.15), base)
csat = np.clip(np.round(rng.normal(base, 0.75)), 1, 5).astype(int)
keep = ~((smp.client_id.values == "CLT-03") & (rng.random(len(smp)) < 0.06))
itx = pd.DataFrame({
    "interaction_id": [f"ITX-{i+1:07d}" for i in range(len(smp))],
    "incident_id": smp.incident_id, "client_id": smp.client_id, "client_name": smp.client_name,
    "channel": rng.choice(["phone", "email", "chat", "portal"], len(smp), p=[0.35, 0.3, 0.2, 0.15]),
    "csat_score": csat, "interaction_ts": ts,
})[keep & (ts <= NOW).values]
out("interactions", itx)

# ============================================================ scan metadata (as-of clock)
# The pipeline measures every window relative to this timestamp (not
# current_date()), so the numbers stay stable if the pipeline reruns later.
out("scan_metadata", pd.DataFrame([(NOW, WAVE_START.date().isoformat(), "FY26 Q3")],
                                  columns=["as_of_ts", "migration_go_live_date", "current_quarter"]))

# ============================================================ local sanity summary
d = inc_pdf.copy()
d["created_ts"] = pd.to_datetime(d.created_ts)
last28 = d[d.created_ts >= NOW - timedelta(days=28)]
pay = last28[last28.is_payments]
affected_ids = set(cl.loc[cl.role == "affected", "client_id"])
fs_ids = set(cl.loc[cl.practice == "Financial Services", "client_id"])
coh = pay[~pay.client_id.isin(affected_ids)]
afp = pay[pay.client_id.isin(affected_ids)]
hc = pd.DataFrame(act, columns=["incident_id","client_id","seq","queue","entered_ts"]).groupby("incident_id").size().sub(1).rename("h")
afp = afp.join(hc, on="incident_id"); coh = coh.join(hc, on="incident_id")
print(f"hpi 28d payments: affected {afp.h.mean():.2f} vs cohort {coh.h.mean():.2f}; Sterling {coh[coh.client_id=='CLT-04'].h.mean():.2f}")
cr = last28[last28.client_id.isin(affected_ids) & last28.is_payments].groupby('priority').service_credit_usd.sum()
print('credits by prio', cr.to_dict())
res = lambda x: x[x.status == "resolved"]
print(f"incidents {len(d):,} | activity {len(act):,} | interactions {len(itx):,}")
print(f"FCR 28d payments: affected {100*res(afp).fcr_flag.mean():.1f}% vs cohort {100*res(coh).fcr_flag.mean():.1f}%")
print(f"credits 28d affected payments ${afp.service_credit_usd.sum():,.0f}; portfolio 28d ${last28.service_credit_usd.sum():,.0f}")
for cid in ["CLT-01", "CLT-02", "CLT-03"]:
    for lbl, end in [("now", NOW), ("-7d", NOW - timedelta(days=7)), ("-14d", NOW - timedelta(days=14))]:
        x = d[(d.client_id == cid) & (d.priority == "P2") & (d.created_ts > end - timedelta(days=30)) & (d.created_ts <= end)]
        print(f"  {cid} P2 attainment {lbl}: {100*(1-x.sla_breached.mean()):.1f}% (n={len(x)})")
    att = lambda e: 100*(1-d[(d.client_id==cid)&(d.priority=='P2')&(d.created_ts>e-timedelta(days=30))&(d.created_ts<=e)].sla_breached.mean())
    a0, a14 = att(NOW), att(NOW-timedelta(days=14)); fl = contract_by_id[cid]['sla_critical_floor_pct']
    print(f"  {cid} breach window ≈ {(a0-fl)/((a14-a0)/14) if a14>a0 and a0>fl else None}")
wk = d[d.client_id.isin(affected_ids)].assign(w=lambda x: x.created_ts.dt.to_period('W')).groupby('w').agg(n=('incident_id','size'), open=('status', lambda v: (v=='open').sum()), br=('sla_breached','mean'))
print(wk.tail(9))

if WRITE:
    try:  # inside a Databricks job: reuse the task's Spark session
        from pyspark.sql import SparkSession
        spark = SparkSession.getActiveSession()
    except ImportError:
        spark = None
    if spark is None:  # local run
        from databricks.connect import DatabricksSession
        spark = DatabricksSession.builder.serverless(True).getOrCreate()
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
    spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.raw_data")
    for name, df in OUT.items():
        spark.createDataFrame(df).write.mode("overwrite").parquet(f"{VOL}/{name}")
        print("wrote", name, len(df))
    print("done raw")
