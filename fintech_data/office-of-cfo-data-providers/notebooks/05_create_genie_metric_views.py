# Databricks notebook source
# MAGIC %md
# MAGIC # Create Semantic Views for Genie
# MAGIC
# MAGIC Three curated SQL views with inline column comments that the Genie spaces attach to:
# MAGIC - `genie_product_pl` — Product P&L Genie
# MAGIC - `genie_usage_revenue` — Usage & Leakage Genie
# MAGIC - `genie_renewal_strategy` — Renewal Strategy Genie

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("gold_schema", "beacon_gold")
CATALOG = dbutils.widgets.get("catalog")
GOLD = dbutils.widgets.get("gold_schema")

spark.sql(f"USE CATALOG `{CATALOG}`")
spark.sql(f"USE SCHEMA `{GOLD}`")

# COMMAND ----------

# MAGIC %md ## 1. `genie_product_pl`

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE VIEW `{CATALOG}`.`{GOLD}`.genie_product_pl (
  month                         COMMENT 'Calendar month the financials apply to (first day of month, date).',
  product_id                    COMMENT 'Internal Beacon''s Analytics product identifier (e.g., PRD01 for RatingsView).',
  product_name                  COMMENT 'Customer-facing Beacon''s Analytics product name (RatingsView, EntityBase, RatingsStream, ESGView, etc.).',
  product_family                COMMENT 'Product family grouping: Ratings Data Suite, Company Intelligence, Credit Risk Models, ESG & Climate, Economics & Research, Compliance.',
  hosting_model                 COMMENT 'Infrastructure the product runs on: "Cloud-Native" (Beacon''s modern data platform) or "Legacy On-Prem" (a self-managed, un-modernized stack that is expensive to operate). Legacy On-Prem products carry a heavy infrastructure burden that drives their operating margin down — prime technology-modernization candidates.',
  region                        COMMENT 'Geographic region of the client driving the revenue: NA, EMEA, APAC, LATAM.',
  revenue_usd                   COMMENT 'Recognized revenue in USD for this product, region, and month.',
  content_cost_usd              COMMENT 'Third-party content acquisition cost allocated to this product/region/month (GlobalMarket, ICE, IndexCo, exchange feeds, ESG providers).',
  cloud_cost_aws_usd            COMMENT 'AWS cloud spend allocated to this product/region/month (from the AWS Cost & Usage Report feed). For Legacy On-Prem products this also carries the folded-in on-prem hosting burden.',
  cloud_cost_azure_usd          COMMENT 'Azure cloud spend allocated to this product/region/month (from the Azure Cost Management export).',
  cloud_cost_gcp_usd            COMMENT 'GCP cloud spend allocated to this product/region/month (from the GCP Billing export).',
  cloud_cost_usd                COMMENT 'Total cloud + infrastructure cost (AWS + Azure + GCP, including the folded-in legacy on-prem hosting burden) allocated to this product/region/month.',
  onprem_cost_usd               COMMENT 'The legacy on-prem hosting burden allocated to this product/region/month (0 for Cloud-Native products). The share of infrastructure cost attributable to running on an un-modernized on-prem stack; the single biggest margin drag on Legacy On-Prem products.',
  infra_cost_usd                COMMENT 'Total infrastructure cost = cloud_cost_usd (includes the on-prem burden). Retained for compatibility.',
  personnel_cost_usd            COMMENT 'Fully-loaded Workday personnel cost (engineering, data ops, SRE, content ops) allocated to this product/region/month.',
  total_cost_usd                COMMENT 'Sum of content + cloud cost in USD (cost of goods sold, excludes personnel).',
  gross_margin_usd              COMMENT 'Revenue minus content and cloud cost in USD. Positive = profitable.',
  gross_margin_pct              COMMENT 'Gross margin percentage as a decimal (0.45 = 45%).',
  fully_loaded_cost_usd         COMMENT 'Total cost of ownership: content + cloud + personnel cost in USD.',
  operating_margin_usd          COMMENT 'Revenue minus fully-loaded TCO (content + cloud + personnel) in USD.',
  operating_margin_pct          COMMENT 'Fully-loaded operating margin as a decimal (0.55 = 55%). Lower than gross margin by the personnel load.',
  family_total_vendor_cost_usd  COMMENT 'Total content-vendor spend for the product family in this month, summed across all vendors.',
  family_num_active_vendors     COMMENT 'Count of distinct content vendors billing the product family in this month.'
)
COMMENT 'Product economics surface for the Beacon''s CFO Product P&L Genie space. One row per product × month × region.'
AS
WITH vendor_rollup AS (
  SELECT
    month,
    product_family,
    SUM(cost_usd) AS total_content_vendor_cost_usd,
    COUNT(DISTINCT vendor_name) AS num_active_vendors
  FROM `{CATALOG}`.`{GOLD}`.vendor_margin_attribution
  GROUP BY month, product_family
)
SELECT
  ppl.month, ppl.product_id, ppl.product_name, ppl.product_family, ppl.hosting_model, ppl.region,
  ppl.revenue_usd, ppl.content_cost_usd,
  ppl.cloud_cost_aws_usd, ppl.cloud_cost_azure_usd, ppl.cloud_cost_gcp_usd, ppl.cloud_cost_usd,
  ppl.onprem_cost_usd, ppl.infra_cost_usd, ppl.personnel_cost_usd, ppl.total_cost_usd,
  ppl.gross_margin_usd, ppl.gross_margin_pct,
  ppl.fully_loaded_cost_usd, ppl.operating_margin_usd, ppl.operating_margin_pct,
  vr.total_content_vendor_cost_usd AS family_total_vendor_cost_usd,
  vr.num_active_vendors            AS family_num_active_vendors
