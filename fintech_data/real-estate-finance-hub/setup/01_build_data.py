"""Build the finance-hub catalog for the Finance Intelligence Hub.

PORTABLE build — this version deploys into ANY workspace with no dependency on
the source workspace or any pre-existing catalog.

Strategy
--------
The realistic, prod-modeled synthetic data is a property GL star schema shipped
with this bundle as parquet in `setup/seed_data/` (ft_gl_detail + dim_property +
dim_geography + account_hierarchy). We:
  1. Create catalog + schema using the target metastore's DEFAULT managed
     storage (no hardcoded cloud path).
  2. Stage the bundled parquet into a Volume and load the star schema from it
     (source of truth for Genie + the app).
  3. Derive the flatter app tables the spec expects (monthly_financials,
     revenue/expense_transactions, property_master, rent_rolls, occupancy_daily,
     base_financial_model, forecast_accuracy_log) from real GL data.
  4. Seed the agent + scenario output tables with realistic demo rows.

Env-overridable so the SAME script runs against any workspace:
    CATALOG ← RFH_CATALOG (default real_estate_finance_hub) · SCHEMA ← RFH_SCHEMA (default finance)

Idempotent: safe to re-run.
"""
import argparse
import os
import sys
from pathlib import Path


def _resolve_config():
    """Resolve catalog/schema/warehouse from CLI args (job) → env → defaults, and
    push them into os.environ so conn.py and the app see the same values."""
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("--catalog")
    ap.add_argument("--schema")
    ap.add_argument("--warehouse-id")
    args, _ = ap.parse_known_args()
    catalog = args.catalog or os.environ.get("RFH_CATALOG", "real_estate_finance_hub")
    schema = args.schema or os.environ.get("RFH_SCHEMA", "finance")
    warehouse = args.warehouse_id or os.environ.get("RFH_WAREHOUSE_ID", "")
    os.environ["RFH_CATALOG"] = catalog
    os.environ["RFH_SCHEMA"] = schema
    if warehouse:
        os.environ["RFH_WAREHOUSE_ID"] = warehouse
    return catalog, schema


CATALOG, SCHEMA = _resolve_config()


def _script_dir():
    """Locate this script's directory in both a normal run and a Databricks
    spark_python_task (which execs the file, so __file__ is undefined)."""
    try:
        return Path(__file__).resolve().parent
    except NameError:
        pass
    import inspect
    for fr in inspect.stack():
        if fr.filename.endswith("01_build_data.py"):
            return Path(fr.filename).resolve().parent
    return Path(os.getcwd())


SCRIPT_DIR = _script_dir()

# Ensure this script's own dir is importable (spark_python_task runs with a CWD
# that doesn't include it, so a bare `import conn` would fail).
sys.path.insert(0, str(SCRIPT_DIR))

# Import AFTER _resolve_config so conn.py picks up RFH_WAREHOUSE_ID from env.
from conn import get_connection, get_workspace_client  # noqa: E402

CAT = CATALOG
SCH = f"{CATALOG}.{SCHEMA}"

# Bundled star-schema seeds (shipped in the DAB — see setup/seed_data/README.md).
SEED_DIR = SCRIPT_DIR / "seed_data"
SEED_TABLES = ["ft_gl_detail", "dim_property", "dim_geography", "account_hierarchy"]
STAGE_VOLUME = "seed"                                    # staging Volume for the parquet
STAGE_PATH = f"/Volumes/{CATALOG}/{SCHEMA}/{STAGE_VOLUME}"

STEPS = []


def step(label, sql):
    STEPS.append((label, sql))


def stage_seed_parquet():
    """Upload the bundled parquet into the staging Volume via the Files API.

    Works from a local machine (CLI profile) or inside a Databricks job (ambient
    auth). Requires catalog + schema + volume to already exist."""
    w = get_workspace_client()
    for t in SEED_TABLES:
        local = SEED_DIR / f"{t}.parquet"
        if not local.exists():
            raise FileNotFoundError(f"missing bundled seed: {local}")
        remote = f"{STAGE_PATH}/{t}.parquet"
        print(f"  • upload {t}.parquet → {remote}")
        with open(local, "rb") as fh:
            w.files.upload(remote, fh, overwrite=True)


