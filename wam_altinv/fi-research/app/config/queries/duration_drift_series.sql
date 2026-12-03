-- S2 duration-drift trajectory (V3): STRAT_DUR duration vs benchmark + TE into the breach.
SELECT date_key, duration_vs_bench_yrs, tracking_error_bps, rag_status
FROM state_street_demo_catalog.fi_demo.strategy_metrics_daily
WHERE strategy_id = 'STRAT_DUR'
ORDER BY date_key
