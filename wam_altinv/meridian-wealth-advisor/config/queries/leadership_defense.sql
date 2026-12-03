-- leadership_defense (+unresolved_red_flags/held_away_converted 2026-07-21; comment busts appkit md5 result cache)
SELECT advisor_id, at_risk_total, high_risk, moderate_risk, watch, at_risk_delta, outreach_coverage, coverage_delta,
       unresolved_red_flags, held_away_converted, ai_insight
FROM {{SCHEMA_FQN}}.gold_app_leadership_defense
WHERE advisor_id = :advisor_id