# ── 1. Catalog + schema + staging volume ───────────────────────────────────
# NOTE: no MANAGED LOCATION clause — the catalog uses the TARGET metastore's
# default managed storage. This is the change that makes the bundle deploy
# cleanly into any workspace (the old hardcoded abfss:// path only existed in
# the source workspace's metastore).
#
# Marked soft: creating a catalog needs CREATE CATALOG on the metastore, which
# not every user has. If the catalog already exists (common — you point at an
# existing catalog and just add a schema), a PERMISSION_DENIED here is harmless
# and we continue to the schema/volume steps.
step("create catalog:soft", f"CREATE CATALOG IF NOT EXISTS {CAT} COMMENT 'Finance Intelligence Hub demo'")
step("create schema", f"CREATE SCHEMA IF NOT EXISTS {SCH} COMMENT 'expense/revenue/forecast intelligence tables'")
step("create stage volume", f"CREATE VOLUME IF NOT EXISTS {SCH}.{STAGE_VOLUME} COMMENT 'staging for bundled seed parquet'")

# ── 2. Load GL star schema from the bundled parquet (source of truth) ──────
# The parquet upload happens in stage_seed_parquet(), sequenced in main() right
# after the catalog/schema/volume exist; these steps then load it into Delta.
for t in SEED_TABLES:
    step(f"load {t}", f"CREATE OR REPLACE TABLE {SCH}.{t} AS "
                       f"SELECT * FROM parquet.`{STAGE_PATH}/{t}.parquet`")

# ── 3. Derived app tables from real GL data ────────────────────────────────
step("property_master", f"""
CREATE OR REPLACE TABLE {SCH}.property_master AS
SELECT
  p.property_number                              AS property_id,
  concat(p.address, ', ', p.city, ', ', p.state) AS address,
  g.market_name                                  AS market,
  p.state                                        AS state,
  p.square_feet                                  AS sq_ft,
  p.bedrooms                                     AS bedrooms,
  CAST(p.year_built AS INT)                      AS year_built,
  'Single-family rental'                         AS property_type,
  date_add(DATE'2014-01-01', CAST(rand()*3600 AS INT)) AS acquisition_date,
  round(p.current_market_rent_amt * (150 + rand()*60), 0) AS acquisition_price,
  p.current_market_rent_amt                      AS current_rent,
  rand() < 0.952                                 AS is_occupied,
  current_timestamp()                            AS last_updated
FROM {SCH}.dim_property p
JOIN {SCH}.dim_geography g ON p.current_geo_key = g.geo_key
""")

step("revenue_transactions", f"""
CREATE OR REPLACE TABLE {SCH}.revenue_transactions AS
SELECT
  concat(f.gl_control_nbr, '-', CAST(f.gl_detail_id AS STRING)) AS id,
  CAST(f.gl_post_dt AS DATE)                AS date,
  f.gl_net_amt                              AS amount,
  a.Revenue_Category                        AS category,
  g.market_name                             AS market,
  f.property_cd                             AS property_id,
  concat('Q', CAST(quarter(f.gl_post_dt) AS STRING)) AS quarter,
  f.gl_post_year_nbr                        AS year
FROM {SCH}.ft_gl_detail f
JOIN {SCH}.account_hierarchy a ON f.gl_account_cd = a.source_account
JOIN {SCH}.dim_geography g ON f.geo_key = g.geo_key
WHERE a.Ledger_Account_Type = 'Revenue'
""")

step("expense_transactions", f"""
CREATE OR REPLACE TABLE {SCH}.expense_transactions AS
SELECT
  concat(f.gl_control_nbr, '-', CAST(f.gl_detail_id AS STRING)) AS id,
  CAST(f.gl_post_dt AS DATE)                AS date,
  ABS(f.gl_net_amt)                         AS amount,
  a.Spend_Category                          AS category,
  g.market_name                             AS market,
  f.property_cd                             AS property_id,
  concat(g.market_name, ' — ',
         element_at(array('ProCare','HomeServ','BlueSky Maint','MetroFix',
                          'Sunbelt Vendors','GreenLeaf','RapidRepair','CoreOps'),
                    CAST(rand()*8 AS INT) + 1)) AS vendor,
  concat('Q', CAST(quarter(f.gl_post_dt) AS STRING)) AS quarter,
  f.gl_post_year_nbr                        AS year,
  round(ABS(f.gl_net_amt) * (0.95 + rand()*0.16), 2) AS budget
FROM {SCH}.ft_gl_detail f
JOIN {SCH}.account_hierarchy a ON f.gl_account_cd = a.source_account
JOIN {SCH}.dim_geography g ON f.geo_key = g.geo_key
WHERE a.Ledger_Account_Type = 'Expense'
""")

