-- S3 alt-data ablation vs the certified champion (exp_001, NLP-only, Sharpe 0.978):
-- incremental Sharpe lift, lead-time, event-recovery, hit rate. +All alt-data wins.
SELECT sort_order, config, uses_alt_data, sharpe, sharpe_lift_vs_champion,
       lead_time_days, event_recovery_pct, hit_rate, turnover_pct, is_recommended
FROM state_street_demo_catalog.fi_demo.gold_altdata_ablation
ORDER BY sort_order
