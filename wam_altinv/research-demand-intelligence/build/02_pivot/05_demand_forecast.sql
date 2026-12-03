-- Demand forecast via the ai_forecast TVF: daily traded notional per asset class,
-- projected ~30 days forward. Actuals + forecast (with interval) in one table.

CREATE OR REPLACE TABLE ${catalog}.${schema}.product_demand_forecast AS
WITH daily AS (
  SELECT asset_class AS product, cast(trade_date AS timestamp) AS ds, sum(notional_usd) AS y
  FROM ${catalog}.${schema}.FactTrades
  GROUP BY asset_class, trade_date
),
fc AS (
  SELECT product, ds, y_forecast, y_lower, y_upper
  FROM ai_forecast(
    TABLE(daily),
    horizon => date_format(date_add(current_date(), 30), 'yyyy-MM-dd'),
    time_col => 'ds', value_col => 'y', group_col => 'product'
  )
)
SELECT product, cast(ds AS date) AS d, 'forecast' AS kind,
       round(y_forecast,0) AS notional_usd, round(y_lower,0) AS lo, round(y_upper,0) AS hi
FROM fc
UNION ALL
SELECT product, cast(ds AS date) AS d, 'actual' AS kind, round(y,0) AS notional_usd, NULL AS lo, NULL AS hi
FROM daily;
