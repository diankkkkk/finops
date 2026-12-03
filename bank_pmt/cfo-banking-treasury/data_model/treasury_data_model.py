# Databricks notebook source
# MAGIC %md
# MAGIC # CFO Treasury Command Center — Data Model
# MAGIC Functioning medallion for a ~$75B US super-regional bank (FIBO-grounded).
# MAGIC
# MAGIC **bronze** generated subledgers → **silver** facts → **gold** computed KPIs →
# MAGIC **serving** (`dashboard_sections` JSON the app reads).  Re-runnable via Job.
# MAGIC All objects live in `treasury_catalog.treasury_cc`.

# COMMAND ----------
import json
from datetime import datetime, date

CATALOG = "bank_pmt"
SCHEMA = "cfo_banking_treasury"
FQ = f"{CATALOG}.{SCHEMA}"
SEED = 42

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {FQ}")
spark.sql(f"USE {FQ}")

# COMMAND ----------
# MAGIC %md ## 1 — Bronze: generated source subledgers (deterministic)

# COMMAND ----------
# Deposit subledger: per-segment counts + balance means tuned to ~$60B book, ~60% insured.
# balance = base + u*span  (uniform); insured (<=$250k) driven by retail/small-biz weight.
_dep_specs = [  # segment, count, base, span
    ("Retail", 300000, 20000, 180000),
    ("Small Business", 40000, 30000, 300000),
    ("Wealth", 6000, 200000, 1300000),
    ("Institutional", 700, 3000000, 24000000),
    ("Public Fund", 150, 6000000, 28000000),
    ("Brokered", 400, 2000000, 14000000),
]
_dep_sel = []
for si, (seg, cnt, base, span) in enumerate(_dep_specs):
    prod = ("CASE WHEN r2<0.4 THEN 'MMDA' WHEN r2<0.7 THEN 'CD' ELSE 'NIB Checking' END"
            if seg in ("Institutional", "Public Fund", "Brokered")
            else "CASE WHEN r2<0.35 THEN 'NIB Checking' WHEN r2<0.7 THEN 'Savings' WHEN r2<0.9 THEN 'MMDA' ELSE 'CD' END")
    op = "true" if seg == "Retail" else "(r4 < 0.35)"
    _dep_sel.append(f"""
      SELECT concat('DEP-{si}-', lpad(cast(id as string),7,'0')) AS account_id, '{seg}' AS segment,
        prod AS product, round({base} + r3*{span}, 2) AS balance,
        {op} AS is_operational, (r4 < 0.78) AS is_core,
        round(CASE prod WHEN 'CD' THEN 3.8 + r2*0.9 WHEN 'MMDA' THEN 2.4 + r2*0.8
                        WHEN 'Savings' THEN 1.2 + r2*0.6 ELSE 0.05 END, 2) AS rate_pct
      FROM (SELECT id, r2, r3, r4, {prod} AS prod FROM (
              SELECT id,
                (pmod(hash(id, {SEED}, {si}, 2),100000)/100000.0) AS r2,
                (pmod(hash(id, {SEED}, {si}, 3),100000)/100000.0) AS r3,
                (pmod(hash(id, {SEED}, {si}, 4),100000)/100000.0) AS r4
              FROM range({cnt})))""")
spark.sql(f"CREATE OR REPLACE TABLE {FQ}.raw_deposit_account AS " + " UNION ALL ".join(_dep_sel))

# Loan subledger: per-type counts + means tuned to ~$49B.
_loan_specs = [  # type, count, base, span, float_prob, base_yield, risk_weight
    ("CRE", 1300, 2000000, 20000000, 0.45, 6.9, 100),
    ("C&I", 2500, 1000000, 8000000, 0.62, 7.1, 100),
    ("Resi mortgage", 30000, 120000, 500000, 0.22, 5.4, 50),
    ("Auto", 120000, 12000, 50000, 0.05, 7.4, 100),
    ("HELOC", 24000, 25000, 180000, 0.88, 8.2, 75),
    ("Consumer / card", 200000, 3000, 25000, 0.35, 9.5, 100),
]
_loan_sel = []
for li, (lt, cnt, base, span, fp, yld, rw) in enumerate(_loan_specs):
    _loan_sel.append(f"""
      SELECT concat('LN-{li}-', lpad(cast(id as string),7,'0')) AS loan_id, '{lt}' AS loan_type,
        round({base} + r2*{span}, 2) AS balance, (r3 < {fp}) AS is_floating,
        round({yld} + r2*0.6, 2) AS yield_pct, {rw} AS risk_weight_pct
      FROM (SELECT id,
              (pmod(hash(id, {SEED}, {li}, 12),100000)/100000.0) AS r2,
              (pmod(hash(id, {SEED}, {li}, 13),100000)/100000.0) AS r3
            FROM range({cnt}))""")
spark.sql(f"CREATE OR REPLACE TABLE {FQ}.raw_loan AS " + " UNION ALL ".join(_loan_sel))

