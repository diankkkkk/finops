-- Overall fit metrics per model variant (baseline vs altsig): R^2, RMSE, n.
SELECT model_variant, r2, rmse, n_obs
FROM state_street_demo_catalog.fi_demo.gold_factor_model_metrics
ORDER BY model_variant