step("monthly_financials", f"""
CREATE OR REPLACE TABLE {SCH}.monthly_financials AS
WITH base AS (
  SELECT
    date_format(f.gl_post_dt,'yyyy-MM') AS month,
    g.market_name                       AS market,
    f.gl_post_year_nbr                  AS year,
    SUM(CASE WHEN a.Ledger_Account_Type='Revenue' THEN f.gl_net_amt ELSE 0 END)  AS revenue,
    SUM(CASE WHEN a.Ledger_Account_Type='Expense' THEN ABS(f.gl_net_amt) ELSE 0 END) AS expenses
  FROM {SCH}.ft_gl_detail f
  JOIN {SCH}.account_hierarchy a ON f.gl_account_cd = a.source_account
  JOIN {SCH}.dim_geography g ON f.geo_key = g.geo_key
  GROUP BY 1,2,3
)
SELECT
  month, market, year,
  round(revenue,2)   AS revenue,
  round(expenses,2)  AS expenses,
  round(revenue-expenses,2) AS noi,
  round((revenue-expenses)/NULLIF(revenue,0)*100,1) AS noi_margin_pct,
  round(94 + rand()*2.4,1) AS occupancy_pct,
  month >= '2026-02'  AS is_forecast
FROM base
""")

step("rent_rolls", f"""
CREATE OR REPLACE TABLE {SCH}.rent_rolls AS
SELECT
  p.property_number AS property_id,
  concat('TEN-', LPAD(CAST(p.property_key AS STRING),6,'0')) AS tenant_id,
  date_add(DATE'2024-06-01', CAST(rand()*300 AS INT))  AS lease_start,
  date_add(DATE'2025-09-01', CAST(rand()*360 AS INT))  AS lease_end,
  p.current_market_rent_amt AS monthly_rent,
  g.market_name AS market,
  CASE WHEN rand() < 0.952 THEN 'Active' ELSE 'Vacant' END AS status,
  round(0.58 + rand()*0.40, 2) AS renewal_probability
FROM {SCH}.dim_property p
JOIN {SCH}.dim_geography g ON p.current_geo_key = g.geo_key
""")

step("occupancy_daily", f"""
CREATE OR REPLACE TABLE {SCH}.occupancy_daily AS
SELECT date, market, total_units, occupied_units,
       round(occupied_units/total_units*100, 1) AS occupancy_pct
FROM (
  SELECT d AS date, g.market_name AS market,
         5200 AS total_units,
         CAST(5200 * (0.93 + rand()*0.045) AS INT) AS occupied_units
  FROM (SELECT explode(sequence(date_add(current_date(),-89), current_date(), interval 1 day)) AS d) t
  CROSS JOIN {SCH}.dim_geography g
)
""")

step("base_financial_model", f"""
CREATE OR REPLACE TABLE {SCH}.base_financial_model AS
SELECT
  'base-fy2026' AS model_id, current_timestamp() AS created_at, 'system' AS created_by,
  46.5 AS base_revenue, 35.1 AS base_expenses, 11.4 AS base_noi,
  '{{"occupancy_pct":95.2,"properties":61000,"markets":12,"cap_rate_hurdle":5.5,"noi_margin_pct":24.5,"capex_per_unit":4200,"period":"quarterly","unit":"USD millions"}}' AS assumptions_json,
  true AS is_active
""")

# ── 4. Agent + scenario output tables (explicit schema + seeds) ────────────
step("forecast_accuracy_log", f"""
CREATE OR REPLACE TABLE {SCH}.forecast_accuracy_log (
  id STRING, quarter STRING, category STRING,
  forecast_amount DOUBLE, actual_amount DOUBLE,
  accuracy_pct DOUBLE, variance_pct DOUBLE)
""")
step("seed forecast_accuracy_log", f"""
INSERT OVERWRITE {SCH}.forecast_accuracy_log VALUES
 ('fa1','Q1 2026','Rental Revenue',46.2,46.5,99.4,0.6),
 ('fa2','Q1 2026','Property Taxes',8.1,8.4,96.4,3.7),
 ('fa3','Q1 2026','R&M',6.3,6.9,91.3,9.5),
 ('fa4','Q1 2026','Insurance',3.2,3.1,96.9,-3.1),
 ('fa5','Q1 2026','G&A',4.1,4.0,97.6,-2.4),
 ('fa6','Q4 2025','Rental Revenue',45.1,45.4,99.3,0.7),
 ('fa7','Q4 2025','R&M',6.0,6.4,93.3,6.7),
 ('fa8','Q4 2025','Property Taxes',8.0,8.1,98.8,1.3)
""")

