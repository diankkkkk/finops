SELECT household_id, opportunity_area, current_value, opportunity_value, conversion_prob
FROM {{SCHEMA_FQN}}.gold_app_wallet_share
WHERE household_id = :household_id
ORDER BY opportunity_value DESC