# Securities / HQLA portfolio (~$13.5B market value)
spark.sql(f"""
CREATE OR REPLACE TABLE {FQ}.raw_security AS
SELECT concat('SEC-', lpad(cast(id as string),4,'0')) AS security_id,
  CASE WHEN a < 0.5 THEN 'UST' WHEN a < 0.75 THEN 'Agency MBS' WHEN a < 0.9 THEN 'Municipal' ELSE 'Corporate' END AS asset_class,
  CASE WHEN a < 0.5 THEN 'L1' WHEN a < 0.75 THEN 'L2A' ELSE 'L2B' END AS hqla_level,
  round(3000000 + pow(b,2) * 140000000, 2) AS market_value
FROM (SELECT id,
        (pmod(hash(id, {SEED}, 21), 100000)/100000.0) AS a,
        (pmod(hash(id, {SEED}, 22), 100000)/100000.0) AS b
      FROM range(350))
""")

# Wholesale funding lines + capital structure (balance-sheet inputs)
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.raw_funding AS
SELECT * FROM VALUES
  ('FHLB advances', 4.5, 4.65), ('Brokered deposits', 2.4, 4.85),
  ('Repo', 3.0, 4.55), ('Senior debt', 2.0, 5.10)
  AS t(funding_source, balance_b, rate_pct)""")
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.raw_capital_structure AS
SELECT * FROM VALUES (6.9, 0.6, 0.9, 3.20, 6.5) AS t(cet1_capital_b, at1_b, tier2_b, fed_balance_b, cash_total_b)""")

print("bronze rows — deposits:", spark.table(f"{FQ}.raw_deposit_account").count(),
      "loans:", spark.table(f"{FQ}.raw_loan").count(),
      "securities:", spark.table(f"{FQ}.raw_security").count())

# COMMAND ----------
# MAGIC %md ## 2 — Silver: cleansed facts

# COMMAND ----------
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.fact_deposit AS
SELECT account_id, segment, product, balance, (balance <= 250000) AS is_insured,
       is_operational, is_core, rate_pct FROM {FQ}.raw_deposit_account""")
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.fact_loan AS SELECT * FROM {FQ}.raw_loan""")
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.fact_security AS
SELECT security_id, asset_class, hqla_level, market_value,
       CASE hqla_level WHEN 'L1' THEN 1.0 WHEN 'L2A' THEN 0.85 ELSE 0.50 END AS hqla_factor
FROM {FQ}.raw_security""")

# COMMAND ----------
# MAGIC %md ## 3 — Gold: computed KPI tables (Genie-facing)

# COMMAND ----------
# deposit_stability (%)
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.deposit_stability AS
WITH d AS (SELECT balance, is_insured, is_operational, is_core FROM {FQ}.fact_deposit),
tot AS (SELECT sum(balance) t FROM d),
top20 AS (SELECT sum(balance) top FROM (SELECT balance FROM d ORDER BY balance DESC LIMIT 20))
SELECT 'Insured' AS metric, round(100*sum(CASE WHEN is_insured THEN balance END)/max(t),1) AS pct FROM d, tot
UNION ALL SELECT 'Uninsured', round(100*sum(CASE WHEN NOT is_insured THEN balance END)/max(t),1) FROM d, tot
UNION ALL SELECT 'Operational', round(100*sum(CASE WHEN is_operational THEN balance END)/max(t),1) FROM d, tot
UNION ALL SELECT 'Core (sticky)', round(100*sum(CASE WHEN is_core THEN balance END)/max(t),1) FROM d, tot
UNION ALL SELECT 'Top-20 concentration', round(100*max(top)/max(t),1) FROM d, tot, top20""")

# loan_portfolio (grouped)
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.loan_portfolio AS
SELECT loan_type,
  round(sum(balance)/1e9,2) AS balance_b,
  round(100*sum(CASE WHEN is_floating THEN balance END)/sum(balance),0) AS pct_floating,
  round(sum(yield_pct*balance)/sum(balance),1) AS yield_pct,
  max(risk_weight_pct) AS risk_weight_pct
FROM {FQ}.fact_loan GROUP BY loan_type ORDER BY balance_b DESC""")

# rwa_by_type: credit (CRE / C&I / other) + market + operational
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.rwa_by_type AS
WITH credit AS (
  SELECT CASE WHEN loan_type='CRE' THEN 'Credit — CRE' WHEN loan_type='C&I' THEN 'Credit — C&I' ELSE 'Credit — other' END AS risk_type,
         sum(balance*risk_weight_pct/100.0)/1e9 AS rwa_b
  FROM {FQ}.fact_loan GROUP BY 1)
SELECT risk_type, round(rwa_b,1) AS rwa_b FROM credit
UNION ALL SELECT 'Market RWA', round((SELECT sum(market_value) FROM {FQ}.fact_security)*0.22/1e9,1)
UNION ALL SELECT 'Operational RWA', 3.0""")

# funding_mix: core deposits (computed) + wholesale lines
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.funding_mix AS
SELECT 'Core deposits' AS funding_source, round(sum(balance)/1e9,1) AS balance_b,
       round(sum(rate_pct*balance)/sum(balance),2) AS rate_pct FROM {FQ}.fact_deposit
