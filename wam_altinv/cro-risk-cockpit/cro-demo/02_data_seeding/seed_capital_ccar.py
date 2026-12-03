"""Seed Phase 3 — Capital adequacy + CCAR / OSFI ICAAP.

Bank-level. Models a ~$60B BHC with CET1 ratio ~17.6%, RWA ~$54.8B, and
three Fed-prescribed CCAR scenarios across 9 forward quarters.

Tables created (7):
  Capital:
    - rwa_components            (RWA by business line × component)
    - capital_stack             (90 days of CET1/Tier1/Total Cap + buffers)
    - stress_capital_impact     (single-shot capital bridge per scenario)
  CCAR:
    - ccar_scenarios            (3 scenarios × 9 quarters of macro paths)
    - ccar_projections          (3 scenarios × 6 BLs × 9 quarters = 162 rows)
    - capital_actions_plan      (3 scenarios × 9 quarters of dividends/buybacks)
    - ccar_submission_history   (5 prior CCAR cycles)

Idempotent. Re-run any time.

Usage:
  python seed_capital_ccar.py
"""
from __future__ import annotations
import json, random, subprocess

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

random.seed(33)

PROFILE   = "fevm-suresh"
WAREHOUSE = "cf2f0bfeff1b2c61"
CATALOG   = "serverless_stable_suresh_catalog.cro_demo"


def exec_sql(sql: str, wait: str = "50s") -> None:
    out = _spark_exec(sql)
    if out.get("status", {}).get("state") != "SUCCEEDED":
        msg = out.get("status", {}).get("error", {}).get("message", "")
        raise RuntimeError(f"SQL failed: {msg[:300]}\nSQL: {sql[:300]}")


def esc(s: str) -> str:
    return s.replace("'", "''")


DDLS = [
    f"""CREATE OR REPLACE TABLE {CATALOG}.rwa_components (
  calc_date DATE, entity STRING, business_line STRING,
  credit_rwa_usd DOUBLE, market_rwa_usd DOUBLE, op_rwa_usd DOUBLE,
  cva_rwa_usd DOUBLE, settlement_rwa_usd DOUBLE, total_rwa_usd DOUBLE,
  approach STRING, updated_at TIMESTAMP)
COMMENT 'RWA by component and business line. Credit RWA via Basel III SA; market via FRTB SA; op via SMA; CVA per Basel CVA framework.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.capital_stack (
  calc_date DATE, entity STRING,
  cet1_usd DOUBLE, at1_usd DOUBLE, tier2_usd DOUBLE,
  cet1_deductions_usd DOUBLE, total_tier1_usd DOUBLE, total_capital_usd DOUBLE,
  total_rwa_usd DOUBLE, total_assets_usd DOUBLE,
  cet1_ratio DOUBLE, tier1_ratio DOUBLE, total_capital_ratio DOUBLE, leverage_ratio DOUBLE,
  cet1_min_required DOUBLE, capital_conservation_buffer DOUBLE,
  gsib_surcharge DOUBLE, countercyclical_buffer DOUBLE,
  cet1_total_requirement DOUBLE, cet1_buffer_headroom DOUBLE,
  updated_at TIMESTAMP)
COMMENT 'Daily capital adequacy stack. Basel III: CET1 4.5% min + 2.5% CCB + GSIB surcharge + CCyB.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.ccar_scenarios (
  scenario_id STRING, scenario_name STRING, cycle_year INT,
  description STRING, regulator STRING,
  q_index INT, q_label STRING,
  real_gdp_growth_pct DOUBLE, unemployment_pct DOUBLE,
  equity_index_pct_change DOUBLE, vix_level DOUBLE,
  treasury_10y_pct DOUBLE, bbb_corp_spread_bp DOUBLE,
  house_price_pct_change DOUBLE, commercial_re_pct_change DOUBLE,
  updated_at TIMESTAMP)
COMMENT 'CCAR / OSFI ICAAP macro scenario paths. 3 prescribed scenarios × 9 quarters: Baseline, Adverse, Severely Adverse.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.ccar_projections (
  scenario_id STRING, cycle_year INT, business_line STRING,
  q_index INT, q_label STRING,
  ppnr_usd DOUBLE, credit_losses_usd DOUBLE, market_losses_usd DOUBLE, op_losses_usd DOUBLE,
  pre_tax_net_income_usd DOUBLE, rwa_usd DOUBLE,
  cet1_usd DOUBLE, cet1_ratio DOUBLE, cet1_min_requirement DOUBLE,
  buffer_headroom_pct DOUBLE, breach_min BOOLEAN, updated_at TIMESTAMP)
COMMENT 'CCAR 9-quarter forward projections per scenario × business line.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.capital_actions_plan (
  cycle_year INT, q_index INT, q_label STRING, scenario_id STRING,
  common_dividends_usd DOUBLE, share_buybacks_usd DOUBLE,
  preferred_dividends_usd DOUBLE, issuances_usd DOUBLE,
  net_capital_distribution_usd DOUBLE,
  proposed_or_approved STRING, updated_at TIMESTAMP)
COMMENT 'Proposed quarterly capital actions submitted with CCAR.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.ccar_submission_history (
  cycle_year INT, submission_date DATE, result_date DATE,
  regulator STRING, result STRING,
  cet1_trough_pct DOUBLE, trough_quarter STRING,
  capital_plan_approved BOOLEAN, conditional_findings STRING,
  notes STRING, updated_at TIMESTAMP)
COMMENT 'Past CCAR / ICAAP submission outcomes. Result: Pass / Conditional Pass / Objected.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.stress_capital_impact (
  calc_date DATE, entity STRING, scenario_id STRING,
  rwa_increase_pct DOUBLE, cet1_decline_usd DOUBLE, cet1_decline_pct DOUBLE,
  post_stress_cet1_ratio DOUBLE, headroom_change_pct DOUBLE,
  flagged_for_capital_action BOOLEAN, updated_at TIMESTAMP)
COMMENT 'Single-shot capital bridge — instantaneous capital impact under named CCAR scenarios.'""",
]


