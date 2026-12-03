-- Cross-Rail Activity Dashboard
-- Customers moving money across multiple payment rails (AML signal)
-- Parameterized by: @date_start, @date_end
USE CATALOG tokenized_deposits_demo;
USE SCHEMA gold;

-- Cross-rail activity detail: customer, window, amounts, rails involved
SELECT
  customer_id,
  customer_name,
  window_start,
  window_end,
  elapsed_minutes,
  tokenized_amount,
  traditional_amount,
  total_amount,
  rails_used,
  wallet_count,
  alert_id
FROM cross_rail_activity
WHERE window_start >= CAST('2026-08-16' AS DATE)
  AND window_end < CAST('2026-09-16' AS DATE)
ORDER BY elapsed_minutes ASC, total_amount DESC;

-- Cross-rail activity summary by customer
SELECT
  customer_id,
  customer_name,
  COUNT(*) AS activity_window_count,
  SUM(total_amount) AS total_amount_moved,
  SUM(tokenized_amount) AS total_tokenized,
  SUM(traditional_amount) AS total_traditional,
  AVG(elapsed_minutes) AS avg_window_minutes,
  MAX(elapsed_minutes) AS max_window_minutes,
  COUNT(DISTINCT alert_id) AS related_alerts
FROM cross_rail_activity
WHERE window_start >= CAST('2026-08-16' AS DATE)
  AND window_end < CAST('2026-09-16' AS DATE)
GROUP BY customer_id, customer_name
ORDER BY total_amount_moved DESC;

-- Cross-rail activity joined with AML alerts
SELECT
  cra.customer_id,
  cra.customer_name,
  cra.window_start,
  cra.window_end,
  cra.elapsed_minutes,
  cra.total_amount,
  cra.rails_used,
  aa.alert_id,
  aa.aml_risk_score,
  aa.risk_band,
  aa.rules_triggered
FROM cross_rail_activity cra
LEFT JOIN aml_alerts aa ON cra.alert_id = aa.alert_id
WHERE cra.window_start >= CAST('2026-08-16' AS DATE)
  AND cra.window_end < CAST('2026-09-16' AS DATE)
ORDER BY cra.total_amount DESC, cra.window_start DESC;
