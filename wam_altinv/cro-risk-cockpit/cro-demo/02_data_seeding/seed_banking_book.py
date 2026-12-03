"""Seed Phase 1 — Banking Book tables (Liquidity + IRRBB).

Bank-level (BANK_TREASURY entity) — not per-fund. Models a ~$60B BHC with
healthy capital ratios and Basel III-compliant LCR / NSFR.

Tables created (9):
  Liquidity:
    - liquidity_daily            (252 days of LCR/NSFR/HQLA history)
    - funding_sources            (11 funding source records)
    - cashflow_ladder            (8 maturity buckets, today's snapshot)
    - intraday_liquidity_obs     (30 days × 24 hours = 720 hourly obs)
  IRRBB:
    - irrbb_scenarios            (6 Basel BCBS d368 prescribed shocks)
    - irrbb_eve_sensitivity      (ΔEVE per scenario, current snapshot)
    - irrbb_nii_projection       (12-month NII per scenario)
    - repricing_gap              (8 repricing buckets, current snapshot)
    - nmd_assumptions            (5 non-maturity deposit products)

Idempotent: CREATE OR REPLACE + INSERT. Re-run any time to reset.

Usage:
  python seed_banking_book.py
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

random.seed(42)

PROFILE   = "fevm-suresh"
WAREHOUSE = "cf2f0bfeff1b2c61"
CATALOG   = "serverless_stable_suresh_catalog.cro_demo"


def exec_sql(sql: str, wait: str = "50s") -> None:
    out = _spark_exec(sql)
    state = out.get("status", {}).get("state")
    if state != "SUCCEEDED":
        msg = out.get("status", {}).get("error", {}).get("message", "")
        raise RuntimeError(f"SQL failed: {msg[:300]}\nSQL: {sql[:300]}")


# ── DDLs ─────────────────────────────────────────────────────────────────────

DDLS = [
    f"""CREATE OR REPLACE TABLE {CATALOG}.liquidity_daily (
  calc_date DATE, entity STRING, hqla_level1 DOUBLE, hqla_level2a DOUBLE, hqla_level2b DOUBLE,
  total_hqla DOUBLE, net_outflows_30d DOUBLE, lcr DOUBLE,
  asf DOUBLE, rsf DOUBLE, nsfr DOUBLE, total_assets DOUBLE, funding_gap_1y DOUBLE,
  updated_at TIMESTAMP)
COMMENT 'Daily liquidity metrics for the consolidated bank. LCR = HQLA/net_outflows_30d (min 100%). NSFR = ASF/RSF (min 100%). Bank-level entity, not per-fund.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.funding_sources (
  source_id STRING, entity STRING, source_name STRING, source_category STRING,
  notional_usd DOUBLE, maturity_bucket STRING, cost_bps DOUBLE, stable_share_pct DOUBLE,
  updated_at TIMESTAMP)
COMMENT 'Bank funding sources by category: Retail Deposits, Operational Deposits, Wholesale Unsecured, Secured/Repo, Term/FHLB. Stable share drives NSFR.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.cashflow_ladder (
  calc_date DATE, entity STRING, maturity_bucket STRING, bucket_order INT,
  inflows_usd DOUBLE, outflows_usd DOUBLE, net_usd DOUBLE, cumulative_net_usd DOUBLE,
  updated_at TIMESTAMP)
COMMENT 'Contractual cash flow ladder by maturity bucket. Net 30-day position drives LCR.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.intraday_liquidity_obs (
  obs_date DATE, hour_of_day INT, peak_gap_usd DOUBLE,
  payments_in_usd DOUBLE, payments_out_usd DOUBLE, net_settled_usd DOUBLE,
  updated_at TIMESTAMP)
COMMENT 'Hourly intraday liquidity observations. Peak gap = max cumulative net outflow within the hour.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.irrbb_scenarios (
  scenario_id STRING, scenario_name STRING, scenario_type STRING,
  shock_description STRING, parallel_bp INT, short_end_bp INT, long_end_bp INT,
  basel_prescribed BOOLEAN)
COMMENT 'Basel IRRBB-prescribed rate shock scenarios per BCBS d368: parallel up/down, steepener, flattener, short-rate up/down.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.irrbb_eve_sensitivity (
  calc_date DATE, entity STRING, scenario_id STRING,
  delta_eve_usd DOUBLE, delta_eve_pct_cet1 DOUBLE, breach_15pct BOOLEAN,
  updated_at TIMESTAMP)
COMMENT 'Delta EVE per IRRBB scenario. Basel outlier test: ΔEVE >15% of Tier 1 capital triggers supervisory action.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.irrbb_nii_projection (
  calc_date DATE, entity STRING, scenario_id STRING, projection_month INT,
  nii_usd DOUBLE, delta_nii_usd DOUBLE, updated_at TIMESTAMP)