BL = [
    ('Capital Markets',   8_400_000_000,  3_800_000_000, 4_867_500_000, 1_200_000_000, 80_000_000),
    ('Retail Banking',    18_200_000_000, 0,             3_150_000_000, 0,             0),
    ('Corporate Banking', 9_100_000_000,  200_000_000,   1_552_500_000, 280_000_000,   45_000_000),
    ('Asset Management',  650_000_000,    120_000_000,   765_000_000,   0,             0),
    ('Wealth Mgmt',       380_000_000,    50_000_000,    642_500_000,   0,             0),
    ('Treasury',          420_000_000,    180_000_000,   638_750_000,   100_000_000,   0),
]
TOTAL_RWA = sum(cr + mr + op + cva + st for _, cr, mr, op, cva, st in BL)


def seed_rwa():
    rows = []
    for bl, cr, mr, op, cva, st in BL:
        total = cr + mr + op + cva + st
        rows.append(f"(current_date(), 'BANK_TREASURY', '{bl}', {cr}, {mr}, {op}, {cva}, {st}, {total}, 'Basel III SA / FRTB SA / SMA', current_timestamp())")
    exec_sql(f"INSERT INTO {CATALOG}.rwa_components (calc_date, entity, business_line, credit_rwa_usd, market_rwa_usd, op_rwa_usd, cva_rwa_usd, settlement_rwa_usd, total_rwa_usd, approach, updated_at) VALUES " + ",".join(rows))


def seed_capital_stack():
    cet1, at1, t2, dedu = 9_800_000_000, 1_500_000_000, 1_200_000_000, 200_000_000
    rows = []
    for d in range(90):
        days_ago = 89 - d
        cet1 *= 1 + random.gauss(0, 0.0015)
        at1  *= 1 + random.gauss(0, 0.0008)
        t2   *= 1 + random.gauss(0, 0.0008)
        t1, tc = cet1 + at1, cet1 + at1 + t2
        rwa = TOTAL_RWA * (1 + random.gauss(0, 0.003))
        assets = 65_000_000_000 * (1 + random.gauss(0, 0.002))
        cet1_r = cet1 / rwa * 100
        t1_r   = t1 / rwa * 100
        tc_r   = tc / rwa * 100
        lev_r  = t1 / assets * 100
        cet1_min, ccb, gsib, ccyb = 4.5, 2.5, 1.0, 0.0
        req = cet1_min + ccb + gsib + ccyb
        headroom = cet1_r - req
        rows.append(
            f"(date_sub(current_date(), {days_ago}), 'BANK_TREASURY', "
            f"{cet1:.0f}, {at1:.0f}, {t2:.0f}, {dedu}, {t1:.0f}, {tc:.0f}, "
            f"{rwa:.0f}, {assets:.0f}, {cet1_r:.4f}, {t1_r:.4f}, {tc_r:.4f}, {lev_r:.4f}, "
            f"{cet1_min}, {ccb}, {gsib}, {ccyb}, {req}, {headroom:.4f}, current_timestamp())"
        )
    for chunk in range(0, len(rows), 30):
        exec_sql(f"INSERT INTO {CATALOG}.capital_stack (calc_date, entity, cet1_usd, at1_usd, tier2_usd, cet1_deductions_usd, total_tier1_usd, total_capital_usd, total_rwa_usd, total_assets_usd, cet1_ratio, tier1_ratio, total_capital_ratio, leverage_ratio, cet1_min_required, capital_conservation_buffer, gsib_surcharge, countercyclical_buffer, cet1_total_requirement, cet1_buffer_headroom, updated_at) VALUES " + ",".join(rows[chunk:chunk + 30]))


