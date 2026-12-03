-- S2 duration-band breach detail for STRAT_DUR (Active Duration — Govt/Rates).
SELECT drift_id, strategy_id, constraint_type, breach_flag, gap_years, threshold_years, direction,
       breach_ts, primary_cause, secondary_cause, recommended_action, recommended_size_musd, severity, rationale
FROM state_street_demo_catalog.fi_demo.gold_duration_breach_detail
