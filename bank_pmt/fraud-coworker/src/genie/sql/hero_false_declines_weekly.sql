-- Hero cohort (5+ year platinum and enterprise cardholders on cross-border travel) false declines per week, as
-- authorized under routing version 1 (network score plus static rules).
SELECT date_trunc('WEEK', e.request_timestamp) AS week_start,
       count_if(NOT e.is_fraud) AS good_authorizations,
       count_if(NOT e.is_fraud AND e.auth_status = 'declined') AS good_declined,
       ROUND(100 * count_if(NOT e.is_fraud AND e.auth_status = 'declined') / count_if(NOT e.is_fraud), 1) AS false_decline_pct
FROM ${catalog}.idm_ext.v_authorization_enriched e
WHERE e.is_hero_cohort AND e.is_fraud IS NOT NULL
GROUP BY ALL
ORDER BY week_start
