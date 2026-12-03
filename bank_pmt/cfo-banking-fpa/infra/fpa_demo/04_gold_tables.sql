-- Gold: application-facing curated tables (Delta). App reads primarily from gold.*

CREATE OR REPLACE TABLE fpa_demo_v2.gold.assumption_register (
  assumption_id STRING,
  lob STRING,
  metric_name STRING,
  category STRING,
  period_label STRING,
  value_num DOUBLE,
  unit STRING,
  rationale STRING,
  submitted_by STRING,
  contributor_team STRING,
  submitted_at TIMESTAMP,
  locked BOOLEAN,
  locked_at TIMESTAMP,
  locked_by STRING
) USING DELTA;

CREATE OR REPLACE TABLE fpa_demo_v2.gold.performance_vs_forecast (
  lob STRING,
  metric_name STRING,
  period_label STRING,
  forecast_value DOUBLE,
  actual_value DOUBLE,
  unit STRING,
  velocity_note STRING,
  status STRING,
  downstream_impact STRING,
  recommended_action STRING,
  ai_recommendation STRING
) USING DELTA;

CREATE OR REPLACE TABLE fpa_demo_v2.gold.forecast_output_kpis (
  kpi_name STRING,
  display_order INT,
  value_usd DOUBLE,
  plan_usd DOUBLE,
  delta_pct DOUBLE,
  as_of_date DATE,
  forecast_usd DOUBLE,
  variance_why STRING
) USING DELTA;

CREATE OR REPLACE TABLE fpa_demo_v2.gold.pnl_actuals_vs_plan (
  lob STRING,
  line_item STRING,
  period_label STRING,
  actual_usd DOUBLE,
  plan_usd DOUBLE,
  variance_pct DOUBLE,
  display_order INT,
  forecast_usd DOUBLE,
  ai_insight_why STRING
) USING DELTA;

CREATE OR REPLACE TABLE fpa_demo_v2.gold.key_assumption_bridge (
  lob STRING,
  category STRING,
  metric_name STRING,
  assumed_value DOUBLE,
  actual_value DOUBLE,
  unit STRING,
  variance_pct DOUBLE,
  ni_impact_usd DOUBLE,
  period_label STRING,
  variance_comment STRING,
  recommended_action STRING,
  ai_recommendation STRING
) USING DELTA;

CREATE OR REPLACE TABLE fpa_demo_v2.gold.channel_funnel (
  week_start DATE,
  channel STRING,
  applications BIGINT,
  booked_accounts BIGINT,
  active_accounts BIGINT,
  new_account_spend_usd DOUBLE,
  cpa_plan_usd DOUBLE,
  cpa_actual_usd DOUBLE,
  app_to_book_pct DOUBLE,
  book_to_active_pct DOUBLE
) USING DELTA;

CREATE OR REPLACE TABLE fpa_demo_v2.gold.channel_alerts (
  severity STRING,
  title STRING,
  body STRING,
  recommended_action STRING,
  sort_order INT,
  channel STRING,
  rule_id STRING,
  rule_threshold STRING
) USING DELTA;
