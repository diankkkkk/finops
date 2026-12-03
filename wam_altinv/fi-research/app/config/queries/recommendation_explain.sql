-- The certified recommendation (exp_001) + the NLP contribution: best Sharpe
-- within the turnover cap vs the best NLP-off config. Powers "Explain".
WITH rec AS (
  SELECT run_id, universe, lookback_days, objective, sharpe, turnover_pct,
         information_ratio, max_drawdown, catches_ba_blowout
  FROM state_street_demo_catalog.fi_demo.gold_experiment_runs
  WHERE is_recommended
),
boff AS (
  SELECT MAX(sharpe) AS sharpe_off
  FROM state_street_demo_catalog.fi_demo.gold_experiment_runs
  WHERE nlp_signals = false AND within_turnover_constraint
)
SELECT rec.run_id, rec.universe, rec.lookback_days, rec.objective, rec.sharpe,
       rec.turnover_pct, rec.information_ratio, rec.max_drawdown, rec.catches_ba_blowout,
       boff.sharpe_off, ROUND(rec.sharpe - boff.sharpe_off, 3) AS nlp_sharpe_lift
FROM rec CROSS JOIN boff