SCENARIOS_MACRO = {
    'BASELINE': {
        'name': 'Baseline',
        'desc': 'Fed economists baseline projection: modest growth, stable employment',
        'gdp': [2.1, 2.2, 2.2, 2.3, 2.3, 2.3, 2.2, 2.1, 2.0],
        'unemp': [4.0, 4.0, 3.9, 3.9, 3.9, 3.9, 4.0, 4.0, 4.0],
        'equity': [3, 4, 5, 6, 7, 7, 8, 8, 8],
        'vix': [16, 16, 16, 17, 17, 17, 17, 16, 16],
        'ust10': [4.10, 4.05, 4.00, 3.95, 3.95, 3.95, 3.90, 3.90, 3.90],
        'bbb_sp': [110, 110, 110, 105, 105, 105, 105, 105, 100],
        'hpi': [3, 4, 4, 4, 4, 4, 3, 3, 3],
        'cre': [2, 2, 2, 3, 3, 3, 3, 3, 3],
    },
    'ADVERSE': {
        'name': 'Adverse',
        'desc': 'Moderate recession: -1% GDP, unemployment to 7%, equity -25%, credit spreads widen',
        'gdp': [-0.5, -1.2, -1.8, -1.5, -0.8, 0.5, 1.2, 1.8, 2.1],
        'unemp': [4.5, 5.4, 6.2, 6.8, 7.0, 6.8, 6.5, 6.0, 5.5],
        'equity': [-10, -18, -22, -25, -22, -18, -12, -6, 0],
        'vix': [22, 28, 32, 35, 32, 28, 24, 22, 20],
        'ust10': [3.50, 3.20, 3.00, 2.80, 2.90, 3.00, 3.20, 3.40, 3.60],
        'bbb_sp': [180, 240, 290, 320, 300, 270, 230, 200, 180],
        'hpi': [-2, -5, -8, -10, -10, -8, -5, -2, 0],
        'cre': [-5, -12, -18, -20, -20, -18, -14, -10, -6],
    },
    'SEVERELY_ADVERSE': {
        'name': 'Severely Adverse',
        'desc': 'Deep recession: -5% GDP, unemployment to 10%, equity -55%, 10Y -250bp',
        'gdp': [-3.0, -5.5, -6.0, -4.0, -1.0, 1.5, 2.5, 3.0, 2.8],
        'unemp': [5.5, 7.5, 9.0, 10.0, 10.2, 9.8, 9.0, 8.0, 7.0],
        'equity': [-25, -45, -55, -55, -45, -32, -18, -8, 0],
        'vix': [35, 55, 65, 70, 60, 48, 35, 28, 24],
        'ust10': [3.00, 2.20, 1.50, 1.30, 1.50, 1.80, 2.20, 2.60, 3.00],
        'bbb_sp': [280, 420, 540, 580, 520, 440, 360, 290, 240],
        'hpi': [-5, -15, -22, -28, -28, -22, -15, -8, -2],
        'cre': [-12, -28, -38, -42, -42, -36, -28, -20, -12],
    },
}


def seed_scenarios():
    rows = []
    for sid, s in SCENARIOS_MACRO.items():
        name, desc = esc(s['name']), esc(s['desc'])
        for q in range(9):
            rows.append(
                f"('{sid}', '{name}', 2026, '{desc}', 'US Federal Reserve', {q+1}, 'Q{q+1}', "
                f"{s['gdp'][q]}, {s['unemp'][q]}, {s['equity'][q]}, {s['vix'][q]}, {s['ust10'][q]}, "
                f"{s['bbb_sp'][q]}, {s['hpi'][q]}, {s['cre'][q]}, current_timestamp())"
            )
    exec_sql(f"INSERT INTO {CATALOG}.ccar_scenarios (scenario_id, scenario_name, cycle_year, description, regulator, q_index, q_label, real_gdp_growth_pct, unemployment_pct, equity_index_pct_change, vix_level, treasury_10y_pct, bbb_corp_spread_bp, house_price_pct_change, commercial_re_pct_change, updated_at) VALUES " + ",".join(rows))


