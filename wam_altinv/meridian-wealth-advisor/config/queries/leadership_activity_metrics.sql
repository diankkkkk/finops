-- leadership_activity_metrics (+followup_sla cols 2026-07-21; comment busts appkit md5 result cache)
SELECT advisor_id, meetings_held, meetings_delta, plans_delivered, plans_delta, nba_total, nba_delta,
       followup_sla_pct, followup_sla_delta, ai_insight
FROM {{SCHEMA_FQN}}.gold_app_leadership_activity_metrics
WHERE advisor_id = :advisor_id
