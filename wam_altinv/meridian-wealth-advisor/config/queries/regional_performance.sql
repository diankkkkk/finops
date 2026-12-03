-- cache-bust 2026-07-24 demo-polish batch (pipeline_weighted scaled to sum 800M)
SELECT region, wallet_growth, pipeline_weighted, trend
FROM {{SCHEMA_FQN}}.gold_app_regional_performance
ORDER BY wallet_growth DESC