def seed_projections():
    BL_NAMES = ['Capital Markets', 'Retail Banking', 'Corporate Banking', 'Asset Management', 'Wealth Mgmt', 'Treasury']
    BL_PPNR = {'Capital Markets': 220, 'Retail Banking': 280, 'Corporate Banking': 180, 'Asset Management': 80, 'Wealth Mgmt': 65, 'Treasury': 45}
    BL_RWA  = {'Capital Markets': 0.35, 'Retail Banking': 0.41, 'Corporate Banking': 0.21, 'Asset Management': 0.03, 'Wealth Mgmt': 0.02, 'Treasury': 0.025}
    LIFTS = {
        'BASELINE':         {'ppnr':[1.00, 1.01, 1.02, 1.03, 1.04, 1.05, 1.05, 1.06, 1.06], 'credit':[35, 38, 38, 40, 42, 42, 45, 45, 45], 'mkt':[20]*9, 'op':[15]*9, 'rwa':[1.00, 1.01, 1.01, 1.02, 1.02, 1.03, 1.03, 1.04, 1.04]},
        'ADVERSE':          {'ppnr':[0.92, 0.85, 0.78, 0.74, 0.78, 0.84, 0.90, 0.96, 1.00], 'credit':[80, 140, 220, 280, 260, 200, 140, 100, 80], 'mkt':[60, 90, 100, 110, 90, 70, 55, 40, 30], 'op':[25, 35, 40, 42, 38, 32, 28, 22, 18], 'rwa':[1.04, 1.10, 1.14, 1.16, 1.15, 1.12, 1.08, 1.05, 1.02]},
        'SEVERELY_ADVERSE': {'ppnr':[0.78, 0.62, 0.50, 0.45, 0.52, 0.62, 0.74, 0.86, 0.94], 'credit':[180, 380, 580, 720, 680, 480, 300, 200, 140], 'mkt':[160, 280, 320, 340, 280, 200, 140, 90, 60], 'op':[55, 85, 100, 110, 95, 75, 55, 38, 28], 'rwa':[1.08, 1.20, 1.28, 1.32, 1.30, 1.24, 1.16, 1.10, 1.05]},
    }
    initial_cet1 = 9_800_000_000
    rows = []
    for sid, scen in LIFTS.items():
        cet1 = initial_cet1
        for q in range(9):
            ppnr_mult = scen['ppnr'][q]
            cl_q = scen['credit'][q] * 1e6
            ml_q = scen['mkt'][q] * 1e6
            ol_q = scen['op'][q] * 1e6
            rwa_q = TOTAL_RWA * scen['rwa'][q]
            for bl in BL_NAMES:
                ppnr = BL_PPNR[bl] * 1e6 * ppnr_mult
                share = BL_RWA[bl]
                cl = cl_q * share
                ml = ml_q * (0.6 if bl == 'Capital Markets' else 0.15 if bl == 'Treasury' else 0.15 if bl == 'Corporate Banking' else 0.10 if bl == 'Asset Management' else 0)
                op_loss = ol_q * share
                ptni = ppnr - cl - ml - op_loss
                rwa_bl = rwa_q * share
                ratio = (cet1 / rwa_q) * 100
                headroom = ratio - 7.0
                breach = ratio < 4.5
                rows.append(
                    f"('{sid}', 2026, '{bl}', {q+1}, 'Q{q+1}', "
                    f"{ppnr:.0f}, {cl:.0f}, {ml:.0f}, {op_loss:.0f}, {ptni:.0f}, "
                    f"{rwa_bl:.0f}, {cet1:.0f}, {ratio:.4f}, 4.5, {headroom:.4f}, {'TRUE' if breach else 'FALSE'}, current_timestamp())"
                )
            bank_ptni = sum(BL_PPNR[bl] * 1e6 * ppnr_mult for bl in BL_NAMES) - cl_q - ml_q - ol_q
            tax = bank_ptni * 0.25 if bank_ptni > 0 else bank_ptni * 0.05
            distribution = 0 if sid == 'SEVERELY_ADVERSE' and ratio < 9 else 650e6
            cet1 += (bank_ptni - tax - distribution)
    for chunk in range(0, len(rows), 50):
        exec_sql(f"INSERT INTO {CATALOG}.ccar_projections (scenario_id, cycle_year, business_line, q_index, q_label, ppnr_usd, credit_losses_usd, market_losses_usd, op_losses_usd, pre_tax_net_income_usd, rwa_usd, cet1_usd, cet1_ratio, cet1_min_requirement, buffer_headroom_pct, breach_min, updated_at) VALUES " + ",".join(rows[chunk:chunk + 50]))