step("base_scenario_projections", f"""
CREATE OR REPLACE TABLE {SCH}.scenario_projections (
  scenario_id STRING, created_at TIMESTAMP, levers_json STRING,
  projected_revenue DOUBLE, projected_expenses DOUBLE,
  net_income_delta DOUBLE, noi_margin_pct DOUBLE,
  confidence_pct DOUBLE, monte_carlo_p10 DOUBLE,
  monte_carlo_p50 DOUBLE, monte_carlo_p90 DOUBLE, narrative STRING)
""")
step("seed scenario_projections", f"""
INSERT OVERWRITE {SCH}.scenario_projections VALUES
 ('sp-base', current_timestamp(),
  '{{"annual_growth_rate":12,"occupancy_change":0,"rent_escalation":3,"maintenance_cost_change":5,"ga_efficiency":0,"capex_per_property":0}}',
  52.1, 36.5, 4.2, 29.9, 91, 2.6, 4.2, 5.9,
  'Base case lifts projected net income by $4.2M on 12% growth and 3% rent escalation, holding occupancy flat at 95.2%.')
""")

step("saved_scenarios", f"""
CREATE OR REPLACE TABLE {SCH}.saved_scenarios (
  scenario_id STRING, name STRING, description STRING,
  category STRING, created_by STRING, created_at TIMESTAMP,
  levers_json STRING, projections_json STRING,
  tags_array STRING, visibility STRING)
""")
step("seed saved_scenarios", f"""
INSERT OVERWRITE {SCH}.saved_scenarios VALUES
 ('sc-base','Base case','Consensus plan: 12% growth, flat occupancy, +3% rent escalation, +5% maintenance.','baseline','jordan.avery@vantage.example.com',current_timestamp(),
  '{{"annual_growth_rate":12,"occupancy_change":0,"rent_escalation":3,"maintenance_cost_change":5,"ga_efficiency":0,"capex_per_property":0}}',
  '{{"projected_revenue":52.1,"projected_expenses":36.5,"net_income_delta":4.2,"noi_margin_pct":29.9}}','base,consensus','shared'),
 ('sc-growth','Aggressive growth','Push growth to 16% with +2pp occupancy and +6% rent escalation; absorb higher CapEx.','growth','jordan.avery@vantage.example.com',current_timestamp(),
  '{{"annual_growth_rate":16,"occupancy_change":2,"rent_escalation":6,"maintenance_cost_change":8,"ga_efficiency":0,"capex_per_property":10}}',
  '{{"projected_revenue":56.8,"projected_expenses":38.1,"net_income_delta":8.1,"noi_margin_pct":32.9}}','growth,expansion','shared'),
 ('sc-cost','Cost reduction','Defensive plan: 6% growth, cut maintenance 10%, 15% G&A efficiency, hold rent.','efficiency','jordan.avery@vantage.example.com',current_timestamp(),
  '{{"annual_growth_rate":6,"occupancy_change":-1,"rent_escalation":0,"maintenance_cost_change":-10,"ga_efficiency":15,"capex_per_property":-15}}',
  '{{"projected_revenue":48.9,"projected_expenses":33.2,"net_income_delta":-1.4,"noi_margin_pct":32.1}}','cost,defensive','shared')
""")

