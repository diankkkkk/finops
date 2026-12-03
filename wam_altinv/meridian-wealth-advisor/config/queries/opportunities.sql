-- opportunities (added Whitfield + Delgado rows 2026-07-21; comment busts appkit md5 result cache)
SELECT opportunity_id, household_id, title, est_value, annual_revenue, conversion_prob, priority_score,
       managed_value, held_away_value, total_potential, responsiveness, engagement_score
FROM {{SCHEMA_FQN}}.gold_app_opportunities
WHERE household_id = :household_id