FROM `{CATALOG}`.`{GOLD}`.product_pl_monthly ppl
LEFT JOIN vendor_rollup vr
  ON vr.month = ppl.month AND vr.product_family = ppl.product_family
""")
print(f"  ✓ {CATALOG}.{GOLD}.genie_product_pl")

# COMMAND ----------

# MAGIC %md ## 2. `genie_usage_revenue`

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE VIEW `{CATALOG}`.`{GOLD}`.genie_usage_revenue (
  month                         COMMENT 'Calendar month of the usage window.',
  client_id                     COMMENT 'Internal client identifier.',
  client_name                   COMMENT 'Display name of the customer.',
  client_segment                COMMENT 'Customer segment: Bank, Insurer, Asset Manager, Hedge Fund, Corporate, Regulator, Audit Firm.',
  client_tier                   COMMENT 'Customer tier: Tier 1 (largest), Tier 2 (mid), Tier 3 (smallest).',
  client_region                 COMMENT 'Customer''s HQ region: NA, EMEA, APAC, LATAM.',
  account_manager               COMMENT 'Beacon''s account manager owning the customer relationship.',
  product_id                    COMMENT 'Beacon''s Analytics product identifier.',
  product_name                  COMMENT 'Beacon''s Analytics product display name.',
  product_family                COMMENT 'Product family grouping.',
  contract_id                   COMMENT 'Underlying contract identifier.',
  entitled_api_calls            COMMENT 'Monthly API call cap the customer is licensed for.',
  actual_api_calls              COMMENT 'Total API calls observed against the product this month.',
  successful_api_calls          COMMENT 'API calls that returned a 200 response.',
  blocked_overage_calls         COMMENT 'Calls rejected because they exceeded the entitlement.',
  utilization_pct               COMMENT 'Actual calls divided by entitled calls. >1.0 means overage.',
  overage_calls                 COMMENT 'Calls exceeding the entitlement (max(0, actual - entitled)).',
  price_per_call_usd            COMMENT 'Effective price per call implied by the contract ACV divided by entitlement.',
  leakage_revenue_usd           COMMENT 'Estimated unbilled revenue from overage = overage_calls * price_per_call_usd.',
  usage_status                  COMMENT 'Classification: Overage, Under-utilized, Normal.',
  renewal_status                COMMENT 'Contract status: Active, Up_For_Renewal, Renewed, Lost.',
  recognized_revenue_usd        COMMENT 'Revenue recognized for this client/product/month (the discounted contract amount that should be billed).',
  invoiced_amount_usd           COMMENT 'Amount actually billed to the customer for this client/product/month (from the invoicing/NetSuite feed).',
  billing_variance_usd          COMMENT 'invoiced_amount_usd - recognized_revenue_usd. Positive = over-billed (customer charged more than recognized); negative = under-billed.',
  reconciliation_status         COMMENT 'Revenue-assurance reconciliation: Aligned, Over-billed, Under-billed, Disputed, or Open.',
  discrepancy_reason            COMMENT 'Plain-language root cause of any billing discrepancy between recognized and invoiced — e.g. "Contract discount not applied on the automated invoice" for over-billed rows. NULL when Aligned. Use this to explain WHY a client is over- or under-billed.',
  overage_anomaly_score         COMMENT 'Score from the overage_anomaly_detector ML model. Higher = more anomalous.',
  is_anomaly_flagged_by_model   COMMENT 'Boolean: is this row flagged as anomalous by the ML model.',
  overage_model_run_id          COMMENT 'MLflow run ID for the model that produced this score.'
)
COMMENT 'Usage vs entitlement and revenue-leakage surface for the Beacon''s CFO Usage Genie space, with ML anomaly scores joined.'
AS
SELECT
  uve.month, uve.client_id, uve.client_name,
  uve.segment        AS client_segment,
  uve.tier           AS client_tier,
  uve.region         AS client_region,
  uve.account_manager,
  uve.product_id, uve.product_name, uve.product_family, uve.contract_id,
  uve.entitled_calls       AS entitled_api_calls,
  uve.actual_calls         AS actual_api_calls,
  uve.successful_calls     AS successful_api_calls,
  uve.blocked_overage_calls,
  uve.utilization_pct, uve.overage_calls,
  uve.price_per_call_usd, uve.leakage_revenue_usd,
  uve.usage_status, uve.renewal_status,
  ra.recognized_usd        AS recognized_revenue_usd,
  ra.invoiced_usd          AS invoiced_amount_usd,
  ra.billing_variance_usd,
  ra.reconciliation_status,
  ra.discrepancy_reason,
  oas.anomaly_score        AS overage_anomaly_score,
  oas.is_anomaly           AS is_anomaly_flagged_by_model,
  oas.model_run_id         AS overage_model_run_id
FROM `{CATALOG}`.`{GOLD}`.usage_vs_entitlement uve
LEFT JOIN `{CATALOG}`.`{GOLD}`.overage_anomaly_scores oas
  ON oas.client_id = uve.client_id
 AND oas.product_id = uve.product_id
 AND oas.month = uve.month
LEFT JOIN `{CATALOG}`.`{GOLD}`.revenue_assurance_monthly ra
  ON ra.client_id = uve.client_id
 AND ra.product_id = uve.product_id
 AND ra.month = uve.month
""")
print(f"  ✓ {CATALOG}.{GOLD}.genie_usage_revenue")

