-- Executive Overview Dashboard
-- High-level KPIs for management review and decision-making
-- Parameters: @metric_date (default: 2026-09-15)
USE CATALOG tokenized_deposits_demo;
USE SCHEMA gold;

-- Executive summary view: daily metrics snapshot
SELECT
  metric_date,
  tokenized_volume,
  traditional_volume,
  total_volume,
  ROUND(COALESCE(tokenized_share, 0) * 100, 2) AS tokenized_share_pct,
  tokenized_txn_count,
  traditional_txn_count,
  tokenized_txn_count + traditional_txn_count AS total_txn_count,
  active_wallets,
  aml_alerts,
  critical_aml_alerts,
  cross_rail_alerts,
  recon_exceptions,
  ROUND(COALESCE(reconciliation_rate, 0) * 100, 2) AS reconciliation_rate_pct,
  recon_exception_value
FROM executive_metrics
WHERE metric_date = CAST('2026-09-15' AS DATE)
ORDER BY metric_date DESC;
