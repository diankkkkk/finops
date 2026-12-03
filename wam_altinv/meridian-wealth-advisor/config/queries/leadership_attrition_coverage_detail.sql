SELECT advisor_id, advisor, at_risk_households, outreach_coverage_pct, coverage_delta, households_retained, red_flags_open
FROM {{SCHEMA_FQN}}.gold_app_leadership_attrition_coverage_detail
WHERE ('ALL' = :advisor_id OR advisor_id = :advisor_id)
ORDER BY advisor
