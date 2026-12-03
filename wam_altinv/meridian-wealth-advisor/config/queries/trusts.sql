SELECT trust_id, household_id, trust_name, trust_type, trustee, funded_value, status, next_review, market_value
FROM {{SCHEMA_FQN}}.gold_app_trusts
WHERE household_id = :household_id
ORDER BY market_value DESC
