#!/usr/bin/env python3
"""Create + seed the Genie-facing typed tables so Genie answers align with the
dashboard tiles. Config + auth come from setup/common.py (env-overridable:
DATABRICKS_CONFIG_PROFILE / DATABRICKS_WAREHOUSE_ID / TREASURY_CATALOG /
TREASURY_SCHEMA); values derive from the checked-in section snapshot."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from setup.common import sql, catalog, schema  # noqa: E402
from backend_mock import MockBackend  # noqa: E402

CAT, SCH = catalog(), schema()


def run(stmt):
    sql(stmt)

def q(s):  # escape single quotes for SQL string literals
    return s.replace("'", "''")

d = MockBackend().get_dashboard_data()
FQ = f"{CAT}.{SCH}"

# 1. headline snapshot — a floating VIEW so as_of_date always reads as today.
# Values are the canonical story set (must match the dashboard tiles).
for stmt in (f"DROP VIEW IF EXISTS {FQ}.reg_capital_metrics",
             f"DROP TABLE IF EXISTS {FQ}.reg_capital_metrics"):
    try:
        run(stmt)
    except RuntimeError:
        pass  # whichever form it isn't currently in
run(f"""CREATE VIEW {FQ}.reg_capital_metrics
COMMENT 'Current treasury liquidity & capital headline metrics (~$70B bank); as_of_date always reads as today'
AS SELECT current_date() AS as_of_date, 130.9 AS lcr_pct, 114.5 AS nsfr_pct, 13.9 AS cet1_ratio_pct,
  15.2 AS tier1_ratio_pct, 17.0 AS total_capital_ratio_pct, 10.8 AS leverage_ratio_pct,
  71.0 AS rwa_density_pct, 40.6 AS uninsured_deposit_pct, 13.8 AS hqla_b,
  62.5 AS total_deposits_b, 69.5 AS total_assets_b, 3.27 AS nim_pct, 2.06 AS nii_12m_b,
  3.20 AS fed_balance_b, 6.5 AS cash_total_b""")

# 2. loan portfolio ---------------------------------------------------------
run(f"DROP TABLE IF EXISTS {FQ}.loan_portfolio")
run(f"""CREATE TABLE {FQ}.loan_portfolio (
  loan_type STRING, balance_b DOUBLE, pct_floating DOUBLE, yield_pct DOUBLE, risk_weight_pct DOUBLE
) COMMENT 'Loan portfolio by type with floating share, yield and risk weight'""")
vals = ",".join(f"('{q(r['type'])}',{r['balance_b']},{r['pct_float']},{r['yield_pct']},{r['rw_pct']})" for r in d["alm"]["loan_portfolio"])
run(f"INSERT INTO {FQ}.loan_portfolio VALUES {vals}")

# 3. RWA by type ------------------------------------------------------------
run(f"DROP TABLE IF EXISTS {FQ}.rwa_by_type")
run(f"CREATE TABLE {FQ}.rwa_by_type (risk_type STRING, rwa_b DOUBLE) COMMENT 'Risk-weighted assets by risk type'")
vals = ",".join(f"('{q(r['type'])}',{r['value_b']})" for r in d["capital"]["rwa_by_type"])
run(f"INSERT INTO {FQ}.rwa_by_type VALUES {vals}")

# 4. CCAR projection (unpivoted) -------------------------------------------
run(f"DROP TABLE IF EXISTS {FQ}.ccar_projection")
run(f"""CREATE TABLE {FQ}.ccar_projection (quarter STRING, scenario STRING, cet1_pct DOUBLE)
  COMMENT 'Nine-quarter CET1 projection by supervisory scenario (CCAR/DFAST)'""")
proj = d["capital"]["ccar_projection"]; rows = []
for scen_key, scen_label in [("baseline","Baseline"),("adverse","Adverse"),("severely_adverse","Severely Adverse")]:
    for i, qtr in enumerate(proj["labels"]):
        rows.append(f"('{qtr}','{scen_label}',{proj[scen_key][i]})")
run(f"INSERT INTO {FQ}.ccar_projection VALUES {','.join(rows)}")

# 5. ALCO limits ------------------------------------------------------------
run(f"DROP TABLE IF EXISTS {FQ}.alco_limits")
run(f"""CREATE TABLE {FQ}.alco_limits (
  limit_name STRING, limit_type STRING, threshold STRING, current_value STRING,
  utilization_pct DOUBLE, status STRING, owner STRING
) COMMENT 'ALCO limit utilization with RAG status and owner'""")
vals = ",".join(f"('{q(r['limit'])}','{q(r['type'])}','{q(r['threshold'])}','{q(r['current'])}',{r['utilization']},'{q(r['status'])}','{q(r['owner'])}')" for r in d["alco"]["limits"])
run(f"INSERT INTO {FQ}.alco_limits VALUES {vals}")

# 6. funding mix ------------------------------------------------------------
run(f"DROP TABLE IF EXISTS {FQ}.funding_mix")
run(f"CREATE TABLE {FQ}.funding_mix (funding_source STRING, balance_b DOUBLE, rate_pct DOUBLE) COMMENT 'Funding sources with balance and rate'")
vals = ",".join(f"('{q(r['type'])}',{r['balance_b']},{r['rate_pct']})" for r in d["liquidity"]["funding_mix"])
run(f"INSERT INTO {FQ}.funding_mix VALUES {vals}")

# 7. NII sensitivity --------------------------------------------------------
run(f"DROP TABLE IF EXISTS {FQ}.nii_sensitivity")
run(f"CREATE TABLE {FQ}.nii_sensitivity (rate_shock STRING, nii_change_b DOUBLE) COMMENT '12-month NII sensitivity by parallel rate shock'")
vals = ",".join(f"('{q(r['shock'])}',{r['value_b']})" for r in d["alm"]["nii_by_shock"])
run(f"INSERT INTO {FQ}.nii_sensitivity VALUES {vals}")

# 8. deposit stability ------------------------------------------------------
run(f"DROP TABLE IF EXISTS {FQ}.deposit_stability")
run(f"CREATE TABLE {FQ}.deposit_stability (metric STRING, pct DOUBLE) COMMENT 'Deposit stability breakdown (insured/uninsured/operational/core/concentration)'")
vals = ",".join(f"('{q(r['label'])}',{r['pct']})" for r in d["liquidity"]["deposit_stability"])
run(f"INSERT INTO {FQ}.deposit_stability VALUES {vals}")

# 9. top-20 depositor relationships ----------------------------------------
# Literal data (not derived from the sections): the three overpriced, rotating-out
# names must match the alert rail and the ALCO retention-pricing decision.
run(f"DROP TABLE IF EXISTS {FQ}.top_depositors")
run(f"""CREATE TABLE {FQ}.top_depositors (
  depositor_rank INT COMMENT 'Rank by balance within the top-20 institutional relationships',
  relationship STRING COMMENT 'Institutional depositor relationship name',
  segment STRING,
  product STRING COMMENT 'Operating DDA / Institutional MMDA / Sweep / Collateralized DDA',
  balance_m DOUBLE COMMENT 'Current balance, $ millions',
  rate_paid_pct DOUBLE COMMENT 'Rate paid to the relationship (%)',
  market_benchmark_pct DOUBLE COMMENT 'Market benchmark rate for the same product (%)',
  spread_vs_market_bps DOUBLE COMMENT 'rate_paid minus benchmark, in bps; > 0 = overpriced vs market',
  wow_change_m DOUBLE COMMENT 'Week-over-week balance change, $M; negative = outflow',
  is_operational BOOLEAN,
  status STRING COMMENT 'stable | rotating out'
) COMMENT 'Top-20 institutional depositor relationships (~1% of total deposits) with paid rate vs market benchmark - basis for the ALCO retention-pricing decision'""")
run(f"""INSERT INTO {FQ}.top_depositors VALUES
(1,'Ironbridge Manufacturing Group','Manufacturing','Operating DDA',68.0,1.85,2.60,-75,0.4,true,'stable'),
(2,'Meridian Health Systems','Healthcare','Institutional MMDA',52.0,4.95,4.30,65,-12.0,false,'rotating out'),
(3,'Lakeshore University','Higher education','Operating DDA',47.0,2.10,2.60,-50,0.2,true,'stable'),
(4,'Summit Ridge Insurance','Insurance','Institutional MMDA',43.0,4.25,4.30,-5,-0.5,false,'stable'),
(5,'City of Fairview','Public funds','Collateralized DDA',40.0,2.60,2.60,0,0.1,true,'stable'),
(6,'Cascade Freight & Logistics','Transportation','Institutional MMDA',38.0,4.82,4.30,52,-8.5,false,'rotating out'),
(7,'Bluestem Grocers','Retail','Operating DDA',35.0,1.60,2.60,-100,0.3,true,'stable'),
(8,'Northgate Technologies','Technology','Sweep',33.0,4.10,4.20,-10,-1.2,false,'stable'),
(9,'Ridgeline Energy Partners','Energy','Operating DDA',31.0,2.25,2.60,-35,0.6,true,'stable'),
(10,'Beacon Senior Living','Healthcare','Operating DDA',29.0,1.95,2.60,-65,0.0,true,'stable'),
(11,'Harbor Point Capital','Real estate','Institutional MMDA',27.0,4.78,4.30,48,-6.0,false,'rotating out'),
(12,'Stonebrook Hospitality','Hospitality','Operating DDA',26.0,2.05,2.60,-55,0.2,true,'stable'),
(13,'Palmetto Auto Group','Auto dealers','Operating DDA',25.0,1.75,2.60,-85,0.1,true,'stable'),
(14,'Cedarline Distributors','Wholesale distribution','Operating DDA',24.0,1.90,2.60,-70,-0.3,true,'stable'),
(15,'Foxglove Pharmaceuticals','Healthcare','Sweep',22.0,4.05,4.20,-15,0.5,false,'stable'),
(16,'Atlas Building Products','Construction','Operating DDA',21.0,1.80,2.60,-80,0.2,true,'stable'),
(17,'Silver Birch REIT','Real estate','Institutional MMDA',20.0,4.30,4.30,0,-0.8,false,'stable'),
(18,'Quarry Lake Sportswear','Consumer goods','Operating DDA',17.0,1.70,2.60,-90,0.1,true,'stable'),
(19,'Juniper Media Group','Media','Sweep',15.0,3.95,4.20,-25,0.0,false,'stable'),
(20,'Elmwood Dental Partners','Healthcare','Operating DDA',12.0,1.65,2.60,-95,0.1,true,'stable')""")

# 10. story tables (dated history, settlement events, flows, hedges, decisions)
# Kept in scripts/seed_story_tables.py so they can be re-anchored to demo day
# on their own; run it here too so a full reseed reproduces the whole story.
import subprocess
subprocess.check_call([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "seed_story_tables.py")])

# verify
rows = sql(f"SELECT table_name FROM {CAT}.information_schema.tables WHERE table_schema='{SCH}' ORDER BY table_name")
print("tables:", [row[0] for row in rows])
print("DONE")
