-- ============================================================================
-- D7 · gold_experiment_runs + gold_research_memory (Screen 3).
-- Parameter sweep: universe x lookback x objective x NLP(on/off) = 72 runs.
-- Metrics engineered so: NLP-on beats NLP-off by ~+0.31 Sharpe (best ~0.98 vs
-- ~0.67); the recommended config is the best Sharpe WITHIN the 15% turnover
-- constraint; NLP-on + lookback>=60 "catches" the BA blowout (the alt signal =
-- covenant/tone/FOMC-sentiment features from D5). Consistent with the D6 model.
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.gold_experiment_runs
COMMENT 'Flattened MLflow-style experiment grid for the AltSig backtest. is_recommended marks the certified winning config (best Sharpe within the turnover cap). catches_ba_blowout = NLP-on alt signal caught the Boeing arc.'
AS
WITH grid AS (
  SELECT universe, lookback_days, objective, nlp_signals,
    0.50
      + CASE objective WHEN 'blended' THEN 0.07 WHEN 'momentum' THEN 0.04 ELSE 0.0 END
      + CASE lookback_days WHEN 90 THEN 0.06 WHEN 60 THEN 0.04 WHEN 120 THEN 0.02 ELSE 0.0 END
      + CASE universe WHEN 'IG_plus_HY' THEN 0.04 WHEN 'Full_44' THEN 0.02 ELSE 0.0 END
      AS base_sharpe
  FROM (SELECT explode(array('IG_only','IG_plus_HY','Full_44')) universe) u
  CROSS JOIN (SELECT explode(array(30,60,90,120)) lookback_days) l
  CROSS JOIN (SELECT explode(array('momentum','value','blended')) objective) o
  CROSS JOIN (SELECT explode(array(true,false)) nlp_signals) n
),
metrics AS (
  SELECT *,
    ROUND(base_sharpe + CASE WHEN nlp_signals THEN 0.31 ELSE 0.0 END
          + (pmod(abs(hash(concat(universe,lookback_days,objective,nlp_signals))),7)-3)/400.0, 3) AS sharpe,
    ROUND(8 + CASE objective WHEN 'momentum' THEN 8 WHEN 'blended' THEN 3 ELSE 1 END
          + CASE lookback_days WHEN 30 THEN 6 WHEN 60 THEN 3 WHEN 90 THEN 1 ELSE 0 END, 1) AS turnover_pct,
    (nlp_signals AND lookback_days >= 60) AS catches_ba_blowout
  FROM grid
),
final AS (
  SELECT *,
    ROUND(-0.22 + 0.12*(sharpe-0.45)/0.55, 3)        AS max_drawdown,
    ROUND(sharpe*0.82, 3)                            AS information_ratio,
    (turnover_pct <= 15.0)                           AS within_turnover_constraint,
    row_number() OVER (ORDER BY (turnover_pct <= 15.0) DESC, sharpe DESC) AS rk
  FROM metrics
)
SELECT
  concat('exp_', lpad(CAST(rk AS STRING), 3, '0'))   AS run_id,
  universe, lookback_days, objective, nlp_signals,
  sharpe, max_drawdown, turnover_pct, information_ratio,
  within_turnover_constraint, catches_ba_blowout,
  'FINISHED'                                          AS status,
  (rk = 1)                                            AS is_recommended,
  (rk = 1)                                            AS is_certified,
  CASE WHEN rk=1 THEN 'Quant Research Lead' END       AS certified_by,
  CASE WHEN rk=1 THEN DATE'{{demo_as_of}}' END        AS certified_date
FROM final;

ALTER TABLE {{ns}}.gold_experiment_runs ALTER COLUMN run_id COMMENT 'Synthetic run id (rank-ordered by Sharpe within turnover cap).';
ALTER TABLE {{ns}}.gold_experiment_runs ALTER COLUMN nlp_signals COMMENT 'Whether the AltSig (NLP covenant/tone/FOMC-sentiment) features were included.';
ALTER TABLE {{ns}}.gold_experiment_runs ALTER COLUMN is_recommended COMMENT 'TRUE for the single recommended/certified config (best Sharpe within the 15% turnover constraint).';
ALTER TABLE {{ns}}.gold_experiment_runs ALTER COLUMN catches_ba_blowout COMMENT 'TRUE when the alt signal (NLP on, lookback>=60) caught the Boeing spread blowout ahead of the event.';

-- Research memory: NL-queryable annotated history --------------------------
CREATE OR REPLACE TABLE {{ns}}.gold_research_memory
COMMENT 'NL-queryable prior-experiment history for the Screen-3 research sidebar (e.g. "show me IG momentum runs with Sharpe>0.8"). One descriptive row per experiment run.'
AS
SELECT
  run_id, universe, lookback_days, objective, nlp_signals, sharpe, turnover_pct, is_recommended,
  concat('Backtest ', run_id, ': ', universe, ' universe, ', CAST(lookback_days AS STRING),
         'd lookback, ', objective, ' objective, AltSig/NLP ', CASE WHEN nlp_signals THEN 'ON' ELSE 'OFF' END,
         '. Sharpe ', CAST(sharpe AS STRING), ', turnover ', CAST(turnover_pct AS STRING), '%, IR ',
         CAST(information_ratio AS STRING), '.',
         CASE WHEN is_recommended THEN ' RECOMMENDED / certified config.' ELSE '' END,
         CASE WHEN catches_ba_blowout THEN ' Caught the Boeing spread blowout ahead of the event.' ELSE '' END) AS summary,
  array(
    concat('universe:', universe),
    concat('objective:', objective),
    concat('nlp:', CASE WHEN nlp_signals THEN 'on' ELSE 'off' END),
    CASE WHEN sharpe > 0.8 THEN 'sharpe_gt_0.8' ELSE 'sharpe_le_0.8' END,
    CASE WHEN within_turnover_constraint THEN 'within_turnover' ELSE 'over_turnover' END
  ) AS tags
FROM {{ns}}.gold_experiment_runs;
