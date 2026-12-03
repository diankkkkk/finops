-- S2 IPS checklist for the duration sleeve: rule + actual + breached (DURATION_BAND breached).
WITH m AS (
  SELECT ABS(duration_vs_bench_yrs) AS dur, tracking_error_bps AS te
  FROM state_street_demo_catalog.fi_demo.strategy_metrics_daily
  WHERE strategy_id = 'STRAT_DUR' AND date_key = DATE '2026-06-03'
)
SELECT c.constraint_type, c.description, c.threshold_value, c.unit, c.operator,
  CASE c.constraint_type WHEN 'DURATION_BAND' THEN m.dur WHEN 'TE_MAX' THEN m.te
       WHEN 'TURNOVER_MAX' THEN 8.0 END AS actual_value,
  CASE c.constraint_type WHEN 'DURATION_BAND' THEN m.dur > c.threshold_value
       WHEN 'TE_MAX' THEN m.te > c.threshold_value
       WHEN 'TURNOVER_MAX' THEN 8.0 > c.threshold_value ELSE false END AS breached
FROM state_street_demo_catalog.fi_demo.client_ips_table c
CROSS JOIN m
WHERE c.strategy_id = 'STRAT_DUR'
ORDER BY breached DESC, c.constraint_type
