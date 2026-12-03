# Databricks notebook source
# MAGIC %md
# MAGIC # ACME Demo 1 — Proactive Pipeline (refresh / reset)
# MAGIC Recomputes the "ready before you log in" artifacts so the demo stays fresh:
# MAGIC client flow signal, Honeywell hero net-sell streak (pinned to recent weekdays),
# MAGIC materiality flags, and the proactive alert.
# MAGIC
# MAGIC Params: `catalog` (default ray_serverless_catalog), `mode` = `refresh` | `reset`.
# MAGIC - `refresh` (daily): recompute flow + re-pin HON streak + re-seed materiality + recompute alert.
# MAGIC - `reset`: also regenerate the silver foundation + Demo 1 dimension tables.

# COMMAND ----------
import json
from pyspark.sql import functions as F

dbutils.widgets.text("catalog", "ray_serverless_catalog")
dbutils.widgets.text("mode", "refresh")
dbutils.widgets.text("schema", "research_demand_intelligence")
c = dbutils.widgets.get("catalog")
s = dbutils.widgets.get("schema")
mode = dbutils.widgets.get("mode").strip().lower()
print(f"catalog={c} mode={mode}")

def run(sql):
    spark.sql(sql)

# COMMAND ----------
# MAGIC %md ## reset: regenerate silver foundation + Demo 1 dimensions

# COMMAND ----------
if mode == "reset":
    run(f"""
    INSERT OVERWRITE {c}.{s}.client_master
    SELECT concat('CL', lpad(cast(id AS string),4,'0')) AS client_id,
      concat(element_at(array('Meridian','Sterling','Ashford','Brookline','Cedar','Dunmore','Everest',
        'Fairmont','Granite','Harbor','Ironwood','Juniper','Kestrel','Lakeview','Monarch','Northgate',
        'Oakmont','Pinnacle','Quincy','Redstone','Summit','Thornton','Vanguard','Westbrook','York'),
        cast(pmod(id*7+3,25) AS int)+1), ' ',
        element_at(array('Capital','Asset Management','Global Advisors','Partners','Investments',
        'Securities','Holdings','Trading','Markets','Fund Management'), cast(pmod(id*3+1,10) AS int)+1)) AS client_name,
      element_at(array('Hedge Fund','Asset Manager','Corporate'), cast(pmod(id,3) AS int)+1) AS segment,
      element_at(array('A. Chen','M. Rossi','P. Okafor','S. Nguyen','J. Walsh','R. Patel','L. Moreau','D. Kim'),
        cast(pmod(id,8) AS int)+1) AS primary_coverage_rep,
      date_sub(current_date(), cast(pmod(id*53,2200)+200 AS int)) AS relationship_start_date
    FROM range(1,151)
    """)
    run(f"""
    INSERT OVERWRITE {c}.{s}.client_flow_executions
    WITH dates AS (
      SELECT d AS dt FROM (SELECT explode(sequence(date_sub(current_date(),180), current_date(), interval 1 day)) AS d)
      WHERE dayofweek(d) NOT IN (1,7)),
    products AS (SELECT explode(array('FX','Fixed Income','Commodities','Equities','Prime')) AS product),
    clients AS (SELECT client_id FROM {c}.{s}.client_master)
    SELECT uuid() AS exec_id, cl.client_id,
      CASE WHEN p.product IN ('Equities','Fixed Income')
           THEN element_at(array('HON','EMR','PH','GE','MMM','ITW','ETN','DOV','ROK','PNR'), cast(rand()*10 AS int)+1)
           ELSE NULL END AS ticker,
      p.product, CASE WHEN rand()<0.5 THEN 'Buy' ELSE 'Sell' END AS side,
      cast(rand()*9500+500 AS bigint) AS qty, round(rand()*40+0.5,2) AS notional_mm,
      cast(d.dt AS timestamp) + make_interval(0,0,0,0,cast(rand()*8+8 AS int),cast(rand()*59 AS int),0) AS exec_ts,
      element_at(array('ACME','EBS','Refinitiv','Bloomberg','MarketAxess','Tradeweb'), cast(rand()*6 AS int)+1) AS venue,
      CASE WHEN rand()<0.4 THEN uuid() ELSE NULL END AS rfq_id
    FROM clients cl CROSS JOIN dates d CROSS JOIN products p WHERE rand()<0.18
    """)
    run(f"""
    INSERT OVERWRITE {c}.{s}.covered_universe VALUES
      ('CO_HON','HON','Honeywell International','AN001','Industrials', date_sub(current_date(),74),'Buy'),
      ('CO_EMR','EMR','Emerson Electric','AN001','Industrials', date_sub(current_date(),53),'Hold'),
      ('CO_PH','PH','Parker Hannifin','AN001','Industrials', date_sub(current_date(),60),'Buy'),
      ('CO_GE','GE','GE Aerospace','AN002','Aerospace & Defense', date_sub(current_date(),31),'Buy'),
      ('CO_MMM','MMM','3M Company','AN002','Industrials', date_sub(current_date(),22),'Hold'),
      ('CO_ITW','ITW','Illinois Tool Works','AN002','Industrials', date_sub(current_date(),40),'Hold'),
      ('CO_ETN','ETN','Eaton Corporation','AN003','Electrical Equipment', date_sub(current_date(),18),'Buy'),
      ('CO_DOV','DOV','Dover Corporation','AN003','Industrials', date_sub(current_date(),27),'Hold'),
      ('CO_ROK','ROK','Rockwell Automation','AN003','Industrials', date_sub(current_date(),35),'Sell'),
      ('CO_PNR','PNR','Pentair plc','AN003','Industrials', date_sub(current_date(),44),'Hold')
    """)
    run(f"""
    INSERT OVERWRITE {c}.{s}.client_portfolio_exposure
    SELECT 'CL0001','CO_HON',120.0,'Long',date_sub(current_date(),95)
    UNION ALL
    SELECT cl.client_id, u.company_id, round(rand()*180+15,1),
           CASE WHEN rand()<0.7 THEN 'Long' ELSE 'Short' END, date_sub(current_date(), cast(rand()*400+10 AS int))
    FROM {c}.{s}.client_master cl CROSS JOIN {c}.{s}.covered_universe u
    WHERE rand()<0.04 AND NOT (cl.client_id='CL0001' AND u.company_id='CO_HON')
    """)
    print("reset: silver + Demo 1 dimensions regenerated")

