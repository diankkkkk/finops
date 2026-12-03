-- Genie Example SQL — Verified queries for 10+ hardest questions
-- Reference these when validating Genie's natural-language-to-SQL translation
USE CATALOG tokenized_deposits_demo;
USE SCHEMA gold;

-- ============================================================
-- 1. Everything about Acme's $50M transaction (0xSIBOSDEMO001)
-- ============================================================
-- Genie Q: "Tell me everything about transaction 0xSIBOSDEMO001"
SELECT
  t.transaction_id,
  t.event_timestamp,
  t.rail,
  t.customer_name,
  t.amount,
  t.currency,
  t.wallet,
  t.account,
  t.source_country,
  t.destination_country,
  t.customer_risk,
  t.kyc_status,
  t.aml_risk_score,
  CASE
    WHEN t.aml_risk_score < 30 THEN 'LOW'
    WHEN t.aml_risk_score < 60 THEN 'MEDIUM'
    WHEN t.aml_risk_score < 80 THEN 'HIGH'
    ELSE 'CRITICAL'
  END AS aml_band,
  t.sanctions_score,
  t.liquidity_impact,
  t.reconciliation_status,
  r.blockchain_status,
  r.core_status,
  r.exception_value
FROM transaction_360 t
LEFT JOIN reconciliation_status r ON t.transaction_id = r.transaction_id
WHERE t.transaction_id = '0xSIBOSDEMO001';

-- ============================================================
-- 2. Why is Nova Shipping CRITICAL? (rules + narrative)
-- ============================================================
-- Genie Q: "Why did Nova Shipping trigger a CRITICAL alert?"
SELECT
  a.alert_id,
  a.customer_name,
  a.event_timestamp,
  a.aml_risk_score,
  a.risk_band,
  a.rules_triggered,
  a.total_amount,
  a.rail_mix,
  a.cross_rail,
  a.narrative,
  c.window_start,
  c.window_end,
  c.elapsed_minutes,
  c.tokenized_amount,
  c.traditional_amount,
  c.rails_used,
  c.wallet_count
FROM aml_alerts a
LEFT JOIN cross_rail_activity c ON a.alert_id = c.alert_id
WHERE a.customer_name = 'Nova Shipping Ltd' AND a.risk_band = 'CRITICAL';

-- ============================================================
-- 3. Why did Singapore liquidity fall and was activity suspicious?
-- ============================================================
-- Genie Q: "Why did Singapore liquidity fall and was any activity suspicious?"
-- Part A: Liquidity trend for Singapore USD
SELECT
  as_of_date,
  bank_location,
  currency,
  opening_liquidity,
  traditional_inflows,
  traditional_outflows,
  tokenized_inflows,
  tokenized_outflows,
  current_liquidity,
  (opening_liquidity - current_liquidity) AS liquidity_delta
FROM liquidity_positions
WHERE bank_location = 'Singapore' AND currency = 'USD'
ORDER BY as_of_date DESC;

-- Part B: All transactions affecting Singapore USD liquidity (largest movers first)
SELECT
  t.transaction_id,
  t.event_timestamp,
  t.customer_name,
  t.rail,
  t.amount,
  t.liquidity_impact,
  a.alert_id,
  a.risk_band,
  a.aml_risk_score,
  a.rules_triggered
FROM transaction_360 t
LEFT JOIN aml_alerts a ON t.customer_id = a.customer_id
WHERE t.currency = 'USD'
  AND DATE(t.event_timestamp) = CAST('2026-09-15' AS DATE)
ORDER BY ABS(t.liquidity_impact) DESC;

-- ============================================================
-- 4. Cross-rail activity by customer (show potential layering)
-- ============================================================
-- Genie Q: "Which customers exhibited cross-rail behavior?"
SELECT
  c.customer_id,
  c.customer_name,
  COUNT(DISTINCT cra.window_start) AS pattern_count,
  SUM(cra.total_amount) AS total_amount_cross_rail,
  SUM(cra.tokenized_amount) AS total_tokenized,
  SUM(cra.traditional_amount) AS total_traditional,
  COUNT(DISTINCT cra.alert_id) AS related_alerts,
  STRING_AGG(DISTINCT cra.rails_used, ' | ') AS rails_combinations
FROM customer_risk_360 c
LEFT JOIN cross_rail_activity cra ON c.customer_id = cra.customer_id
GROUP BY c.customer_id, c.customer_name
HAVING COUNT(DISTINCT cra.window_start) > 0
ORDER BY SUM(cra.total_amount) DESC;

-- ============================================================
-- 5. Reconciliation exceptions: which are critical?
-- ============================================================
-- Genie Q: "What failed to reconcile and why?"
SELECT
  r.transaction_id,
  r.event_timestamp,
  r.reconciliation_status,
  r.blockchain_status,
  r.core_status,
  r.amount,
  r.exception_value,
  t.customer_name,
  t.aml_risk_score,
  t.rail
FROM reconciliation_status r
JOIN transaction_360 t ON r.transaction_id = t.transaction_id
WHERE r.reconciliation_status != 'MATCHED'
ORDER BY r.exception_value DESC;

