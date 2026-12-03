-- Drift/breach rows for the flagged strategy: IG_ONLY (the breach, BA fallen
-- angel) + DURATION_BAND (within-band secondary).
SELECT strategy_id, constraint_type, breach_flag, magnitude, magnitude_unit, threshold,
       driver_ticker, driver_positions, driver_weight_pct, driver_mv_musd, severity, rationale, breach_ts
FROM state_street_demo_catalog.fi_demo.gold_strategy_drift
WHERE strategy_id = 'STRAT_ACTDUR'
ORDER BY breach_flag DESC, severity DESC
