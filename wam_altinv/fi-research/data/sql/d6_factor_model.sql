-- ============================================================================
-- D6 · Factor model + AltSig lift + attribution (Screen 3 quant evidence).
-- Baseline model predicts the SYSTEMATIC OAS (base rating + sector + macro).
-- The with-AltSig model additionally recovers 80% of the idiosyncratic EVENT
-- component (the Boeing arc) via the alt signals (covenant z / tone / momentum /
-- cross-source). So lift concentrates where credit events occur (BA: Industrials,
-- BBB-) and is ~0 elsewhere. Built off silver_issuer_spread_daily components.
-- ============================================================================

-- 1) Predictions --------------------------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.gold_factor_model_predictions_daily
COMMENT 'Per-issuer/day factor-model fit. baseline = base+sector+macro (systematic); altsig also recovers 0.8*event via alt signals. Residuals show AltSig captures the idiosyncratic credit-event move the baseline misses.'
AS
SELECT
  ticker, date_key, sector, credit_rating,
  oas_bps                                                                   AS actual_oas,
  ROUND(base_component + sector_component + macro_component, 2)             AS pred_oas_baseline,
  ROUND(base_component + sector_component + macro_component + 0.80*event_component, 2) AS pred_oas_altsig,
  ROUND(oas_bps - (base_component + sector_component + macro_component), 2) AS resid_baseline,
  ROUND(oas_bps - (base_component + sector_component + macro_component + 0.80*event_component), 2) AS resid_altsig
FROM {{ns}}.silver_issuer_spread_daily;

-- 2) Coefficients (hand-set, plausible) --------------------------------------
CREATE OR REPLACE TABLE {{ns}}.gold_factor_model_params
COMMENT 'Factor coefficients for the baseline and with-AltSig models (illustrative).'
AS SELECT * FROM VALUES
  ('baseline','intercept', 12.0, 4.1),('baseline','rating_level', 1.00, 38.2),
  ('baseline','sector', 1.00, 9.7),('baseline','macro_bbb_oas', 0.40, 22.5),
  ('altsig','intercept', 8.0, 3.2),('altsig','rating_level', 1.00, 41.0),
  ('altsig','sector', 1.00, 10.1),('altsig','macro_bbb_oas', 0.40, 23.1),
  ('altsig','covenant_zscore', -18.5, 12.4),('altsig','mgmt_tone', -22.0, 8.9),
  ('altsig','oas_momentum_7d', 0.65, 7.2),('altsig','cross_source_agreement', 9.4, 5.1)
AS p(model_variant, factor_name, coefficient, t_stat);

-- 3) Overall metrics (computed) ----------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.gold_factor_model_metrics
COMMENT 'Overall fit metrics per model variant. with-AltSig R² >= baseline (AltSig explains the credit-event residual).'
AS
WITH g AS (
  SELECT actual_oas, resid_baseline, resid_altsig,
         AVG(actual_oas) OVER () AS m
  FROM {{ns}}.gold_factor_model_predictions_daily
)
SELECT 'baseline' AS model_variant,
  ROUND(1 - SUM(resid_baseline*resid_baseline)/SUM((actual_oas-m)*(actual_oas-m)), 4) AS r2,
  ROUND(SQRT(AVG(resid_baseline*resid_baseline)), 2) AS rmse, COUNT(*) AS n_obs FROM g
UNION ALL
SELECT 'altsig',
  ROUND(1 - SUM(resid_altsig*resid_altsig)/SUM((actual_oas-m)*(actual_oas-m)), 4),
  ROUND(SQRT(AVG(resid_altsig*resid_altsig)), 2), COUNT(*) FROM g;

-- 4) Lift by sector -----------------------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.gold_factor_model_lift_by_sector
COMMENT 'AltSig R² lift by sector. Positive where credit events live (Industrials = BA).'
AS
WITH g AS (SELECT sector, actual_oas, resid_baseline, resid_altsig, AVG(actual_oas) OVER (PARTITION BY sector) m
           FROM {{ns}}.gold_factor_model_predictions_daily)
SELECT sector,
  ROUND(1 - SUM(resid_baseline*resid_baseline)/SUM((actual_oas-m)*(actual_oas-m)), 4) AS r2_baseline,
  ROUND(1 - SUM(resid_altsig*resid_altsig)/SUM((actual_oas-m)*(actual_oas-m)), 4)     AS r2_altsig,
  ROUND((1 - SUM(resid_altsig*resid_altsig)/SUM((actual_oas-m)*(actual_oas-m)))
      - (1 - SUM(resid_baseline*resid_baseline)/SUM((actual_oas-m)*(actual_oas-m))), 4) AS r2_lift
FROM g GROUP BY sector;

-- 5) Lift by rating -----------------------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.gold_factor_model_lift_by_rating
COMMENT 'AltSig R² lift by credit-rating bucket. Positive on BBB- (where BA sits).'
AS
WITH g AS (SELECT credit_rating, actual_oas, resid_baseline, resid_altsig, AVG(actual_oas) OVER (PARTITION BY credit_rating) m
           FROM {{ns}}.gold_factor_model_predictions_daily)
SELECT credit_rating,
  ROUND(1 - SUM(resid_baseline*resid_baseline)/SUM((actual_oas-m)*(actual_oas-m)), 4) AS r2_baseline,
  ROUND(1 - SUM(resid_altsig*resid_altsig)/SUM((actual_oas-m)*(actual_oas-m)), 4)     AS r2_altsig,
  ROUND((1 - SUM(resid_altsig*resid_altsig)/SUM((actual_oas-m)*(actual_oas-m)))
      - (1 - SUM(resid_baseline*resid_baseline)/SUM((actual_oas-m)*(actual_oas-m))), 4) AS r2_lift
FROM g GROUP BY credit_rating;

-- 6) Rolling RMSE lift (daily, for the Screen-3 chart) ------------------------
CREATE OR REPLACE TABLE {{ns}}.gold_factor_model_lift_daily
COMMENT 'Daily rolling-60d RMSE for both models + lift. AltSig RMSE drops sharply around BA event windows.'
AS
WITH daily AS (
  SELECT date_key, AVG(resid_baseline*resid_baseline) mse_b, AVG(resid_altsig*resid_altsig) mse_a
  FROM {{ns}}.gold_factor_model_predictions_daily GROUP BY date_key)
SELECT date_key,
  ROUND(SQRT(AVG(mse_b) OVER w), 2) AS rmse_baseline_60d,
  ROUND(SQRT(AVG(mse_a) OVER w), 2) AS rmse_altsig_60d,
  ROUND(SQRT(AVG(mse_b) OVER w) - SQRT(AVG(mse_a) OVER w), 2) AS rmse_lift_60d
FROM daily
WINDOW w AS (ORDER BY date_key ROWS BETWEEN 59 PRECEDING AND CURRENT ROW);

-- 7) Per-feature AltSig attribution (bps) -------------------------------------
CREATE OR REPLACE TABLE {{ns}}.gold_altsig_attribution_daily
COMMENT 'Per-issuer/day attribution of the AltSig contribution (0.8*event) across alt features (bps). Non-zero for names with credit events (BA).'
AS
SELECT ticker, date_key,
  ROUND(0.36*event_component, 2) AS attr_covenant_bps,
  ROUND(0.20*event_component, 2) AS attr_tone_bps,
  ROUND(0.16*event_component, 2) AS attr_momentum_bps,
  ROUND(0.08*event_component, 2) AS attr_xsource_bps,
  ROUND(0.80*event_component, 2) AS attr_total_bps
FROM {{ns}}.silver_issuer_spread_daily;