# COMMAND ----------
# MAGIC %md ## refresh: flow signal (base) for all covered names

# COMMAND ----------
run(f"""
INSERT OVERWRITE {c}.{s}.internal_flow_signal
WITH base AS (
  SELECT concat('CO_', ticker) AS company_id, cast(exec_ts AS date) AS date,
    round(sum(CASE WHEN side='Sell' THEN -notional_mm ELSE notional_mm END),2) AS net
  FROM {c}.{s}.client_flow_executions
  WHERE ticker IS NOT NULL
    AND concat('CO_', ticker) IN (SELECT company_id FROM {c}.{s}.covered_universe)
  GROUP BY 1,2),
ranked AS (SELECT *, row_number() OVER (PARTITION BY company_id ORDER BY date DESC) AS rn FROM base)
SELECT company_id, date, net AS net_client_flow_mm,
  CASE WHEN net<0 THEN 1 ELSE 0 END AS session_count
FROM ranked WHERE rn<=45
""")

# COMMAND ----------
# MAGIC %md ## re-pin the Honeywell hero net-sell streak to the 3 most recent weekdays

# COMMAND ----------
run(f"DELETE FROM {c}.{s}.internal_flow_signal WHERE company_id='CO_HON' AND date >= date_sub(current_date(),9)")
run(f"""
INSERT INTO {c}.{s}.internal_flow_signal
WITH wd AS (
  SELECT dt, row_number() OVER (ORDER BY dt DESC) AS rn
  FROM (SELECT explode(sequence(date_sub(current_date(),11), current_date())) AS dt)
  WHERE dayofweek(dt) NOT IN (1,7))
SELECT 'CO_HON' AS company_id, dt AS date,
  -1*(40 + (3-rn)*15) AS net_client_flow_mm,   -- rn1(today) -70, rn2 -55, rn3 -40
  (4-rn) AS session_count                       -- rn1 -> 3, rn2 -> 2, rn3 -> 1
FROM wd WHERE rn<=3
""")