COMMENT '12-month forward NII projection per IRRBB scenario.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.repricing_gap (
  calc_date DATE, entity STRING, repricing_bucket STRING, bucket_order INT,
  assets_usd DOUBLE, liabilities_usd DOUBLE, gap_usd DOUBLE, cumulative_gap_usd DOUBLE,
  updated_at TIMESTAMP)
COMMENT 'Asset-liability repricing gap by maturity bucket. Positive gap = asset-sensitive bank.'""",

    f"""CREATE OR REPLACE TABLE {CATALOG}.nmd_assumptions (
  product_name STRING, beta_pct DOUBLE, decay_rate_annual DOUBLE,
  core_stable_share DOUBLE, effective_duration DOUBLE, rationale STRING)
COMMENT 'Non-maturity deposit (NMD) behavioral assumptions. Beta = % of rate change passed through; effective duration drives IRRBB.'""",
]


def seed_irrbb_scenarios():
    exec_sql(f"""INSERT INTO {CATALOG}.irrbb_scenarios
(scenario_id, scenario_name, scenario_type, shock_description,
 parallel_bp, short_end_bp, long_end_bp, basel_prescribed) VALUES
('PAR_UP',    'Parallel Up +200bp',   'parallel', 'All tenors shift up 200bp',         200,  200,  200, TRUE),
('PAR_DN',    'Parallel Down -200bp', 'parallel', 'All tenors shift down 200bp',      -200, -200, -200, TRUE),
('STEEPENER', 'Steepener',            'twist',    'Short end down, long end up',         0, -150,  150, TRUE),
('FLATTENER', 'Flattener',            'twist',    'Short end up, long end down',         0,  150, -150, TRUE),
('SHORT_UP',  'Short Rate Up',        'short',    'Short end up 250bp, long unch',       0,  250,    0, TRUE),
('SHORT_DN',  'Short Rate Down',      'short',    'Short end down 250bp, long unch',     0, -250,    0, TRUE)""")


def seed_irrbb_eve():
    exec_sql(f"""INSERT INTO {CATALOG}.irrbb_eve_sensitivity
(calc_date, entity, scenario_id, delta_eve_usd, delta_eve_pct_cet1, breach_15pct, updated_at) VALUES
(current_date(), 'BANK_TREASURY', 'PAR_UP',    -3150000000, -31.5, TRUE,  current_timestamp()),
(current_date(), 'BANK_TREASURY', 'PAR_DN',     2820000000,  28.2, TRUE,  current_timestamp()),
(current_date(), 'BANK_TREASURY', 'STEEPENER',  -485000000,  -4.85, FALSE, current_timestamp()),
(current_date(), 'BANK_TREASURY', 'FLATTENER',   410000000,   4.10, FALSE, current_timestamp()),
(current_date(), 'BANK_TREASURY', 'SHORT_UP',  -1240000000, -12.4, FALSE, current_timestamp()),
(current_date(), 'BANK_TREASURY', 'SHORT_DN',   1115000000,  11.15, FALSE, current_timestamp())""")


def seed_irrbb_nii():
    base = 250_000_000.0
    scenarios = {
        'PAR_UP':    [0, 5, 12, 20, 28, 32, 35, 35, 35, 35, 35, 35],
        'PAR_DN':    [0, -5, -12, -20, -28, -30, -32, -33, -33, -32, -31, -30],
        'STEEPENER': [0, 2, 4, 6, 8, 9, 10, 10, 10, 10, 10, 10],
        'FLATTENER': [0, -2, -4, -6, -7, -8, -8, -8, -8, -8, -8, -8],
        'SHORT_UP':  [0, 3, 8, 14, 20, 24, 26, 27, 28, 28, 28, 28],
        'SHORT_DN':  [0, -3, -8, -14, -20, -22, -24, -25, -25, -25, -25, -25],
    }
    rows = []
    for sid, lifts in scenarios.items():
        for m, lift in enumerate(lifts, 1):
            nii = base * (1 + lift / 1000)
            rows.append(f"(current_date(), 'BANK_TREASURY', '{sid}', {m}, {nii:.0f}, {nii - base:.0f}, current_timestamp())")
    exec_sql(f"INSERT INTO {CATALOG}.irrbb_nii_projection (calc_date, entity, scenario_id, projection_month, nii_usd, delta_nii_usd, updated_at) VALUES " + ",".join(rows))


def seed_repricing_gap():
    buckets = [
        ('Overnight', 1,  4_500_000_000,  2_200_000_000),
        ('1d-1m',     2,  6_800_000_000,  3_500_000_000),
        ('1m-3m',     3,  5_200_000_000,  4_100_000_000),
        ('3m-6m',     4,  3_800_000_000,  4_900_000_000),
        ('6m-1y',     5,  4_100_000_000,  6_200_000_000),
        ('1y-2y',     6,  6_500_000_000,  8_400_000_000),
        ('2y-5y',     7,  18_900_000_000, 14_300_000_000),
        ('5y+',       8,  15_200_000_000, 21_400_000_000),
    ]
    cum, rows = 0, []
    for name, ord_, a, l in buckets:
        gap = a - l
        cum += gap
        rows.append(f"(current_date(), 'BANK_TREASURY', '{name}', {ord_}, {a}, {l}, {gap}, {cum}, current_timestamp())")
    exec_sql(f"INSERT INTO {CATALOG}.repricing_gap (calc_date, entity, repricing_bucket, bucket_order, assets_usd, liabilities_usd, gap_usd, cumulative_gap_usd, updated_at) VALUES " + ",".join(rows))


def seed_nmd():
    exec_sql(f"""INSERT INTO {CATALOG}.nmd_assumptions
