-- Silver: conformed views (cleansing story for demo — swap for SCD / DQ jobs as needed)

CREATE OR REPLACE VIEW fpa_demo_v2.silver.v_card_spend_conformed AS
SELECT
  ingest_date,
  trim(lob) AS lob,
  CAST(spend_usd AS DOUBLE) AS spend_usd,
  CAST(interchange_yield_pct AS DOUBLE) AS interchange_yield_pct,
  source_system
FROM fpa_demo_v2.bronze.processor_card_spend_daily;

CREATE OR REPLACE VIEW fpa_demo_v2.silver.v_pnl_lines_conformed AS
SELECT
  as_of_date,
  trim(lob) AS lob,
  trim(line_item) AS line_item,
  CAST(actual_usd AS DOUBLE) AS actual_usd,
  CAST(plan_usd AS DOUBLE) AS plan_usd,
  source_system
FROM fpa_demo_v2.bronze.gl_pnl_extract_daily;

CREATE OR REPLACE VIEW fpa_demo_v2.silver.v_channel_funnel_conformed AS
SELECT
  week_start,
  trim(channel) AS channel,
  applications,
  booked_accounts,
  active_accounts,
  CAST(new_account_spend_usd AS DOUBLE) AS new_account_spend_usd,
  CAST(cpa_actual_usd AS DOUBLE) AS cpa_actual_usd,
  CAST(cpa_plan_usd AS DOUBLE) AS cpa_plan_usd,
  source_system
FROM fpa_demo_v2.bronze.channel_acquisition_weekly;
