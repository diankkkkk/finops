-- Semantic layer: 12 gold metric views for Genie and executive analytics
-- Genie's ontology queries these views for natural-language question answering.
-- Each is idempotent CREATE OR REPLACE VIEW.
USE CATALOG tokenized_deposits_demo;
USE SCHEMA gold;

-- ============================================================
-- Volume Metrics
-- ============================================================

CREATE OR REPLACE VIEW gold.mv_total_payment_volume AS
SELECT
  CAST('2026-09-15' AS DATE) AS metric_date,
  SUM(amount) AS total_volume
FROM gold.transaction_360
WHERE event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE);

COMMENT ON VIEW gold.mv_total_payment_volume IS 'Aggregate payment volume across all rails (SWIFT, FEDWIRE, ACH, TOKENIZED) over the 30-day window.';

CREATE OR REPLACE VIEW gold.mv_tokenized_payment_volume AS
SELECT
  CAST('2026-09-15' AS DATE) AS metric_date,
  SUM(amount) AS tokenized_volume
FROM gold.transaction_360
WHERE rail = 'TOKENIZED'
  AND event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE);

COMMENT ON VIEW gold.mv_tokenized_payment_volume IS 'Tokenized-deposit payment volume over the 30-day window.';

CREATE OR REPLACE VIEW gold.mv_traditional_payment_volume AS
SELECT
  CAST('2026-09-15' AS DATE) AS metric_date,
  SUM(amount) AS traditional_volume
FROM gold.transaction_360
WHERE rail IN ('SWIFT', 'FEDWIRE', 'ACH')
  AND event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE);

COMMENT ON VIEW gold.mv_traditional_payment_volume IS 'Traditional-rail payment volume (SWIFT+FEDWIRE+ACH) over the 30-day window.';

CREATE OR REPLACE VIEW gold.mv_tokenized_share_of_volume AS
SELECT
  CAST('2026-09-15' AS DATE) AS metric_date,
  COALESCE(tokenized_vol / NULLIF(total_vol, 0), 0) AS tokenized_share
FROM (
  SELECT
    SUM(CASE WHEN rail = 'TOKENIZED' THEN amount ELSE 0 END) AS tokenized_vol,
    SUM(amount) AS total_vol
  FROM gold.transaction_360
  WHERE event_timestamp >= CAST('2026-08-16' AS DATE)
    AND event_timestamp < CAST('2026-09-16' AS DATE)
);

COMMENT ON VIEW gold.mv_tokenized_share_of_volume IS 'Tokenized volume as a percentage of total payment volume.';

-- ============================================================
-- Wallet & Activity Metrics
-- ============================================================

CREATE OR REPLACE VIEW gold.mv_active_wallets AS
SELECT
  CAST('2026-09-15' AS DATE) AS metric_date,
  COUNT(DISTINCT wallet) AS active_wallet_count
FROM gold.transaction_360
WHERE wallet IS NOT NULL
  AND event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE);

COMMENT ON VIEW gold.mv_active_wallets IS 'Count of unique wallets with activity over the 30-day window.';

-- ============================================================
-- AML Alert Metrics
-- ============================================================

CREATE OR REPLACE VIEW gold.mv_aml_alert_count AS
SELECT
  CAST('2026-09-15' AS DATE) AS metric_date,
  COUNT(alert_id) AS alert_count
FROM gold.aml_alerts
WHERE event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE);

COMMENT ON VIEW gold.mv_aml_alert_count IS 'Total count of AML alerts (all risk bands) over the 30-day window.';

CREATE OR REPLACE VIEW gold.mv_critical_aml_alert_count AS
SELECT
  CAST('2026-09-15' AS DATE) AS metric_date,
  COUNT(alert_id) AS critical_alert_count
FROM gold.aml_alerts
WHERE risk_band = 'CRITICAL'
  AND event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE);

COMMENT ON VIEW gold.mv_critical_aml_alert_count IS 'Count of CRITICAL AML alerts (aml_risk_score >= 80) over the 30-day window.';

CREATE OR REPLACE VIEW gold.mv_cross_rail_alert_count AS
SELECT
  CAST('2026-09-15' AS DATE) AS metric_date,
  COUNT(alert_id) AS cross_rail_alert_count
FROM gold.aml_alerts
WHERE cross_rail = TRUE
  AND event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE);

COMMENT ON VIEW gold.mv_cross_rail_alert_count IS 'Count of AML alerts triggered by cross-rail activity over the 30-day window.';

-- ============================================================
-- Reconciliation Metrics
-- ============================================================

CREATE OR REPLACE VIEW gold.mv_reconciliation_rate AS
SELECT
  CAST('2026-09-15' AS DATE) AS metric_date,
  COALESCE(
    SUM(CASE WHEN reconciliation_status = 'MATCHED' THEN 1 ELSE 0 END) /
    NULLIF(COUNT(*), 0),
    0
  ) AS reconciliation_rate
FROM gold.reconciliation_status
WHERE event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE);

COMMENT ON VIEW gold.mv_reconciliation_rate IS 'Reconciliation rate: MATCHED transactions / total eligible (tokenized) transactions.';

CREATE OR REPLACE VIEW gold.mv_reconciliation_exception_value AS
SELECT
  CAST('2026-09-15' AS DATE) AS metric_date,
  SUM(COALESCE(exception_value, 0)) AS total_exception_value
FROM gold.reconciliation_status
WHERE reconciliation_status != 'MATCHED'
  AND event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE);

COMMENT ON VIEW gold.mv_reconciliation_exception_value IS 'Total notional value of reconciliation exceptions (failed, mismatched, duplicate).';

-- ============================================================
-- Liquidity Metrics
-- ============================================================

CREATE OR REPLACE VIEW gold.mv_current_liquidity AS
SELECT
  CAST('2026-09-15' AS DATE) AS metric_date,
  SUM(current_liquidity) AS total_liquidity
FROM gold.liquidity_positions
WHERE as_of_date = CAST('2026-09-15' AS DATE);

COMMENT ON VIEW gold.mv_current_liquidity IS 'Total current available liquidity across all bank locations and currencies.';

CREATE OR REPLACE VIEW gold.mv_tokenized_liquidity_outflow AS
SELECT
  CAST('2026-09-15' AS DATE) AS metric_date,
  SUM(COALESCE(tokenized_outflows, 0)) AS total_tokenized_outflow
FROM gold.liquidity_positions
WHERE as_of_date = CAST('2026-09-15' AS DATE);

COMMENT ON VIEW gold.mv_tokenized_liquidity_outflow IS 'Tokenized outflows aggregated across all bank locations and currencies.';