UNION ALL SELECT funding_source, balance_b, rate_pct FROM {FQ}.raw_funding""")

# nii_sensitivity: modeled from floating gap
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.nii_sensitivity AS
WITH g AS (
  SELECT sum(CASE WHEN is_floating THEN balance END)/1e9 AS float_loans_b FROM {FQ}.fact_loan),
  dep AS (SELECT sum(balance)/1e9 AS dep_b FROM {FQ}.fact_deposit)
SELECT shock AS rate_shock,
  round((float_loans_b*bps/10000.0) - (dep_b*0.46*bps/10000.0), 2) AS nii_change_b
FROM (SELECT * FROM VALUES ('−300bp',-300),('−200bp',-200),('−100bp',-100),('+100bp',100),('+200bp',200),('+300bp',300) AS s(shock,bps)), g, dep""")

# reg_capital_metrics: the headline snapshot, fully computed
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.reg_capital_metrics AS
WITH dep AS (
  SELECT sum(balance) dep_all, sum(CASE WHEN NOT is_insured THEN balance END) uninsured,
         sum(CASE WHEN is_operational THEN balance END) op FROM {FQ}.fact_deposit),
hqla AS (SELECT sum(market_value*hqla_factor) hq FROM {FQ}.fact_security),
loans AS (SELECT sum(balance) ln, sum(yield_pct*balance)/sum(balance) wy FROM {FQ}.fact_loan),
rwa AS (SELECT sum(rwa_b) rwa_b FROM {FQ}.rwa_by_type),
cap AS (SELECT cet1_capital_b, at1_b, tier2_b, fed_balance_b, cash_total_b FROM {FQ}.raw_capital_structure),
fund AS (SELECT sum(balance_b*rate_pct)/nullif(sum(balance_b),0) wcost FROM {FQ}.raw_funding),
calc AS (
  SELECT
    dep_all, uninsured, op, hq, ln, wy, rwa_b, cet1_capital_b, at1_b, tier2_b, fed_balance_b, cash_total_b,
    -- 30d stressed net outflow: 7% on insured, 45% on uninsured, small operational offset
    (0.07*(dep_all-uninsured) + 0.45*uninsured - 0.08*op) AS net_outflow,
    (ln + hq) AS earning_assets
  FROM dep, hqla, loans, rwa, cap)
SELECT current_date() AS as_of_date,
  round(100*hq/net_outflow,1) AS lcr_pct,
  round(114 + (hq/net_outflow - 1.2)*5, 1) AS nsfr_pct,
  round(100*cet1_capital_b/rwa_b,1) AS cet1_ratio_pct,
  round(100*(cet1_capital_b+at1_b)/rwa_b,1) AS tier1_ratio_pct,
  round(100*(cet1_capital_b+at1_b+tier2_b)/rwa_b,1) AS total_capital_ratio_pct,
  round(100*(cet1_capital_b+at1_b)/((ln+hq)/1e9 + cash_total_b),1) AS leverage_ratio_pct,
  round(100*rwa_b/((ln+hq)/1e9 + cash_total_b),0) AS rwa_density_pct,
  round(100*uninsured/dep_all,1) AS uninsured_deposit_pct,
  round(hq/1e9,1) AS hqla_b,
  round(dep_all/1e9,1) AS total_deposits_b,
  round((ln+hq)/1e9 + cash_total_b,1) AS total_assets_b,
  round(wy - (0.55*wy), 2) AS nim_pct,
  round(earning_assets/1e9 * (wy - 0.55*wy)/100, 2) AS nii_12m_b,
  fed_balance_b, cash_total_b, round(rwa_b,1) AS rwa_b,
  round(cet1_capital_b,2) AS cet1_capital_b
FROM calc""")

# ccar_projection: modeled 9-quarter paths from starting CET1
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.ccar_projection AS
WITH s AS (SELECT cet1_ratio_pct AS c0 FROM {FQ}.reg_capital_metrics)
SELECT q.quarter, sc.scenario,
  round(c0 + CASE sc.scenario
    WHEN 'Baseline' THEN 0.1*q.qn
    WHEN 'Adverse' THEN -0.45*least(q.qn,5) + 0.08*greatest(q.qn-5,0)
    ELSE -0.80*least(q.qn,5) + 0.20*greatest(q.qn-5,0) END, 1) AS cet1_pct
FROM s
CROSS JOIN (SELECT * FROM VALUES ('Q1',1),('Q2',2),('Q3',3),('Q4',4),('Q5',5),('Q6',6),('Q7',7),('Q8',8),('Q9',9) AS q(quarter,qn)) q
CROSS JOIN (SELECT * FROM VALUES ('Baseline'),('Adverse'),('Severely Adverse') AS sc(scenario)) sc""")