(product_name, beta_pct, decay_rate_annual, core_stable_share, effective_duration, rationale) VALUES
('Retail Checking',         0.15, 0.08, 0.75, 4.2, 'Low rate sensitivity (15% beta), 8% annual decay; 75% core stable per Basel NSFR floor.'),
('Retail Savings',          0.25, 0.05, 0.70, 3.8, '25% beta — retail savers respond to rate competition but slowly. 5% annual run-off.'),
('Small Business Checking', 0.30, 0.10, 0.60, 3.2, 'Higher beta than retail; SMBs more rate-aware. Faster decay during recession.'),
('Operational Deposits',    0.50, 0.15, 0.50, 2.5, 'Wholesale operational — rate-sensitive. 50% counts as core under LCR.'),
('Non-Op Wholesale',        0.80, 0.25, 0.25, 1.5, '80% rate pass-through; flighty during stress. Only 25% core-stable.')""")


def seed_liquidity_daily():
    hqla_l1, hqla_l2a, hqla_l2b = 8_000_000_000, 1_500_000_000, 500_000_000
    outflows, assets = 8_000_000_000, 65_000_000_000
    rows = []
    for i in range(252):
        offset = 251 - i
        hqla_l1  *= 1 + random.gauss(0, 0.005)  - 0.0001 * (hqla_l1  - 8_000_000_000) / 1e9
        hqla_l2a *= 1 + random.gauss(0, 0.008)  - 0.0001 * (hqla_l2a - 1_500_000_000) / 1e8
        hqla_l2b *= 1 + random.gauss(0, 0.012)  - 0.0001 * (hqla_l2b - 500_000_000)   / 1e7
        outflows *= 1 + random.gauss(0, 0.008)  - 0.0001 * (outflows - 8_000_000_000) / 1e9
        assets   *= 1 + random.gauss(0, 0.003)  - 0.0001 * (assets   - 65_000_000_000) / 1e10
        total_hqla = hqla_l1 + 0.85 * hqla_l2a + 0.50 * hqla_l2b
        lcr = total_hqla / outflows * 100
        asf = 42_000_000_000 + random.gauss(0, 500_000_000)
        rsf = 38_000_000_000 + random.gauss(0, 400_000_000)
        nsfr = asf / rsf * 100
        gap = -2_000_000_000 + random.gauss(0, 200_000_000)
        rows.append(
            f"(date_sub(current_date(), {offset}), 'BANK_TREASURY', "
            f"{hqla_l1:.0f}, {hqla_l2a:.0f}, {hqla_l2b:.0f}, {total_hqla:.0f}, "
            f"{outflows:.0f}, {lcr:.4f}, {asf:.0f}, {rsf:.0f}, {nsfr:.4f}, "
            f"{assets:.0f}, {gap:.0f}, current_timestamp())"
        )
    for chunk in range(0, len(rows), 50):
        batch = rows[chunk:chunk + 50]
        exec_sql(f"INSERT INTO {CATALOG}.liquidity_daily (calc_date, entity, hqla_level1, hqla_level2a, hqla_level2b, total_hqla, net_outflows_30d, lcr, asf, rsf, nsfr, total_assets, funding_gap_1y, updated_at) VALUES " + ",".join(batch))


def seed_funding_sources():
    fs = [
        ('FS-001', 'Retail Demand Deposits',  'Retail Deposits',     14_500_000_000, '5y+',     25,  0.92),
        ('FS-002', 'Retail Savings Deposits', 'Retail Deposits',     10_800_000_000, '5y+',     35,  0.88),
        ('FS-003', 'Small Business Checking', 'Retail Deposits',     3_200_000_000,  '1-5y',    42,  0.78),
        ('FS-004', 'Operational Deposits',    'Operational Deposits',8_100_000_000,  '1-5y',    85,  0.50),
        ('FS-005', 'Wholesale Unsecured CD',  'Wholesale Unsecured', 4_500_000_000,  '91-365d', 155, 0.25),
        ('FS-006', 'Commercial Paper',        'Wholesale Unsecured', 2_800_000_000,  '31-90d',  180, 0.10),
        ('FS-007', 'Wholesale Term Notes',    'Wholesale Unsecured', 2_200_000_000,  '1-5y',    220, 0.50),
        ('FS-008', 'Repo (Sov Collateral)',   'Secured/Repo',        3_400_000_000,  '8-30d',   95,  0.20),
        ('FS-009', 'Repo (Agency MBS)',       'Secured/Repo',        1_600_000_000,  '8-30d',   105, 0.20),
        ('FS-010', 'FHLB Advances',           'Term/FHLB',           2_500_000_000,  '1-5y',    165, 0.65),
        ('FS-011', 'Term Funding Note',       'Term/FHLB',           1_500_000_000,  '5y+',     245, 0.95),
    ]
    rows = []
    for sid, name, cat, amt, mat, cost, stable in fs:
        rows.append(f"('{sid}', 'BANK_TREASURY', '{name}', '{cat}', {amt}, '{mat}', {cost}, {stable}, current_timestamp())")
    exec_sql(f"INSERT INTO {CATALOG}.funding_sources (source_id, entity, source_name, source_category, notional_usd, maturity_bucket, cost_bps, stable_share_pct, updated_at) VALUES " + ",".join(rows))


def seed_cashflow_ladder():
    buckets = [
        ('Overnight', 1,  3_200_000_000,  4_100_000_000),
        ('2-7d',      2,  2_800_000_000,  3_500_000_000),
        ('8-30d',     3,  4_500_000_000,  5_800_000_000),
        ('31-90d',    4,  6_200_000_000,  7_400_000_000),
        ('91-180d',   5,  5_400_000_000,  5_900_000_000),
        ('181-365d',  6,  8_100_000_000,  8_300_000_000),
        ('1-5y',      7,  16_800_000_000, 14_200_000_000),
        ('5y+',       8,  14_500_000_000, 11_800_000_000),
    ]
    cum, rows = 0, []
    for name, ord_, in_, out in buckets:
        net = in_ - out
        cum += net
        rows.append(f"(current_date(), 'BANK_TREASURY', '{name}', {ord_}, {in_}, {out}, {net}, {cum}, current_timestamp())")
    exec_sql(f"INSERT INTO {CATALOG}.cashflow_ladder (calc_date, entity, maturity_bucket, bucket_order, inflows_usd, outflows_usd, net_usd, cumulative_net_usd, updated_at) VALUES " + ",".join(rows))


def seed_intraday():
    random.seed(7)
    rows = []
    for d in range(30):
        for hour in range(24):
            peak_mult = 1.0
            if hour in (9, 10, 13, 14): peak_mult = 1.8
            elif hour in (8, 11, 12, 15): peak_mult = 1.4
            elif hour < 7 or hour > 18: peak_mult = 0.3
            gap = 350_000_000 * peak_mult * (1 + random.gauss(0, 0.15))
            pin = 1_200_000_000 * peak_mult * (1 + random.gauss(0, 0.12))
            pout = 1_180_000_000 * peak_mult * (1 + random.gauss(0, 0.12))
            net = pin - pout
            rows.append(f"(date_sub(current_date(), {29 - d}), {hour}, {gap:.0f}, {pin:.0f}, {pout:.0f}, {net:.0f}, current_timestamp())")
    for chunk in range(0, len(rows), 100):
        exec_sql(f"INSERT INTO {CATALOG}.intraday_liquidity_obs (obs_date, hour_of_day, peak_gap_usd, payments_in_usd, payments_out_usd, net_settled_usd, updated_at) VALUES " + ",".join(rows[chunk:chunk + 100]))


def main():
    print("Creating Phase 1 banking-book tables …")
    for ddl in DDLS:
        exec_sql(ddl)
    print(f"  {len(DDLS)} tables created.")
    print("Seeding IRRBB …")
    seed_irrbb_scenarios()
    seed_irrbb_eve()
    seed_irrbb_nii()
    seed_repricing_gap()
    seed_nmd()
    print("Seeding liquidity (252 days × bank + funding + ladder + 720 intraday obs) …")
    seed_liquidity_daily()
    seed_funding_sources()
    seed_cashflow_ladder()
    seed_intraday()
    print("Phase 1 banking-book seed complete.")


if __name__ == "__main__":
    main()
