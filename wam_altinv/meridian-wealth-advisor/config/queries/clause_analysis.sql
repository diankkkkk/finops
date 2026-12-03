-- clause analysis (seeded analysis for all 6 households 2026-07-21b; comment busts appkit md5 result cache)
SELECT document_id, overall_risk, distribution_risk, creditor_exposure, investment_risk,
       risk_rationale,
       to_json(why_it_matters) AS why_it_matters,
       to_json(next_steps) AS next_steps,
       to_json(citations) AS citations,
       rec_title, rec_body, rec_impact, rec_est_time
FROM {{SCHEMA_FQN}}.gold_app_clause_analysis
WHERE document_id = :document_id
