# Databricks notebook source
# MAGIC %md
# MAGIC # Pre-compute AI-generated insights (ai_query) into gold tables
# MAGIC
# MAGIC The FP&A "AI insight" column and the Client Profitability "recommended action" are generated
# MAGIC by a foundation model via `ai_query`. The underlying numbers are static between data rebuilds,
# MAGIC so we materialize the model output **once** here rather than calling `ai_query` live on every
# MAGIC page load. The app reads these tables (fast path) and only falls back to live `ai_query` if a
# MAGIC table is missing.
# MAGIC
# MAGIC Builds:
# MAGIC - `{gold}.fpa_ai_insights` — one row per function (variance narrative)
# MAGIC - `{gold}.client_ai_recommendations` — one row per client (next-best-action)
# MAGIC
# MAGIC Runs after `04_train_propensity_model` (needs `client_propensity_scores`) and before
# MAGIC `07_grant_app_sp` (which grants the app SP SELECT on these tables).

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("gold_schema", "beacon_gold")
dbutils.widgets.text("ai_endpoint", "databricks-claude-haiku-4-5")
CATALOG = dbutils.widgets.get("catalog")
GOLD = dbutils.widgets.get("gold_schema")
AI = dbutils.widgets.get("ai_endpoint")

# COMMAND ----------

# MAGIC %md ## FP&A AI insights — per-function variance narrative, grounded in drivers + recent trend

# COMMAND ----------

fpa_sql = f"""
CREATE OR REPLACE TABLE `{CATALOG}`.`{GOLD}`.fpa_ai_insights AS
WITH as_of AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.fpa_expense_monthly),
fn AS (
  SELECT function,
         SUM(actual_usd) - SUM(budget_usd) AS var_usd,
         (SUM(actual_usd) - SUM(budget_usd)) / NULLIF(SUM(budget_usd),0) AS var_pct
  FROM `{CATALOG}`.`{GOLD}`.fpa_expense_monthly f, as_of a
  WHERE f.month BETWEEN add_months(a.m, -11) AND a.m
  GROUP BY function
),
mov AS (
  SELECT function,
    (SUM(CASE WHEN month=(SELECT m FROM as_of) THEN actual_usd END)
      - SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-1) THEN actual_usd END))
      / NULLIF(SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-1) THEN actual_usd END),0) AS mom_pct,
    (SUM(CASE WHEN month=(SELECT m FROM as_of) THEN actual_usd END)
      - SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-12) THEN actual_usd END))
      / NULLIF(SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-12) THEN actual_usd END),0) AS yoy_pct
  FROM `{CATALOG}`.`{GOLD}`.fpa_expense_monthly GROUP BY function
),
vend_top AS (
  SELECT concat_ws(', ', collect_list(vs)) AS d FROM (
    SELECT concat(vendor_name, ' ($', round(SUM(cost_usd)/1e6,1), 'M TTM)') AS vs
    FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution v, as_of a
    WHERE v.month BETWEEN add_months(a.m, -11) AND a.m
    GROUP BY vendor_name ORDER BY SUM(cost_usd) DESC LIMIT 3
  )
),
vend_grow AS (
  SELECT concat(vendor_name, ' (+', round(yoy_pct*100,0), '% YoY)') AS d FROM (
    SELECT vendor_name,
      (SUM(CASE WHEN month=(SELECT m FROM as_of) THEN cost_usd END)
        - SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-12) THEN cost_usd END))
        / NULLIF(SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-12) THEN cost_usd END),0) AS yoy_pct,
      SUM(CASE WHEN month=(SELECT m FROM as_of) THEN cost_usd END) AS last_mo
    FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution GROUP BY vendor_name
  ) WHERE last_mo > 0 ORDER BY yoy_pct DESC LIMIT 1
),
cloud_mix AS (
  SELECT concat('AWS $', round(SUM(cloud_cost_aws_usd)/1e6,1), 'M, Azure $',
                round(SUM(cloud_cost_azure_usd)/1e6,1), 'M, GCP $',
                round(SUM(cloud_cost_gcp_usd)/1e6,1), 'M TTM') AS d
  FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly p, as_of a
  WHERE p.month BETWEEN add_months(a.m, -11) AND a.m
),
cloud_fam AS (
  SELECT concat(product_family, ' (+', round(mom_pct*100,0), '% MoM cloud spend)') AS d FROM (
    SELECT product_family,
      (SUM(CASE WHEN month=(SELECT m FROM as_of) THEN cloud_cost_usd END)
        - SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-1) THEN cloud_cost_usd END))
        / NULLIF(SUM(CASE WHEN month=add_months((SELECT m FROM as_of),-1) THEN cloud_cost_usd END),0) AS mom_pct,
      SUM(CASE WHEN month=(SELECT m FROM as_of) THEN cloud_cost_usd END) AS last_mo
    FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly GROUP BY product_family
  ) WHERE last_mo > 0 ORDER BY mom_pct DESC LIMIT 1
),
drivers AS (
  SELECT 'Content Acquisition' AS function,
    concat('Top content vendors: ', (SELECT d FROM vend_top),
           '. Fastest-growing vendor: ', (SELECT d FROM vend_grow), '.') AS driver
  UNION ALL SELECT 'Cloud Infrastructure',
    concat('Cloud provider mix: ', (SELECT d FROM cloud_mix),
           '. Fastest-rising product family by cloud spend: ', (SELECT d FROM cloud_fam), '.')
)
SELECT f.function,
       ROUND(f.var_usd, 0) AS variance_usd,
       ROUND(f.var_pct, 4) AS variance_pct,
       ai_query(
         '{AI}',
         concat(
           'You are a CFO financial analyst at Beacon Data Group, a market-data company. In ONE or TWO sentences (max 40 words), explain the single most likely business reason this operating-expense line sits where it does versus plan, and where relevant name the specific vendor, cloud provider, or product family and the recent trend driving it. Interpret the drivers; do not just restate figures. No preamble. Function: ', f.function,
           '. TTM variance vs plan: ', round(f.var_pct*100,1), ' percent (positive means over budget). ',
           'Recent trend: latest month ', coalesce(round(m.mom_pct*100,1)::string,'flat'), ' percent MoM and ', coalesce(round(m.yoy_pct*100,1)::string,'flat'), ' percent YoY. ',
           coalesce(d.driver, 'This line has no per-vendor feed; it is driven mainly by headcount and revenue-linked spend.')
         )
       ) AS insight
FROM fn f
LEFT JOIN mov m ON m.function = f.function
LEFT JOIN drivers d ON d.function = f.function
"""
spark.sql(fpa_sql)
print("fpa_ai_insights:", spark.table(f"`{CATALOG}`.`{GOLD}`.fpa_ai_insights").count(), "rows")

