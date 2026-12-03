-- AML Dashboard
-- Transaction monitoring alerts and risk assessment view
-- Parameterized by: @risk_band (all by default), @customer_id (optional)
USE CATALOG tokenized_deposits_demo;
USE SCHEMA gold;

-- AML alerts with full context: triggered rules, amounts, rail mix, narrative
SELECT
  alert_id,
  customer_id,
  customer_name,
  event_timestamp,
  aml_risk_score,
  risk_band,
  rules_triggered,
  total_amount,
  rail_mix,
  cross_rail,
  transaction_ids,
  narrative
FROM aml_alerts
WHERE event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE)
ORDER BY
  CASE risk_band
    WHEN 'CRITICAL' THEN 1
    WHEN 'HIGH' THEN 2
    WHEN 'MEDIUM' THEN 3
    WHEN 'LOW' THEN 4
    ELSE 5
  END,
  event_timestamp DESC;

-- Customer risk summary (rolling 30-day)
SELECT
  customer_id,
  customer_name,
  country,
  risk_rating,
  kyc_status,
  aml_risk_score,
  risk_band,
  alert_count,
  critical_alert_count,
  cross_rail_flag,
  txn_count_30d,
  total_volume_30d,
  tokenized_volume_30d,
  traditional_volume_30d
FROM customer_risk_360
ORDER BY aml_risk_score DESC;