# COMMAND ----------

# MAGIC %md ## 3. `genie_renewal_strategy`

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE VIEW `{CATALOG}`.`{GOLD}`.genie_renewal_strategy (
  client_id                       COMMENT 'Internal client identifier.',
  client_name                     COMMENT 'Display name of the customer.',
  client_segment                  COMMENT 'Customer segment.',
  client_tier                     COMMENT 'Customer tier (size band).',
  client_region                   COMMENT 'Customer region.',
  account_manager                 COMMENT 'Owning Beacon''s account manager.',
  account_status                  COMMENT 'Account health: Active, At-Risk, Churned.',
  revenue_ttm_usd                 COMMENT 'Trailing-12-month recognized revenue from this client in USD.',
  content_cost_ttm_usd            COMMENT 'Trailing-12-month content cost allocated to this client.',
  infra_cost_ttm_usd              COMMENT 'Trailing-12-month infra cost allocated to this client.',
  support_cost_ttm_usd            COMMENT 'Trailing-12-month support cost (modeled at 2.2% of revenue).',
  sales_cost_ttm_usd              COMMENT 'Trailing-12-month sales cost (modeled at 5.5% of revenue).',
  total_cost_ttm_usd              COMMENT 'Total fully-loaded cost for the trailing 12 months.',
  net_margin_usd                  COMMENT 'Revenue minus total cost in USD (net margin).',
  net_margin_pct                  COMMENT 'Net margin as a decimal.',
  as_of_month                     COMMENT 'The month the TTM window ends.',
  predicted_churn_probability     COMMENT 'Probability (0–1) the client will churn at renewal, predicted by client_renewal_propensity model.',
  predicted_risk_band             COMMENT 'Banded prediction: Low, Moderate, High, Critical.',
  recommended_action              COMMENT 'Heuristic next-best action based on churn probability and usage pattern.',
  avg_utilization_pct             COMMENT 'Average entitlement utilization across the client''s products.',
  share_months_in_overage         COMMENT 'Fraction of observed months in which the client was in overage.',
  propensity_model_run_id         COMMENT 'MLflow run ID of the model that produced the propensity score.'
)
COMMENT 'Client profitability and renewal propensity surface for the Renewal Strategy Genie space.'
AS
SELECT
  cp.client_id, cp.client_name,
  cp.segment       AS client_segment,
  cp.tier          AS client_tier,
  cp.region        AS client_region,
  cp.account_manager, cp.account_status,
  cp.revenue_ttm_usd, cp.content_cost_ttm_usd, cp.infra_cost_ttm_usd,
  cp.support_cost_ttm_usd, cp.sales_cost_ttm_usd, cp.total_cost_ttm_usd,
  cp.net_margin_usd, cp.net_margin_pct, cp.as_of_month,
  cps.churn_probability     AS predicted_churn_probability,
  cps.risk_band             AS predicted_risk_band,
  cps.recommended_action,
  cps.avg_utilization       AS avg_utilization_pct,
  cps.share_overage         AS share_months_in_overage,
  cps.model_run_id          AS propensity_model_run_id
FROM `{CATALOG}`.`{GOLD}`.client_profitability cp
LEFT JOIN `{CATALOG}`.`{GOLD}`.client_propensity_scores cps
  ON cps.client_id = cp.client_id
""")
print(f"  ✓ {CATALOG}.{GOLD}.genie_renewal_strategy")

# COMMAND ----------

# MAGIC %md ## Verify

# COMMAND ----------

display(spark.sql(f"""
SELECT table_name
FROM `{CATALOG}`.information_schema.views
WHERE table_schema = '{GOLD}'
  AND table_name LIKE 'genie_%'
ORDER BY table_name
"""))

# COMMAND ----------

dbutils.notebook.exit(f"OK: 3 Genie semantic views created under {CATALOG}.{GOLD}.genie_*")