# COMMAND ----------

# MAGIC %md ## Client AI recommendations — per-client next-best-action, grounded in consumption
# MAGIC Materialized for **all** clients so any persona/ordering resolves instantly by client_id.

# COMMAND ----------

client_sql = f"""
CREATE OR REPLACE TABLE `{CATALOG}`.`{GOLD}`.client_ai_recommendations AS
WITH uas AS (SELECT MAX(month) AS m FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement),
base AS (
  SELECT cp.client_id, cp.segment, cp.tier,
         cp.revenue_ttm_usd, cp.net_margin_pct,
         cps.churn_probability, cps.avg_utilization, cps.share_overage
  FROM `{CATALOG}`.`{GOLD}`.client_profitability cp
  LEFT JOIN `{CATALOG}`.`{GOLD}`.client_propensity_scores cps ON cp.client_id = cps.client_id
),
use_ranked AS (
  SELECT u.client_id, u.product_name, u.utilization_pct, u.overage_calls,
         u.leakage_revenue_usd, u.renewal_status,
         ROW_NUMBER() OVER (PARTITION BY u.client_id ORDER BY
           CASE WHEN u.leakage_revenue_usd > 0 THEN 0 ELSE 1 END,
           u.leakage_revenue_usd DESC, u.utilization_pct ASC, u.product_name) AS rnk
  FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement u, uas a
  WHERE u.month = a.m
),
ctx AS (
  SELECT client_id,
         MAX(CASE WHEN rnk=1 THEN product_name END)    AS top_product,
         MAX(CASE WHEN rnk=1 THEN utilization_pct END) AS top_util,
         MAX(CASE WHEN rnk=1 THEN renewal_status END)  AS renewal_status,
         ROUND(SUM(leakage_revenue_usd), 0)            AS total_leakage,
         COUNT(DISTINCT product_name)                  AS n_products
  FROM use_ranked GROUP BY client_id
)
SELECT b.client_id,
       ai_query(
         '{AI}',
         concat(
           'You are a customer-success and renewal strategist at Beacon Data Group, a market-data company. Recommend the single best next action for this client as ONE short imperative phrase of at most 12 words. Where it sharpens the action, name the specific product. No preamble, no trailing period, do not restate the raw numbers. Fit the play to the pattern: very low utilization signals an adoption/value gap (drive activation or right-size); usage above entitlement or high overage signals expansion (upsell or move to a usage/overage tier); negative or thin margin signals renegotiate or restructure; strong margin with healthy usage signals expand or maintain. Do NOT default to a generic executive renewal review — use that phrase only if TTM revenue exceeds 8 million USD; otherwise lead with the specific product play and name the focus product. Vary how the recommendations begin. ',
           'Segment ', coalesce(b.segment,'Unknown'), ', tier ', coalesce(b.tier,'Unknown'),
           '. TTM revenue ', coalesce(round(b.revenue_ttm_usd/1e6,2)::string,'unknown'), 'M USD. ',
           'Net margin ', coalesce(round(b.net_margin_pct*100,0)::string,'unknown'), ' percent. ',
           'Churn probability ', coalesce(round(b.churn_probability*100,0)::string,'unknown'), ' percent. ',
           'Average utilization ', coalesce(round(b.avg_utilization*100,0)::string,'unknown'), ' percent. ',
           'Share of months in overage ', coalesce(round(b.share_overage*100,0)::string,'unknown'), ' percent. ',
           'Subscribes to ', coalesce(c.n_products::string,'0'), ' products; focus product ', coalesce(c.top_product,'their main product'),
           ' at ', coalesce(round(c.top_util*100,0)::string,'unknown'), ' percent utilization',
           CASE WHEN c.renewal_status IS NOT NULL THEN concat(', renewal status ', c.renewal_status) ELSE '' END,
           '. Annual unbilled overage/leakage ', coalesce(c.total_leakage::string,'0'), ' USD.'
         )
       ) AS ai_action
FROM base b
LEFT JOIN ctx c ON c.client_id = b.client_id
"""
spark.sql(client_sql)
print("client_ai_recommendations:", spark.table(f"`{CATALOG}`.`{GOLD}`.client_ai_recommendations").count(), "rows")

# COMMAND ----------

dbutils.notebook.exit("OK: fpa_ai_insights and client_ai_recommendations materialized")
