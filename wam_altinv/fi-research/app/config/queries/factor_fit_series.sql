-- S3 factor-model fit (V1): Boeing actual OAS vs baseline vs +AltSig prediction (weekly).
-- The +AltSig residual visibly shrinks where the credit event lives.
SELECT date_trunc('WEEK', date_key) AS week_start,
       ROUND(AVG(actual_oas), 1)        AS actual,
       ROUND(AVG(pred_oas_baseline), 1) AS pred_baseline,
       ROUND(AVG(pred_oas_altsig), 1)   AS pred_altsig
FROM state_street_demo_catalog.fi_demo.gold_factor_model_predictions_daily
WHERE ticker = 'BA'
GROUP BY 1
ORDER BY 1