step("anomaly_alerts", f"""
CREATE OR REPLACE TABLE {SCH}.anomaly_alerts (
  alert_id STRING, detected_at TIMESTAMP, market STRING,
  category STRING, transaction_id STRING, amount DOUBLE,
  zscore DOUBLE, isolation_score DOUBLE, status STRING,
  resolved_at TIMESTAMP, resolution_note STRING)
""")
step("seed anomaly_alerts", f"""
INSERT OVERWRITE {SCH}.anomaly_alerts VALUES
 ('an-1', current_timestamp()-INTERVAL 2 HOURS,'Atlanta','R&M','TX-04', 184230.0, 3.8, 0.71,'open', NULL, NULL),
 ('an-2', current_timestamp()-INTERVAL 5 HOURS,'Phoenix','Turnover','TX-118', 92140.0, 2.9, 0.63,'open', NULL, NULL),
 ('an-3', current_timestamp()-INTERVAL 1 DAY,'Tampa','Utilities','TX-233', 41880.0, 2.6, 0.55,'investigating', NULL, NULL),
 ('an-4', current_timestamp()-INTERVAL 2 DAY,'Dallas','Insurance','TX-301', 28760.0, 2.1, 0.41,'auto-resolved', current_timestamp()-INTERVAL 2 DAY, 'Below escalation threshold; seasonal premium true-up.'),
 ('an-5', current_timestamp()-INTERVAL 3 DAY,'Nashville','Landscaping','TX-355', 15320.0, 1.9, 0.33,'auto-resolved', current_timestamp()-INTERVAL 3 DAY, 'Within historical range for spring grounds work.')
""")

step("budget_variance_log", f"""
CREATE OR REPLACE TABLE {SCH}.budget_variance_log (
  id STRING, logged_at TIMESTAMP, market STRING, category STRING,
  budget_amount DOUBLE, actual_amount DOUBLE, variance_pct DOUBLE,
  run_rate_projection DOUBLE, alert_sent BOOLEAN)
""")
step("seed budget_variance_log", f"""
INSERT OVERWRITE {SCH}.budget_variance_log VALUES
 ('bv-1', current_timestamp()-INTERVAL 3 HOURS,'Atlanta','R&M', 6100000, 6954000, 14.0, 7210000, true),
 ('bv-2', current_timestamp()-INTERVAL 3 HOURS,'Phoenix','Turnover', 2400000, 2592000, 8.0, 2680000, true),
 ('bv-3', current_timestamp()-INTERVAL 3 HOURS,'Tampa','Utilities', 1800000, 1908000, 6.0, 1962000, true),
 ('bv-4', current_timestamp()-INTERVAL 3 HOURS,'Dallas','Property Taxes', 8400000, 8232000, -2.0, 8190000, false),
 ('bv-5', current_timestamp()-INTERVAL 3 HOURS,'Charlotte','G&A', 3200000, 3104000, -3.0, 3080000, false)
""")

# acquisition_pipeline derived from real properties
step("acquisition_pipeline", f"""
CREATE OR REPLACE TABLE {SCH}.acquisition_pipeline AS
WITH scored AS (
  SELECT
    p.property_number AS property_id,
    concat(p.address,', ',p.city,', ',p.state) AS address,
    g.market_name AS market,
    round(p.current_market_rent_amt*(150+rand()*70),0) AS list_price,
    round(p.current_market_rent_amt*(0.98+rand()*0.10),0) AS estimated_rent
  FROM {SCH}.dim_property p
  JOIN {SCH}.dim_geography g ON p.current_geo_key = g.geo_key
),
capped AS (
  SELECT *,
    round(estimated_rent*12*0.62/list_price*100, 2) AS cap_rate,
    round(estimated_rent*12*0.62/list_price*100 - 1.1, 2) AS noi_yield
  FROM scored
)
SELECT property_id, address, market, list_price, estimated_rent, cap_rate, noi_yield,
       CAST(row_number() OVER (ORDER BY cap_rate DESC) AS INT) AS rank,
       CAST(NULL AS STRING) AS underwriting_summary,
       current_timestamp() AS screened_at,
       'screened' AS status
FROM capped QUALIFY rank <= 20
""")

step("ir_packages", f"""
CREATE OR REPLACE TABLE {SCH}.ir_packages (
  package_id STRING, quarter STRING, created_at TIMESTAMP,
  approved_by STRING, approved_at TIMESTAMP, pdf_path STRING,
  published_to_ir_portal BOOLEAN, analyst_email_sent BOOLEAN,
  sec_filing_ready BOOLEAN)
""")
step("seed ir_packages", f"""
INSERT OVERWRITE {SCH}.ir_packages VALUES
 ('ir-q4-2025','Q4 2025', timestamp'2026-01-30 09:00:00','cfo@vantage.example.com', timestamp'2026-02-02 14:00:00','/Volumes/real_estate_finance_hub/finance/ir/q4_2025_supplemental.pdf', true, true, true),
 ('ir-q1-2026','Q1 2026', current_timestamp(), NULL, NULL, NULL, false, false, false)
""")