-- ============================================================
-- 6. AML rules breakdown: which rule fires most often?
-- ============================================================
-- Genie Q: "Which AML rules are triggering the most alerts?"
-- Note: This requires parsing the comma-separated rules_triggered field
SELECT
  -- Explode rules_triggered (manual parsing for Databricks SQL)
  TRIM(rule_code) AS rule_code,
  COUNT(*) AS alert_count,
  COUNT(DISTINCT a.customer_id) AS affected_customers,
  SUM(a.aml_risk_score) / COUNT(*) AS avg_score,
  COUNT(CASE WHEN a.risk_band = 'CRITICAL' THEN 1 END) AS critical_count
FROM aml_alerts a
LATERAL VIEW EXPLODE(SPLIT(a.rules_triggered, ',')) AS rule_code
WHERE a.event_timestamp >= CAST('2026-08-16' AS DATE)
  AND a.event_timestamp < CAST('2026-09-16' AS DATE)
GROUP BY rule_code
ORDER BY alert_count DESC;

-- ============================================================
-- 7. Customer risk profile: LOW vs MEDIUM vs HIGH vs CRITICAL
-- ============================================================
-- Genie Q: "How many customers are in each risk band?"
SELECT
  cr.risk_band,
  COUNT(DISTINCT cr.customer_id) AS customer_count,
  SUM(cr.alert_count) AS total_alerts,
  SUM(cr.critical_alert_count) AS total_critical,
  SUM(cr.total_volume_30d) AS total_volume_30d,
  AVG(cr.aml_risk_score) AS avg_aml_score,
  COUNT(CASE WHEN cr.cross_rail_flag = TRUE THEN 1 END) AS cross_rail_customers
FROM customer_risk_360 cr
GROUP BY cr.risk_band
ORDER BY
  CASE cr.risk_band
    WHEN 'CRITICAL' THEN 1
    WHEN 'HIGH' THEN 2
    WHEN 'MEDIUM' THEN 3
    WHEN 'LOW' THEN 4
  END;

-- ============================================================
-- 8. Top customers by AML risk (30-day rolling)
-- ============================================================
-- Genie Q: "Which customers have the highest AML risk?"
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
ORDER BY aml_risk_score DESC
LIMIT 20;

-- ============================================================
-- 9. Liquidity stress: which locations are tightest?
-- ============================================================
-- Genie Q: "Which bank location has the least liquidity?"
SELECT
  bank_location,
  as_of_date,
  SUM(current_liquidity) AS total_liquidity,
  SUM(traditional_inflows) AS total_trad_in,
  SUM(traditional_outflows) AS total_trad_out,
  SUM(tokenized_inflows) AS total_tok_in,
  SUM(tokenized_outflows) AS total_tok_out,
  ROUND(
    SUM(tokenized_outflows) / NULLIF(SUM(current_liquidity), 0) * 100,
    2
  ) AS tok_outflow_pct_of_liquidity
FROM liquidity_positions
WHERE as_of_date = CAST('2026-09-15' AS DATE)
GROUP BY bank_location, as_of_date
ORDER BY total_liquidity ASC;

-- ============================================================
-- 10. Executive summary: daily KPI snapshot
-- ============================================================
-- Genie Q: "What are today's headline metrics?"
SELECT
  metric_date,
  ROUND(tokenized_volume, 2) AS tokenized_volume_m,
  ROUND(traditional_volume, 2) AS traditional_volume_m,
  ROUND(total_volume, 2) AS total_volume_m,
  ROUND(tokenized_share * 100, 2) AS tokenized_share_pct,
  tokenized_txn_count,
  traditional_txn_count,
  active_wallets,
  aml_alerts,
  critical_aml_alerts,
  cross_rail_alerts,
  recon_exceptions,
  ROUND(reconciliation_rate * 100, 2) AS reconciliation_rate_pct,
  ROUND(recon_exception_value, 2) AS recon_exception_value_m
FROM executive_metrics
WHERE metric_date = CAST('2026-09-15' AS DATE);

-- ============================================================
-- Validation Queries (Run these to verify data exists)
-- ============================================================

-- Verify Acme 0xSIBOSDEMO001 exists and reconciles
SELECT COUNT(*) AS acme_txn_count
FROM transaction_360
WHERE transaction_id = '0xSIBOSDEMO001' AND reconciliation_status = 'MATCHED';

-- Verify Nova Shipping CRITICAL alert exists
SELECT COUNT(*) AS nova_critical_count
FROM aml_alerts
WHERE customer_name = 'Nova Shipping Ltd' AND risk_band = 'CRITICAL';

-- Verify cross-rail activity for Nova
SELECT COUNT(*) AS nova_cross_rail_count
FROM cross_rail_activity
WHERE customer_name = 'Nova Shipping Ltd';

-- Verify liquidity positions exist
SELECT COUNT(DISTINCT bank_location) AS location_count
FROM liquidity_positions
WHERE as_of_date = CAST('2026-09-15' AS DATE);

-- Verify reconciliation exceptions
SELECT reconciliation_status, COUNT(*) AS count
FROM reconciliation_status
WHERE event_timestamp >= CAST('2026-08-16' AS DATE) AND event_timestamp < CAST('2026-09-16' AS DATE)
GROUP BY reconciliation_status;
