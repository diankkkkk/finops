-- Reconciliation Dashboard
-- Cross-ledger reconciliation status and exceptions
-- Parameterized by: @reconciliation_status (optional), @date_start, @date_end
USE CATALOG tokenized_deposits_demo;
USE SCHEMA gold;

-- Reconciliation detail: all transactions with status and exception amounts
SELECT
  transaction_id,
  tx_hash,
  payment_id,
  event_timestamp,
  amount,
  currency,
  blockchain_status,
  core_status,
  reconciliation_status,
  exception_value,
  CASE
    WHEN reconciliation_status = 'MATCHED' THEN 0
    ELSE exception_value
  END AS exception_value_indicator
FROM reconciliation_status
WHERE event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE)
ORDER BY event_timestamp DESC;

-- Reconciliation summary by status
SELECT
  reconciliation_status,
  COUNT(*) AS transaction_count,
  SUM(amount) AS total_amount,
  SUM(CASE WHEN reconciliation_status = 'MATCHED' THEN 0 ELSE exception_value END) AS exception_value
FROM reconciliation_status
WHERE event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE)
GROUP BY reconciliation_status
ORDER BY transaction_count DESC;

-- Reconciliation rate (daily)
SELECT
  DATE(event_timestamp) AS date,
  COUNT(*) AS total_transactions,
  SUM(CASE WHEN reconciliation_status = 'MATCHED' THEN 1 ELSE 0 END) AS matched_count,
  ROUND(
    SUM(CASE WHEN reconciliation_status = 'MATCHED' THEN 1 ELSE 0 END) /
    NULLIF(COUNT(*), 0) * 100,
    2
  ) AS reconciliation_rate_pct,
  SUM(CASE WHEN reconciliation_status != 'MATCHED' THEN exception_value ELSE 0 END) AS daily_exception_value
FROM reconciliation_status
WHERE event_timestamp >= CAST('2026-08-16' AS DATE)
  AND event_timestamp < CAST('2026-09-16' AS DATE)
GROUP BY DATE(event_timestamp)
ORDER BY date DESC;