step("narrative_log", f"""
CREATE OR REPLACE TABLE {SCH}.narrative_log (
  narrative_id STRING, created_at TIMESTAMP, period STRING,
  narrative_text STRING, top_variances_json STRING,
  distributed_to_json STRING)
""")
step("seed narrative_log", f"""
INSERT OVERWRITE {SCH}.narrative_log VALUES
 ('nl-1', timestamp'2026-01-05 08:00:00','Q4 2025',
  'Same-store revenue grew 4.6% year over year as renewal spreads held above 5% and occupancy stayed firm at 95.4%. Operating expenses rose 3.1%, led by R&M and insurance, holding NOI margin at 60.2% on a same-store basis. We enter 2026 with pricing power intact and turnover trending below plan.',
  '[{{"metric":"same_store_revenue","delta_pct":4.6}},{{"metric":"rm_expense","delta_pct":6.7}},{{"metric":"occupancy","delta_pp":0.2}}]',
  '["cfo@vantage.example.com","ir@vantage.example.com","finance-leadership@vantage.example.com"]'),
 ('nl-2', timestamp'2025-10-06 08:00:00','Q3 2025',
  'Portfolio NOI advanced on disciplined cost control as G&A efficiency initiatives offset wage inflation. Bad debt normalized toward pre-cycle levels and new-lease rate growth reaccelerated in Sun Belt markets.',
  '[{{"metric":"noi","delta_pct":3.8}},{{"metric":"bad_debt","delta_pct":-12.0}}]',
  '["cfo@vantage.example.com","ir@vantage.example.com"]')
""")

step("agent_run_history", f"""
CREATE OR REPLACE TABLE {SCH}.agent_run_history (
  run_id STRING, agent_id STRING, started_at TIMESTAMP,
  completed_at TIMESTAMP, status STRING, steps_json STRING,
  triggered_by STRING, error_message STRING)
""")
step("seed agent_run_history", f"""
INSERT OVERWRITE {SCH}.agent_run_history VALUES
 ('run-1001','property_data_sync', current_timestamp()-INTERVAL 8 HOURS, current_timestamp()-INTERVAL 8 HOURS + INTERVAL 14 MINUTES,'success','[{{"id":"sync_erp","status":"done"}},{{"id":"sync_rentroll","status":"done"}},{{"id":"reconcile_ledger","status":"done"}},{{"id":"refresh_caches","status":"done"}}]','schedule', NULL),
 ('run-1002','budget_watchdog', current_timestamp()-INTERVAL 3 HOURS, current_timestamp()-INTERVAL 3 HOURS + INTERVAL 4 MINUTES,'alert','[{{"id":"pull_actuals","status":"done"}},{{"id":"burn_rate","status":"done"}},{{"id":"flag_breaches","status":"alert"}},{{"id":"reallocation_memo","status":"done"}}]','schedule', NULL),
 ('run-1003','anomaly_detector', current_timestamp()-INTERVAL 2 HOURS, current_timestamp()-INTERVAL 2 HOURS + INTERVAL 1 MINUTES,'alert','[{{"id":"stream_feed","status":"done"}},{{"id":"zscore","status":"done"}},{{"id":"isolation_forest","status":"alert"}},{{"id":"triage","status":"active"}}]','streaming', NULL),
 ('run-1004','acquisition_screener', current_timestamp()-INTERVAL 2 DAY, current_timestamp()-INTERVAL 2 DAY + INTERVAL 9 MINUTES,'success','[{{"id":"pull_mls","status":"done"}},{{"id":"score_cap_rate","status":"done"}},{{"id":"rank_candidates","status":"done"}},{{"id":"generate_summaries","status":"done"}}]','schedule', NULL),
 ('run-1005','report_narrator', current_timestamp()-INTERVAL 1 DAY, current_timestamp()-INTERVAL 1 DAY + INTERVAL 3 MINUTES,'success','[{{"id":"gather_kpis","status":"done"}},{{"id":"identify_variances","status":"done"}},{{"id":"draft_narrative","status":"done"}},{{"id":"distribute","status":"done"}}]','manual', NULL),
 ('run-1006','investor_reporting_agent', timestamp'2026-01-30 09:00:00', timestamp'2026-02-02 15:10:00','success','[{{"id":"pull_financials","status":"done"}},{{"id":"cfo_review","status":"done"}},{{"id":"assemble_package","status":"done"}},{{"id":"audit_log","status":"done"}}]','schedule', NULL)
""")

