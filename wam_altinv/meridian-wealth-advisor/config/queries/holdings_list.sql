-- @param household_id STRING
-- holdings now keyed by household_id (reseeded 2026-07-24 for Managed Assets
-- drill-down; comment busts appkit md5 result cache after the advisor_id→household_id switch)
SELECT holding_id, name, asset_class, strategy, aum, risk_flag
FROM {{SCHEMA_FQN}}.gold_app_holdings_list
WHERE household_id = :household_id
ORDER BY
  CASE risk_flag WHEN 'alert' THEN 0 WHEN 'watch' THEN 1 ELSE 2 END,
  aum DESC