# COMMAND ----------
# MAGIC %md ## re-seed materiality flags (Honeywell covenant breach is the trigger)

# COMMAND ----------
run(f"""
INSERT OVERWRITE {c}.{s}.materiality_flags VALUES
  ('CO_HON','covenant_headroom',0.80,0.50,-37.5,20.0),
  ('CO_HON','net_leverage_debt_ebitda',2.10,2.80,33.3,20.0),
  ('CO_HON','gross_margin_pct',38.40,37.10,-3.4,20.0),
  ('CO_EMR','organic_sales_growth_pct',5.20,6.10,17.3,20.0),
  ('CO_EMR','covenant_headroom',1.10,1.05,-4.5,20.0),
  ('CO_PH','segment_operating_margin',25.30,26.10,3.2,20.0),
  ('CO_PH','backlog_bn',10.40,10.90,4.8,20.0)
""")

# COMMAND ----------
# MAGIC %md ## recompute the Honeywell proactive alert

# COMMAND ----------
m = spark.sql(f"""SELECT prior_quarter_value, current_value, pct_change, materiality_threshold
                  FROM {c}.{s}.materiality_flags
                  WHERE company_id='CO_HON' AND kpi_name='covenant_headroom'""").collect()[0]
flow = spark.sql(f"""SELECT date, net_client_flow_mm FROM {c}.{s}.internal_flow_signal
                     WHERE company_id='CO_HON' AND session_count>=1 ORDER BY date DESC LIMIT 3""").collect()
cum = round(sum(r.net_client_flow_mm for r in flow), 1)
cl = spark.sql(f"SELECT client_name FROM {c}.{s}.client_master WHERE client_id='CL0001'").collect()
cl_name = cl[0].client_name if cl else "Client CL0001"
exp = spark.sql(f"""SELECT position_size_mm, direction FROM {c}.{s}.client_portfolio_exposure
                    WHERE client_id='CL0001' AND company_id='CO_HON'""").collect()
pos = float(exp[0].position_size_mm) if exp else 120.0
dirn = exp[0].direction if exp else "Long"
cites = spark.sql(f"""SELECT doc_title, paragraph_idx, finding FROM {c}.{s}.doc_intelligence
                      WHERE company_id='CO_HON' AND (kpi_name LIKE '%debt%' OR kpi_name LIKE '%margin%'
                      OR kpi_name LIKE '%credit%')""").collect()

payload = {
    "materiality": {"kpi": "covenant_headroom", "prior": float(m.prior_quarter_value),
                    "current": float(m.current_value), "pct_change": float(m.pct_change),
                    "threshold": float(m.materiality_threshold)},
    "flow_sessions": [{"date": str(r.date), "net_mm": float(r.net_client_flow_mm)} for r in flow],
    "cumulative_net_flow_mm": cum,
    "client_exposure": {"client_id": "CL0001", "client_name": cl_name, "position_mm": pos, "direction": dirn},
    "citations": [{"doc_title": r.doc_title, "paragraph_idx": int(r.paragraph_idx), "finding": r.finding} for r in cites],
    "draft_note_id": "NOTE_HON",
}
summary = (f"Honeywell (HON): covenant headroom compressed {m.prior_quarter_value}x->{m.current_value}x "
           f"({m.pct_change}%, breaches {m.materiality_threshold}% materiality threshold) coinciding with "
           f"3 consecutive net-sell sessions in client flow (cumulative {cum}mm). "
           f"Client {cl_name} (CL0001) holds ${pos:.0f}M {dirn.lower()} exposure. "
           f"Draft research note and client alert are ready for review.")

cols = ["alert_id","demo","entity_id","entity_name","alert_type","severity","summary","payload","confidence"]
df = (spark.createDataFrame(
        [("ALERT_HON_COVENANT","market_research","CO_HON","Honeywell International",
          "covenant_breach_with_adverse_flow","high",summary,json.dumps(payload),0.9)], cols)
      .withColumn("created_ts", F.current_timestamp()))

spark.sql(f"DELETE FROM {c}.{s}.alerts WHERE demo='market_research'")
df.write.mode("append").saveAsTable(f"{c}.{s}.alerts")
print("alert recomputed:", summary)
