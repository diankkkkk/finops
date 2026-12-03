-- S3 backtest equity curve (V1): weekly cumulative-return index, recommended vs NLP-only vs baseline.
SELECT week_start, recommended, nlp_only, baseline
FROM state_street_demo_catalog.fi_demo.gold_backtest_equity_curve
ORDER BY week_start
