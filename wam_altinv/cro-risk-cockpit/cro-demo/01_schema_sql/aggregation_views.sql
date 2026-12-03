-- Materialized views over position_var_history for hot aggregation paths.
-- Each MV pre-aggregates a common slice so dashboard / chat queries stay
-- sub-100ms even as position history scales.
--
-- Run with:
--   databricks api post /api/2.0/sql/statements/ --profile fevm-suresh \
--     --json "$(jq -n --rawfile q sql/materialized_views.sql --arg wh cf2f0bfeff1b2c61 \
--               '{statement:$q,warehouse_id:$wh,wait_timeout:"50s"}')"
--
-- Or paste each CREATE statement individually into the SQL editor.

-- VaR by sector (daily)
CREATE OR REPLACE VIEW
  serverless_stable_suresh_catalog.global_risk_cockpit.mv_var_by_sector_daily
AS
SELECT
  fund_id,
  sector,
  calc_date,
  COUNT(*)                                   AS n_positions,
  ROUND(SUM(var_contribution), 2)            AS var_95,
  ROUND(SUM(var_contribution) * 1.55, 2)     AS var_99,
  ROUND(SUM(var_contribution) * 1.25, 2)     AS es_975,
  ROUND(SUM(market_value), 2)                AS total_mv
FROM serverless_stable_suresh_catalog.global_risk_cockpit.position_var_history
GROUP BY fund_id, sector, calc_date;

-- VaR by issuer_type (daily) — for credit-book "Sovereign vs Corporate vs Bank" cuts
CREATE OR REPLACE VIEW
  serverless_stable_suresh_catalog.global_risk_cockpit.mv_var_by_issuer_type_daily
AS
SELECT
  fund_id,
  issuer_type,
  calc_date,
  COUNT(*)                                   AS n_positions,
  ROUND(SUM(var_contribution), 2)            AS var_95,
  ROUND(SUM(var_contribution) * 1.25, 2)     AS es_975,
  ROUND(SUM(dv01), 2)                        AS total_dv01,
  ROUND(SUM(cs01), 2)                        AS total_cs01,
  ROUND(SUM(market_value), 2)                AS total_mv
FROM serverless_stable_suresh_catalog.global_risk_cockpit.position_var_history
WHERE issuer_type IS NOT NULL
GROUP BY fund_id, issuer_type, calc_date;

-- VaR by rating (daily) — supports IG vs HY bucketing downstream
CREATE OR REPLACE VIEW
  serverless_stable_suresh_catalog.global_risk_cockpit.mv_var_by_rating_daily
AS
SELECT
  fund_id,
  rating,
  CASE
    WHEN rating IN ('AAA','AA+','AA','AA-','A+','A','A-','BBB+','BBB','BBB-')
      THEN 'Investment Grade'
    WHEN rating IN ('BB+','BB','BB-','B+','B','B-','CCC+','CCC','CCC-','CC','C','D')
      THEN 'High Yield'
    ELSE 'Unrated / Other'
  END AS rating_bucket,
  calc_date,
  COUNT(*)                                   AS n_positions,
  ROUND(SUM(var_contribution), 2)            AS var_95,
  ROUND(SUM(cs01), 2)                        AS total_cs01
FROM serverless_stable_suresh_catalog.global_risk_cockpit.position_var_history
GROUP BY fund_id, rating, calc_date;

-- DV01 by currency (daily) — multi-currency rates books
CREATE OR REPLACE VIEW
  serverless_stable_suresh_catalog.global_risk_cockpit.mv_dv01_by_currency_daily
AS
SELECT
  fund_id,
  currency,
  calc_date,
  COUNT(*)                                   AS n_positions,
  ROUND(SUM(dv01), 2)                        AS total_dv01,
  ROUND(SUM(market_value), 2)                AS total_mv
FROM serverless_stable_suresh_catalog.global_risk_cockpit.position_var_history
WHERE dv01 IS NOT NULL AND currency IS NOT NULL
GROUP BY fund_id, currency, calc_date;

-- CS01 by issuer (daily) — credit concentration
CREATE OR REPLACE VIEW
  serverless_stable_suresh_catalog.global_risk_cockpit.mv_cs01_by_issuer_daily
AS
SELECT
  fund_id,
  issuer,
  issuer_type,
  calc_date,
  COUNT(*)                                   AS n_positions,
  ROUND(SUM(cs01), 2)                        AS total_cs01,
  ROUND(SUM(market_value), 2)                AS total_mv
FROM serverless_stable_suresh_catalog.global_risk_cockpit.position_var_history
WHERE cs01 IS NOT NULL AND issuer IS NOT NULL
GROUP BY fund_id, issuer, issuer_type, calc_date;
