-- Bronze: synthetic landing-area tables (replace with Auto Loader / batch ingest in production)

CREATE OR REPLACE TABLE fpa_demo_v2.bronze.processor_card_spend_daily (
  ingest_date DATE,
  lob STRING,
  spend_usd DECIMAL(18,2),
  interchange_yield_pct DECIMAL(10,4),
  source_system STRING
) USING DELTA;

CREATE OR REPLACE TABLE fpa_demo_v2.bronze.gl_pnl_extract_daily (
  as_of_date DATE,
  lob STRING,
  line_item STRING,
  actual_usd DECIMAL(18,2),
  plan_usd DECIMAL(18,2),
  source_system STRING
) USING DELTA;

CREATE OR REPLACE TABLE fpa_demo_v2.bronze.channel_acquisition_weekly (
  week_start DATE,
  channel STRING,
  applications BIGINT,
  booked_accounts BIGINT,
  active_accounts BIGINT,
  new_account_spend_usd DECIMAL(18,2),
  cpa_actual_usd DECIMAL(18,2),
  cpa_plan_usd DECIMAL(18,2),
  source_system STRING
) USING DELTA;

CREATE OR REPLACE TABLE fpa_demo_v2.bronze.macro_rate_daily (
  as_of_date DATE,
  series STRING,
  value_pct DECIMAL(10,4),
  source STRING
) USING DELTA;