def seed_capital_actions():
    rows = []
    for sid in ('BASELINE', 'ADVERSE', 'SEVERELY_ADVERSE'):
        for q in range(9):
            if sid == 'BASELINE':
                div, buy, pref, iss = 250_000_000, 400_000_000, 25_000_000, 0
            elif sid == 'ADVERSE':
                div = 250_000_000 if q < 2 else 150_000_000
                buy = 400_000_000 if q < 1 else (200_000_000 if q < 3 else 100_000_000)
                pref, iss = 25_000_000, 0
            else:
                div = 250_000_000 if q < 1 else (50_000_000 if q < 6 else 150_000_000)
                buy = 200_000_000 if q < 1 else 0
                pref, iss = 25_000_000, (500_000_000 if q == 2 else 0)
            net = div + buy + pref - iss
            approved = 'Approved' if sid == 'BASELINE' else 'Proposed'
            rows.append(f"(2026, {q+1}, 'Q{q+1}', '{sid}', {div}, {buy}, {pref}, {iss}, {net}, '{approved}', current_timestamp())")
    exec_sql(f"INSERT INTO {CATALOG}.capital_actions_plan (cycle_year, q_index, q_label, scenario_id, common_dividends_usd, share_buybacks_usd, preferred_dividends_usd, issuances_usd, net_capital_distribution_usd, proposed_or_approved, updated_at) VALUES " + ",".join(rows))


def seed_history():
    HIST = [
        (2021, 365*5,    'Pass',             10.8, 'Q5', True, 'No findings'),
        (2022, 365*4,    'Pass',             10.2, 'Q4', True, 'No findings'),
        (2023, 365*3,    'Conditional Pass',  9.4, 'Q5', True, 'Minor finding on op risk capital methodology — remediated'),
        (2024, 365*2,    'Pass',             11.1, 'Q5', True, 'No findings'),
        (2025, 365*1+45, 'Conditional Pass', 10.5, 'Q4', True, 'Conditional: operational risk capital adequacy — annual remediation submitted'),
    ]
    rows = []
    for cy, days, result, trough, q, approved, notes in HIST:
        rows.append(
            f"({cy}, date_sub(current_date(), {days}), date_sub(current_date(), {days - 90}), "
            f"'US Federal Reserve', '{result}', {trough}, '{q}', {'TRUE' if approved else 'FALSE'}, "
            f"'{esc(notes)}', 'Cycle complete', current_timestamp())"
        )
    exec_sql(f"INSERT INTO {CATALOG}.ccar_submission_history (cycle_year, submission_date, result_date, regulator, result, cet1_trough_pct, trough_quarter, capital_plan_approved, conditional_findings, notes, updated_at) VALUES " + ",".join(rows))


def seed_stress_impact():
    IMPACTS = [
        ('BASELINE',         1.04,           0,    0.0,  18.5, -0.3, False),
        ('ADVERSE',          1.16, 1_200_000_000, 12.2,  14.1, -4.7, False),
        ('SEVERELY_ADVERSE', 1.32, 3_400_000_000, 34.7,  10.2, -8.6, True),
    ]
    rows = []
    for sid, rwa, decl, decl_pct, post, hr, flag in IMPACTS:
        rows.append(f"(current_date(), 'BANK_TREASURY', '{sid}', {(rwa-1)*100}, {decl}, {decl_pct}, {post}, {hr}, {'TRUE' if flag else 'FALSE'}, current_timestamp())")
    exec_sql(f"INSERT INTO {CATALOG}.stress_capital_impact (calc_date, entity, scenario_id, rwa_increase_pct, cet1_decline_usd, cet1_decline_pct, post_stress_cet1_ratio, headroom_change_pct, flagged_for_capital_action, updated_at) VALUES " + ",".join(rows))


def main():
    print("Creating Phase 3 tables …")
    for ddl in DDLS:
        exec_sql(ddl)
    print(f"  {len(DDLS)} tables created.")
    print("Seeding capital adequacy (RWA + 90d stack + stress bridge) …")
    seed_rwa()
    seed_capital_stack()
    seed_stress_impact()
    print(f"  Total bank RWA: ${TOTAL_RWA / 1e9:.2f}B")
    print("Seeding CCAR (3 scenarios × 9 quarters × 6 BLs + 5 prior cycles + capital actions) …")
    seed_scenarios()
    seed_projections()
    seed_capital_actions()
    seed_history()
    print("Phase 3 seed complete.")


if __name__ == "__main__":
    main()
