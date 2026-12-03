SELECT household_id, category, managed_value, held_away_value
FROM {{SCHEMA_FQN}}.gold_app_household_assets
WHERE household_id = :household_id
ORDER BY managed_value + held_away_value DESC
