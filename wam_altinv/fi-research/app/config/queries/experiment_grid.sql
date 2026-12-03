-- S3 AltSig parameter sweep: 72 runs (universe x lookback x objective x NLP on/off).
-- Drives the experiment grid; is_recommended marks exp_001 (certified winner).
SELECT
  run_id, universe, lookback_days, objective, nlp_signals,
  sharpe, max_drawdown, turnover_pct, information_ratio,
  within_turnover_constraint, catches_ba_blowout,
  is_recommended, is_certified, certified_by, certified_date
FROM state_street_demo_catalog.fi_demo.gold_experiment_runs
ORDER BY sharpe DESC
