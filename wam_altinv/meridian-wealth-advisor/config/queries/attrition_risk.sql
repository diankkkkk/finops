SELECT household_id, risk_level, score,
       to_json(risk_factors) AS risk_factors,
       to_json(evidence_tags) AS evidence_tags
FROM {{SCHEMA_FQN}}.gold_app_attrition_risk
WHERE household_id = :household_id