step("audit_trail", f"""
CREATE OR REPLACE TABLE {SCH}.audit_trail (
  event_id STRING, timestamp TIMESTAMP, user STRING,
  action STRING, entity_type STRING, entity_id STRING,
  before_json STRING, after_json STRING, agent_run_id STRING)
""")
step("seed audit_trail", f"""
INSERT OVERWRITE {SCH}.audit_trail VALUES
 ('ev-1', current_timestamp()-INTERVAL 3 HOURS,'system','agent_run','agent','budget_watchdog', NULL, '{{"status":"alert","breaches":3}}','run-1002'),
 ('ev-2', timestamp'2026-02-02 14:00:00','cfo@vantage.example.com','approve','ir_package','ir-q4-2025','{{"approved":false}}','{{"approved":true}}','run-1006'),
 ('ev-3', current_timestamp()-INTERVAL 1 DAY,'jordan.avery@vantage.example.com','save_scenario','scenario','sc-growth', NULL, '{{"name":"Aggressive growth"}}', NULL)
""")

step("qa_prep_log", f"""
CREATE OR REPLACE TABLE {SCH}.qa_prep_log (
  qa_id STRING, quarter STRING, topic STRING,
  question STRING, draft_answer STRING)
""")
step("seed qa_prep_log", f"""
INSERT OVERWRITE {SCH}.qa_prep_log VALUES
 ('qa-1','Q4 2025','same_store_growth','What is driving same-store revenue growth and is it sustainable into 2026?','Renewal spreads above 5% and stable occupancy near 95% underpin growth; we expect mid-single-digit same-store revenue growth to continue.'),
 ('qa-2','Q4 2025','expense_inflation','How are you managing R&M and insurance inflation?','Shared-services scale and vendor consolidation are offsetting unit-cost inflation; insurance renewed at a low-single-digit increase.'),
 ('qa-3','Q4 2025','capital_allocation','How are you balancing acquisitions versus buybacks at current cap rates?','We remain disciplined to a 5.5% cap-rate hurdle and will flex between acquisitions, development, and buybacks based on relative value.')
""")

step("ir_distribution_list", f"""
CREATE OR REPLACE TABLE {SCH}.ir_distribution_list (
  analyst_name STRING, firm STRING, email STRING, coverage STRING)
""")
step("seed ir_distribution_list", f"""
INSERT OVERWRITE {SCH}.ir_distribution_list VALUES
 ('J. Morgan','Evergreen Research','jmorgan@evergreen.com','SFR REITs'),
 ('S. Patel','Northgate Capital','spatel@northgate.com','Residential REITs'),
 ('R. Chen','Beacon Securities','rchen@beacon.com','REITs')
""")


def main():
    conn = get_connection()
    cur = conn.cursor()
    failures = []
    try:
        for label, sql in STEPS:
            soft = label.endswith(":soft")
            disp = label[:-5] if soft else label
            try:
                print(f"  • {disp}")
                cur.execute(sql)
            except Exception as e:  # noqa
                if soft:
                    print(f"    ~ skipped ({disp}): {str(e)[:120]}")
                else:
                    print(f"    !! FAILED: {disp}: {e}")
                    failures.append((disp, str(e)))
                label = disp  # so the create-stage-volume hook below still matches
            # Once the staging Volume exists, upload the bundled parquet into it
            # so the subsequent "load <table>" steps can read it.
            if label == "create stage volume":
                try:
                    stage_seed_parquet()
                except Exception as e:  # noqa
                    print(f"    !! FAILED: stage seed parquet: {e}")
                    failures.append(("stage seed parquet", str(e)))
    finally:
        cur.close()
        conn.close()
    print("\nDONE." if not failures else f"\nDONE with {len(failures)} failures.")
    if failures:
        for l, e in failures:
            print(f"  FAIL {l}: {e[:200]}")
        sys.exit(1)


if __name__ == "__main__":
    main()
