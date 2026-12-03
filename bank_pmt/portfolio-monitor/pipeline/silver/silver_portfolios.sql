-- Silver: Normalized Addepar portfolio structures
CREATE OR REFRESH STREAMING TABLE ironshore_capital_catalog.silver.portfolios (
  CONSTRAINT valid_entity EXPECT (entity_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_total_value EXPECT (total_value > 0) ON VIOLATION DROP ROW,
  CONSTRAINT valid_allocation EXPECT (
    ABS(asset_class_equity_pct + asset_class_fixed_income_pct + asset_class_cash_pct + asset_class_alternatives_pct - 1.0) < 0.02
  ),
  CONSTRAINT valid_return EXPECT (time_weighted_return BETWEEN -0.50 AND 1.00)
)
COMMENT 'Normalized Addepar portfolios - validated allocations'
CLUSTER BY (as_of_date, strategy)
AS
SELECT
  entity_id,
  entity_type,
  display_name,
  account_name,
  account_type,
  ownership_type,
  currency,
  inception_date,
  advisor_id,
  advisor_name,
  benchmark,
  CAST(total_value AS DECIMAL(18,2)) AS total_value,
  CAST(cost_basis AS DECIMAL(18,2)) AS cost_basis,
  CAST(time_weighted_return AS DECIMAL(8,4)) AS time_weighted_return,
  CAST(net_contributions AS DECIMAL(18,2)) AS net_contributions,
  strategy,
  CAST(asset_class_equity_pct AS DECIMAL(6,4)) AS asset_class_equity_pct,
  CAST(asset_class_fixed_income_pct AS DECIMAL(6,4)) AS asset_class_fixed_income_pct,
  CAST(asset_class_cash_pct AS DECIMAL(6,4)) AS asset_class_cash_pct,
  CAST(asset_class_alternatives_pct AS DECIMAL(6,4)) AS asset_class_alternatives_pct,
  CAST(total_value - cost_basis AS DECIMAL(18,2)) AS unrealized_gain_loss,
  as_of_date,
  firm_id,
  _ingested_at,
  _source_system
FROM STREAM ironshore_capital_catalog.bronze_pipeline.addepar_portfolios;
