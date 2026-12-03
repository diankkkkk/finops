-- NL-queryable prior-experiment history for the Research Memory sidebar.
SELECT
  run_id, universe, lookback_days, objective, nlp_signals,
  sharpe, turnover_pct, is_recommended, summary, tags
FROM state_street_demo_catalog.fi_demo.gold_research_memory
ORDER BY sharpe DESC
