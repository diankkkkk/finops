-- IPS constraint checklist for the flagged strategy: rule + actual + breached.
WITH m AS (
  SELECT ABS(duration_vs_bench_yrs) AS dur, tracking_error_bps AS te
  FROM state_street_demo_catalog.fi_demo.strategy_metrics_daily
  WHERE strategy_id = 'STRAT_ACTDUR' AND date_key = DATE '2026-06-03'
),
ig AS (
  SELECT magnitude AS ig_pct
  FROM state_street_demo_catalog.fi_demo.gold_strategy_drift
  WHERE strategy_id = 'STRAT_ACTDUR' AND constraint_type = 'IG_ONLY'
)
SELECT c.constraint_type, c.description, c.threshold_value, c.unit, c.operator,
  CASE c.constraint_type WHEN 'IG_ONLY' THEN ig.ig_pct WHEN 'DURATION_BAND' THEN m.dur
       WHEN 'TE_MAX' THEN m.te END AS actual_value,
  CASE c.constraint_type WHEN 'IG_ONLY' THEN ig.ig_pct > c.threshold_value
       WHEN 'DURATION_BAND' THEN m.dur > c.threshold_value
       WHEN 'TE_MAX' THEN m.te > c.threshold_value ELSE false END AS breached
FROM state_street_demo_catalog.fi_demo.client_ips_table c
CROSS JOIN m CROSS JOIN ig
WHERE c.strategy_id = 'STRAT_ACTDUR'
ORDER BY breached DESC, c.constraint_type
