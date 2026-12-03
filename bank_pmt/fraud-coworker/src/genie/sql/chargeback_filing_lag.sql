WITH lags AS (
  SELECT datediff(d.chargeback_filing_date, CAST(a.request_timestamp AS DATE)) AS days_to_chargeback
  FROM ${catalog}.dispute.dispute_case d
  JOIN ${catalog}.transaction.authorization a ON a.authorization_id = d.authorization_id AND a.payment_txn_id = d.payment_txn_id
  WHERE a.auth_status = 'approved' AND d.dispute_type = 'fraud'
)
SELECT CASE WHEN days_to_chargeback <= 30 THEN '0-30 days' WHEN days_to_chargeback <= 60 THEN '31-60 days' WHEN days_to_chargeback <= 90 THEN '61-90 days' ELSE '91+ days' END AS filing_lag_bucket,
       COUNT(*) AS fraud_chargebacks, percentile_approx(days_to_chargeback, 0.5) AS median_days_to_chargeback
FROM lags GROUP BY filing_lag_bucket ORDER BY MIN(days_to_chargeback)