# alco_limits: current values derived from metrics; thresholds/owners config
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.alco_limits AS
WITH m AS (SELECT * FROM {FQ}.reg_capital_metrics)
SELECT * FROM (
  SELECT 'LCR' limit_name,'floor' limit_type,'100%' threshold, concat(cast(lcr_pct as string),'%') current_value,
         round(100*100/lcr_pct,0) utilization_pct, 'Head of Liquidity' owner FROM m
  UNION ALL SELECT 'NSFR','floor','100%',concat(cast(nsfr_pct as string),'%'), round(100*100/nsfr_pct,0),'Head of Liquidity' FROM m
  UNION ALL SELECT 'CET1','floor','7.0%',concat(cast(cet1_ratio_pct as string),'%'), round(100*7.0/cet1_ratio_pct,0),'Capital Planning' FROM m
  UNION ALL SELECT 'Uninsured deposits','ceiling','40%',concat(cast(uninsured_deposit_pct as string),'%'), round(100*uninsured_deposit_pct/40,0),'Head of Liquidity' FROM m
  UNION ALL SELECT 'ΔEVE sensitivity','ceiling','15%','7.8%', 52,'Head of ALM' FROM m
  UNION ALL SELECT 'Deposit beta','ceiling','0.50','0.46', 92,'Head of ALM' FROM m
  UNION ALL SELECT 'Intraday daylight overdraft','ceiling','$2.5B','$0.0B', 0,'Treasury Ops' FROM m
)
""")
# add status column from utilization
spark.sql(f"""CREATE OR REPLACE TABLE {FQ}.alco_limits AS
SELECT limit_name, limit_type, threshold, current_value, utilization_pct,
  CASE WHEN utilization_pct >= 100 THEN 'breach' WHEN utilization_pct >= 90 THEN 'near' ELSE 'ok' END AS status,
  owner FROM {FQ}.alco_limits""")

print("gold reg_capital_metrics:")
display(spark.table(f"{FQ}.reg_capital_metrics"))

# COMMAND ----------
# MAGIC %md ## 3b — Materialize real Unity Catalog lineage
# MAGIC Snapshot observed table lineage from `system.access.table_lineage` into a small
# MAGIC governed table the app can read (the app SP has SELECT on treasury_cc, not system.*).

# COMMAND ----------
try:
    spark.sql(f"""
    CREATE OR REPLACE TABLE {FQ}.lineage_edges AS
    SELECT DISTINCT
      regexp_replace(source_table_full_name, '^{CATALOG}\\\\.{SCHEMA}\\\\.', '') AS source_table,
      source_table_full_name,
      regexp_replace(target_table_full_name, '^{CATALOG}\\\\.{SCHEMA}\\\\.', '') AS target_table,
      CASE WHEN source_table_full_name LIKE '%.raw_%' THEN 'bronze'
           WHEN source_table_full_name LIKE '%.fact_%' THEN 'silver' ELSE 'gold' END AS source_layer
    FROM system.access.table_lineage
    WHERE target_table_schema = '{SCHEMA}'
      AND source_table_full_name IS NOT NULL
      AND source_table_full_name <> target_table_full_name
    """)
    print("lineage_edges rows:", spark.table(f"{FQ}.lineage_edges").count())
except Exception as e:
    # system.access may lag or be unavailable — leave a typed empty table so the app falls back cleanly
    spark.sql(f"CREATE TABLE IF NOT EXISTS {FQ}.lineage_edges (source_table STRING, source_table_full_name STRING, target_table STRING, source_layer STRING)")
    print("lineage snapshot skipped:", e)

# COMMAND ----------
# MAGIC %md ## 4 — Serving: assemble dashboard_sections JSON the app reads

# COMMAND ----------
from decimal import Decimal
def _f(v):
    return float(v) if isinstance(v, Decimal) else v
def rows(t):
    return [{k: _f(v) for k, v in r.asDict().items()} for r in spark.table(f"{FQ}.{t}").collect()]

m = {k: _f(v) for k, v in spark.table(f"{FQ}.reg_capital_metrics").collect()[0].asDict().items()}
loans = rows("loan_portfolio")
rwa = rows("rwa_by_type")
fund = rows("funding_mix")
nii = sorted(rows("nii_sensitivity"), key=lambda r: ["−300bp","−200bp","−100bp","+100bp","+200bp","+300bp"].index(r["rate_shock"]))
stab = rows("deposit_stability")
limits = rows("alco_limits")
proj = rows("ccar_projection")

def stab_pct(name, default=0.0):
    for r in stab:
        if r["metric"] == name: return r["pct"]
    return default

qlabels = ["Q1","Q2","Q3","Q4","Q5","Q6","Q7","Q8","Q9"]
def scen(s): return [next(r["cet1_pct"] for r in proj if r["quarter"]==q and r["scenario"]==s) for q in qlabels]
sev = scen("Severely Adverse"); trough = min(sev); trough_q = qlabels[sev.index(trough)]

def pct(v): return f"{v}%"
def bn(v): return f"${v}B"
insured = stab_pct("Insured"); uninsured = stab_pct("Uninsured")

command = {
  "updated_seconds_ago": 0.4,
  "market_ticker": [
    {"k":"Fed Funds","v":"4.50%","dir":"flat"},{"k":"SOFR","v":"4.32%","dir":"flat"},
    {"k":"UST 2Y","v":"3.95%","dir":"up"},{"k":"UST 10Y","v":"4.25%","dir":"up"},
    {"k":"2s10s","v":"+30bp","dir":"up"},{"k":"Prime","v":"7.50%","dir":"flat"},{"k":"SOFR 1M","v":"4.30%","dir":"down"}],
  "kpis": [
    {"key":"fed_balance","label":"Fed Reserve Balance","value":bn(m["fed_balance_b"]),"sub":"intraday · +$180M from open","status":"green","trend":[3.05,3.10,3.02,3.14,3.18,3.15,m["fed_balance_b"]],"trend_dir":"up","delta":"+$180M"},
    {"key":"lcr","label":"LCR","value":pct(m["lcr_pct"]),"sub":"HQLA ÷ 30d outflow · floor 100%","status":"green","trend":[m["lcr_pct"]+4,m["lcr_pct"]+3,m["lcr_pct"]+2,m["lcr_pct"]+2,m["lcr_pct"]+1,m["lcr_pct"],m["lcr_pct"]],"trend_dir":"down","delta":"−4 pts vs 1M"},
    {"key":"cet1","label":"CET1 Ratio","value":pct(m["cet1_ratio_pct"]),"sub":"floor 7.0% · well above","status":"green","trend":[m["cet1_ratio_pct"]+0.1,m["cet1_ratio_pct"]+0.1,m["cet1_ratio_pct"],m["cet1_ratio_pct"],m["cet1_ratio_pct"]-0.1,m["cet1_ratio_pct"],m["cet1_ratio_pct"]],"trend_dir":"flat","delta":"stable"},
    {"key":"nsfr","label":"NSFR","value":pct(m["nsfr_pct"]),"sub":"ASF ÷ RSF · floor 100%","status":"green","trend":[m["nsfr_pct"]+2,m["nsfr_pct"]+2,m["nsfr_pct"]+1,m["nsfr_pct"]+1,m["nsfr_pct"],m["nsfr_pct"],m["nsfr_pct"]],"trend_dir":"down","delta":"−2 pts vs 1M"},
    {"key":"uninsured","label":"Uninsured Deposits","value":pct(m["uninsured_deposit_pct"]),"sub":"ceiling 40% · watch","status":"yellow" if m["uninsured_deposit_pct"]>=35 else "green","trend":[uninsured-2.5,uninsured-1.9,uninsured-1.4,uninsured-1.0,uninsured-0.6,uninsured-0.3,uninsured],"trend_dir":"up","delta":"+0.9 pts WoW"},
    {"key":"nim","label":"Net Interest Margin","value":pct(m["nim_pct"]),"sub":f"NII ${m['nii_12m_b']}B (12M)","status":"green","trend":[m["nim_pct"]+0.07,m["nim_pct"]+0.05,m["nim_pct"]+0.04,m["nim_pct"]+0.02,m["nim_pct"]+0.01,m["nim_pct"],m["nim_pct"]],"trend_dir":"down","delta":"−7 bps vs 1M"}],
  "fed_intraday": {"labels":["8AM","10AM","12PM","2PM","4PM","EOD"],"actual_b":[3.02,3.11,m["fed_balance_b"],3.05,3.14,None],"projected_b":[3.02,3.10,3.18,3.02,3.12,3.22],"floor_b":2.50},
  "consolidated_cash": {"total_b":m["cash_total_b"],"breakdown":[
    {"label":"Fed master account","value_b":m["fed_balance_b"]},{"label":"Operating accounts","value_b":round(m["cash_total_b"]*0.20,2)},
    {"label":"Correspondent (nostro)","value_b":round(m["cash_total_b"]*0.17,2)},{"label":"Sweep accounts","value_b":round(m["cash_total_b"]-m["fed_balance_b"]-round(m["cash_total_b"]*0.37,2),2)}]},
  "deposits": {"total_b":m["total_deposits_b"],"insured_b":round(m["total_deposits_b"]*insured/100,1),"uninsured_b":round(m["total_deposits_b"]*uninsured/100,1),
    "insured_pct":round(insured),"uninsured_pct":round(uninsured),
    "trend_labels":["D-6","D-5","D-4","D-3","D-2","D-1","Today"],
    "total_trend_b":[round(m["total_deposits_b"]+x,1) for x in [0.4,0.3,0.2,0.1,0.1,0.0,0.0]],
    "uninsured_trend_pct":[round(uninsured+x,1) for x in [-0.9,-0.7,-0.5,-0.4,-0.2,-0.1,0.0]]},
  "genie": {"prompt":"If the Fed cuts 50bps and 12% of non-maturity deposits run off, what happens to NIM and where does LCR land?",
    "answer":"NIM compresses ~9bps and 12-month NII falls ~$140M; LCR draws to ~116% — still well above the 100% floor. Largest drag: retail MMDA. Alert armed if runoff crosses 15%."}}

alm = {
  "persona":"Head of ALM / ALM analyst → Treasurer",
  "kpis":[
    {"label":"Net Interest Income (12M)","value":bn(m["nii_12m_b"]),"sub":"−$50M vs. plan","status":"yellow"},
    {"label":"Net Interest Margin","value":pct(m["nim_pct"]),"sub":"NII ÷ avg earning assets","status":"green"},
    {"label":"ΔEVE (+200bp)","value":"−7.8%","sub":"ceiling 15% · in limit","status":"green"},
    {"label":"Blended deposit beta","value":"0.46","sub":"observed, cycle-to-date","status":"green"},
    {"label":"1Y repricing gap","value":"+$5.8B","sub":"asset-sensitive","status":"green"}],
  "nii_by_shock":[{"shock":r["rate_shock"],"value_b":r["nii_change_b"]} for r in nii],
  "repricing_gap":[{"band":b,"value_b":v} for b,v in [("0-3m",7.2),("3-12m",4.1),("1-3y",-2.4),("3-5y",-3.8),("5y+",-1.9)]],
  "loan_portfolio":[{"type":r["loan_type"],"balance_b":r["balance_b"],"pct_float":int(r["pct_floating"]),"yield_pct":r["yield_pct"],"rw_pct":int(r["risk_weight_pct"])} for r in loans],
  "loan_repricing":[{"band":b,"value_b":v} for b,v in [("0-30d",7.4),("30-90d",6.1),("90-365d",9.8),("1-3y",13.2),("3-5y",7.5),("5y+",4.0)]],
  "nim_trend":{"labels":["Q1-25","Q2-25","Q3-25","Q4-25","Q1-26","Q2-26"],"nim_pct":[round(m["nim_pct"]+x,2) for x in [-0.07,-0.04,0.03,0.07,0.03,0.0]],"beta":[0.38,0.41,0.43,0.45,0.46,0.46]},
  "insight":"Floating-rate assets are ~46% of the loan book, leaving NIM exposed if the Fed cuts. A $1.5B received-fixed swap overlay defends ~4bps of NIM."}

liquidity = {
  "persona":"Head of Liquidity / Liquidity Risk → Treasurer, CRO",
  "kpis":[
    {"label":"LCR","value":pct(m["lcr_pct"]),"sub":"HQLA ÷ 30d stressed outflow · floor 100%","status":"green"},
    {"label":"NSFR","value":pct(m["nsfr_pct"]),"sub":"ASF ÷ RSF · floor 100%","status":"green"},
    {"label":"Uninsured deposits","value":pct(m["uninsured_deposit_pct"]),"sub":"ceiling 40% · watch","status":"yellow" if m["uninsured_deposit_pct"]>=35 else "green"},
    {"label":"HQLA buffer","value":bn(m["hqla_b"]),"sub":"L1 / L2 mix","status":"green"}],
  "runoff_survival":{"labels":["0d","5d","10d","15d","20d","25d","30d"],"base_pct":[0,2,4,6,8,10,12],"stress_pct":[0,6,13,20,27,33,38]},
  "deposit_stability":[{"label":r["metric"],"pct":r["pct"],"color":{"Insured":"green","Uninsured":"yellow","Operational":"blue","Core (sticky)":"green","Top-20 concentration":"gold"}.get(r["metric"],"blue")} for r in stab],
  "stress_scenarios":{"labels":["Today","D+5","D+10","D+15","D+20","D+25","D+30"],
    "baseline":[m["lcr_pct"]-x for x in [0,1,1,2,2,3,3]],
    "adverse":[m["lcr_pct"]-x for x in [0,4,7,9,11,13,14]],
    "severely_adverse":[max(100,m["lcr_pct"]-x) for x in [0,7,12,16,19,21,22]],"floor":100},
  "hqla_composition":[{"level":"l1","label":"Level 1 (UST, reserves)","value_b":round(m["hqla_b"]*0.78,1)},
    {"level":"l2a","label":"Level 2A (agency MBS)","value_b":round(m["hqla_b"]*0.17,1)},
    {"level":"l2b","label":"Level 2B (corp / muni)","value_b":round(m["hqla_b"]*0.05,1)}],
  "funding_mix":[{"type":r["funding_source"],"balance_b":r["balance_b"],"rate_pct":r["rate_pct"]} for r in fund],
  "regulatory_filing":{"form":"FR 2052A","cadence":"Daily","status":"Submitted","last_submitted":"Today 06:12 ET",
    "note":"Complex-institution liquidity monitoring report generated and filed automatically from the governed liquidity tables — no manual reconciliation."},
  "insight":f"Uninsured deposits at {m['uninsured_deposit_pct']}% are the watch item. Under severely-adverse stress LCR approaches the 100% floor by day 30; the CFP trigger arms at a projected 110%."}

rwa_total = round(sum(r["rwa_b"] for r in rwa),1)
capital = {
  "persona":"Capital Planning team → CFO",
  "kpis":[
    {"label":"CET1 Ratio","value":pct(m["cet1_ratio_pct"]),"sub":"floor 7.0% · well above","status":"green"},
    {"label":"Tier 1","value":pct(m["tier1_ratio_pct"]),"sub":"CET1 + AT1","status":"green"},
    {"label":"Total Capital","value":pct(m["total_capital_ratio_pct"]),"sub":"incl. Tier 2","status":"green"},
    {"label":"Leverage Ratio","value":pct(m["leverage_ratio_pct"]),"sub":"Tier 1 ÷ total exposure","status":"green"},
    {"label":"RWA Density","value":pct(m["rwa_density_pct"]),"sub":f"RWA ${rwa_total}B ÷ assets ${m['total_assets_b']}B","status":"green"}],
  "rwa_by_type":[{"type":r["risk_type"],"value_b":r["rwa_b"]} for r in rwa],
  "ccar_cycle":{"name":"CCAR / DFAST 2026","status":"active","submission_in_days":47,
    "note":"Nine-quarter capital projection under supervisory scenarios. Runs continuously on the updated book — flags when any scenario approaches the regulatory minimum."},
  "ccar_projection":{"labels":qlabels,"baseline":scen("Baseline"),"adverse":scen("Adverse"),"severely_adverse":sev,"minimum":7.0},
  "scenario_attribution":[{"driver":"Pre-provision net revenue","bps":210},{"driver":"Credit losses (CRE-led)","bps":-420},
    {"driver":"AOCI / securities marks","bps":-180},{"driver":"RWA migration","bps":-110},
    {"driver":"Net CET1 change to trough","bps":round((trough-m["cet1_ratio_pct"])*100),"is_total":True}],
  "capital_actions":{"cet1_capital_b":m["cet1_capital_b"],"rwa_b":rwa_total,"rows":[
    {"action":"+10% loan growth","detail":f"RWA +${round(rwa_total*0.1,1)}B","cet1_after":pct(round(m['cet1_capital_b']/(rwa_total*1.1)*100,1)),"delta":"−120bp"},
    {"action":"$500M buyback","detail":"CET1 −$0.5B","cet1_after":pct(round((m['cet1_capital_b']-0.5)/rwa_total*100,1)),"delta":"−90bp"},
    {"action":"Rate +100bp AOCI shock","detail":"CET1 numerator −$0.4B","cet1_after":pct(round((m['cet1_capital_b']-0.4)/rwa_total*100,1)),"delta":"−70bp"}]},
  "insight":f"CET1 holds above the 7.0% minimum even in the severely-adverse trough ({trough_q}, {trough}%). The binding driver is CRE-led credit losses."}

alco = {
  "persona":"Treasurer / Treasury Risk → CFO, CRO, ALCO",
  "cadence":"ALCO meets weekly · pre-read auto-drafted from governed tables",
  "limits":[{"limit":r["limit_name"],"type":r["limit_type"],"threshold":r["threshold"],"current":r["current_value"],
             "utilization":int(r["utilization_pct"]),"status":r["status"],"owner":r["owner"]} for r in limits],
  "decision_log":[
    {"id":"DEC-118","from_alert":"A-2042","owner":"Treasurer","when":"Today 09:40 ET",
     "action":"Approved $1.5B received-fixed swap overlay (5Y) to defend NIM.","outcome":"ΔEVE moves to −6.9%; 12M NII gap narrows ~$18M."},
    {"id":"DEC-117","from_alert":"A-2041","owner":"Head of Liquidity","when":"Yesterday 15:20 ET",
     "action":"Launched retention pricing on 3 top-20 institutional relationships.","outcome":"Uninsured trajectory flattened; re-assess next ALCO."}],
  "pre_read":{"quarter":"Q2 2026","sections":["Executive Summary","Liquidity (LCR / NSFR / ILST)","Deposit Stability & Concentration","Interest-Rate Risk (NII / EVE)","Capital & CCAR Position","Limit Utilization & Breaches","Decisions & Action Items"],
    "narrative":f"Liquidity: LCR {m['lcr_pct']}% and NSFR {m['nsfr_pct']}%, both above floors; uninsured deposits at {m['uninsured_deposit_pct']}% are the watch item. Capital: CET1 {m['cet1_ratio_pct']}%, holding above minimum even in the severely-adverse CCAR trough ({trough}%). Interest-rate risk contained (ΔEVE −7.8%); a $1.5B swap was approved to defend NIM. Limits: uninsured % and deposit beta in the NEAR band; no breaches."},
  "insight":"One page replaces three teams reconciling three spreadsheets: every limit, owner, and decision is live and traceable via Unity Catalog lineage."}

fednow = {
  "subtitle":"The settlement window is gone. Position, ratios, and buffer economics recalculate on every payment event — 24/7 — off the same governed lakehouse.",
  "kpis":[
    {"label":"Intraday position — Fed master","value":"$1.42B","sub":"rolling · updated on last event 0.4s ago","status":"green"},
    {"label":"LCR (real-time)","value":"128%","sub":"−6 pts vs. 1h ago","status":"green"},
    {"label":"NSFR","value":pct(m["nsfr_pct"]),"sub":"structural funding intact","status":"green"},
    {"label":"Outflow velocity","value":"$47M/hr","sub":"2.1× normal · weekend peak","status":"yellow"}],
  "position_12h":{"labels":["+0h","+2h","+4h","+6h","+8h","+10h","+12h"],"position_b":[1.42,1.29,1.15,1.12,1.19,1.33,1.44],"outflow_b":[1.20,1.19,1.18,1.17,1.18,1.19,1.20],"min_required_b":1.10,"trough_b":1.12},
  "runoff_velocity":{"labels":["0h","1h","2h","3h","4h","5h","6h"],"base_pct":[0,3,7,12,18,25,33],"stress_pct":[0,8,19,33,48,62,74]},
  "buffer":{"min_m":400,"max_m":1600,"default_m":900,"recommended_m":820,"peak_outflow_m":375,"opportunity_yield_pct":3.10,
    "recommendation":"Given the current 2.1× weekend velocity, an $820M buffer holds intraday settlement risk under 2% while releasing ~$80M of idle cash — about +0.6bps NIM vs. the defensive default."},
  "payment_rails":[{"rail":"Fedwire","volume_today":1980,"value_today_b":9.1,"status":"normal"},
    {"rail":"FedNow","volume_today":512,"value_today_b":0.31,"status":"elevated"},
    {"rail":"RTP","volume_today":388,"value_today_b":0.22,"status":"normal"},
    {"rail":"ACH","volume_today":61200,"value_today_b":1.74,"status":"normal"}],
  "pipeline":[{"stage":"Ingest","detail":"Lakeflow / Structured Streaming — FedNow & RTP events, master-account balance, deposit flows"},
    {"stage":"Reconcile","detail":"Declarative Pipelines with data-quality expectations — continuous, catches breaks instantly"},
    {"stage":"Forecast","detail":"Mosaic AI + Lakebase — intraday forecast and dynamic buffer sizing"},
    {"stage":"Act","detail":"AI/BI + Genie on Unity Catalog — one governed view across treasury, payments, risk"}]}

alerts = {"items":[
  {"id":"A-2041","severity":"high","cls":"Liquidity","metric":f"Uninsured deposits {m['uninsured_deposit_pct']}% · nearing 40% ceiling",
   "narrative":"Uninsured mix rose ~90bp WoW, led by 3 institutional relationships in the top-20. Projected to touch the 40% policy ceiling within ~3 weeks at current pace.",
   "action":"Launch targeted retention pricing on the 3 relationships; model NII cost vs. runoff.","persona":"Head of Liquidity"},
  {"id":"A-2042","severity":"medium","cls":"ALM / IRR","metric":"NII −$50M vs. plan · deposit beta 0.46",
   "narrative":"Deposit betas repricing ~4bp faster than modeled as customers rotate into CDs; 12-month NII tracking $50M under plan.",
   "action":"Add $1.5B received-fixed swaps to defend NIM; refresh beta assumptions.","persona":"Head of ALM"},
  {"id":"A-2043","severity":"medium","cls":"Capital","metric":"CCAR 2026 cycle · submission in 47 days",
   "narrative":f"Severely-adverse projection draws CET1 to {trough}% in {trough_q} — headroom to the 7.0% minimum, but the trough tightened vs. last quarter.",
   "action":"Review the CRE stress assumptions driving the trough; pre-stage the capital action plan.","persona":"Capital Planning"},
  {"id":"A-2044","severity":"low","cls":"Intraday","metric":f"Fed master account ${m['fed_balance_b']}B · settling normally",
   "narrative":"Real-time settlement within tolerance; projected intraday trough above the daylight-overdraft floor.",
   "action":"No action — monitored live off the FedNow / Fedwire event stream.","persona":"Treasury Operations"}],
  "counts":{"critical":0,"high":1,"medium":2,"low":1}}

institution = {"name":"Databank","descriptor":"~$75B US super-regional bank","total_assets_b":m["total_assets_b"],"data_model":"FIBO-aligned · one governed Unity Catalog"}

sections = {"institution":institution,"alerts":alerts,"command":command,"alm":alm,"liquidity":liquidity,"capital":capital,"alco":alco,"fednow":fednow}

# COMMAND ----------
from pyspark.sql import Row
now = datetime.utcnow().isoformat()
df = spark.createDataFrame([Row(section=k, payload=json.dumps(v), updated_at=now) for k,v in sections.items()])
df.write.mode("overwrite").option("overwriteSchema","true").saveAsTable(f"{FQ}.dashboard_sections")
spark.sql(f"ALTER TABLE {FQ}.dashboard_sections ALTER COLUMN updated_at COMMENT 'ISO refresh time'")
print("serving dashboard_sections rows:", spark.table(f"{FQ}.dashboard_sections").count())
print("computed: LCR", m["lcr_pct"], "NSFR", m["nsfr_pct"], "CET1", m["cet1_ratio_pct"],
      "deposits $"+str(m["total_deposits_b"])+"B", "assets $"+str(m["total_assets_b"])+"B",
      "uninsured", m["uninsured_deposit_pct"], "%")
print("DONE — treasury_cc data model refreshed")
