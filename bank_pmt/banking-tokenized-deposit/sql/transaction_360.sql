-- Transaction 360 Dashboard
-- Complete view of all financial events with banking context
-- Parameterized by: @rail (all rails by default), @customer_id (optional), @date_start, @date_end
USE CATALOG tokenized_deposits_demo;
USE SCHEMA gold;

-- All transactions with full context: customer, AML risk, sanctions, liquidity, reconciliation
SELECT
  transaction_id,
  event_timestamp,
  rail,
  customer_id,
  customer_name,
  counterparty,
  amount,
  currency,
  wallet,
  account,
  source_country,
  destination_country,
  customer_risk,
  kyc_status,
  aml_risk_score,
  CASE
    WHEN aml_risk_score < 30 THEN 'LOW'
    WHEN aml_risk_score < 60 THEN 'MEDIUM'
    WHEN aml_risk_score < 80 THEN 'HIGH'
    ELSE 'CRITICAL'
  END AS aml_band,
  sanctions_score,
  liquidity_impact,
  reconciliation_status
FROM transaction_360
WHERE event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE)
ORDER BY event_timestamp DESC, transaction_id
LIMIT 10000;
