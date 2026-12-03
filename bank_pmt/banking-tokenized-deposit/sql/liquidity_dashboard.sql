-- Liquidity Dashboard
-- Intraday liquidity by location and currency, decomposed by rail
-- Parameterized by: @bank_location (optional), @currency (optional), @as_of_date (default: 2026-09-15)
USE CATALOG tokenized_deposits_demo;
USE SCHEMA gold;

-- Current liquidity position by location and currency
SELECT
  bank_location,
  currency,
  as_of_date,
  opening_liquidity,
  traditional_inflows,
  traditional_outflows,
  tokenized_inflows,
  tokenized_outflows,
  fx_impact,
  securities_settlement,
  current_liquidity,
  forecast_liquidity
FROM liquidity_positions
WHERE as_of_date = CAST('2026-09-15' AS DATE)
ORDER BY bank_location, currency;

-- Summary by location (all currencies)
SELECT
  bank_location,
  as_of_date,
  SUM(current_liquidity) AS total_liquidity,
  SUM(traditional_inflows) AS total_traditional_inflows,
  SUM(traditional_outflows) AS total_traditional_outflows,
  SUM(tokenized_inflows) AS total_tokenized_inflows,
  SUM(tokenized_outflows) AS total_tokenized_outflows,
  SUM(forecast_liquidity) AS forecast_total_liquidity
FROM liquidity_positions
WHERE as_of_date = CAST('2026-09-15' AS DATE)
GROUP BY bank_location, as_of_date
ORDER BY bank_location;

-- Summary by currency (all locations)
SELECT
  currency,
  as_of_date,
  SUM(current_liquidity) AS total_liquidity,
  SUM(traditional_inflows) AS total_traditional_inflows,
  SUM(traditional_outflows) AS total_traditional_outflows,
  SUM(tokenized_inflows) AS total_tokenized_inflows,
  SUM(tokenized_outflows) AS total_tokenized_outflows
FROM liquidity_positions
WHERE as_of_date = CAST('2026-09-15' AS DATE)
GROUP BY currency, as_of_date
ORDER BY currency;
