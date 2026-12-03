-- Engagement-grain portfolio facts for the VP "Alternate roll-ups" (practice,
-- geography, service line, account tier). One row per engagement with the
-- owning client's attributes, contract terms and delivery pyramid; the app
-- aggregates by the selected dimension (client-level facts are de-duplicated
-- per client inside each group).
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
WITH clients AS (
  SELECT c.client_id, c.region, c.tier, s.health_status, s.renewal_in_days
  FROM IDENTIFIER(:catalog || '.' || :schema || '.silver_client') c
  LEFT JOIN IDENTIFIER(:catalog || '.' || :schema || '.gold_client_scorecard') s ON s.client_id = c.client_id
),
pyr AS (
  SELECT client_id,
    SUM(CASE WHEN seniority = 'junior' THEN 1 ELSE 0 END) AS junior,
    SUM(CASE WHEN seniority = 'mid' THEN 1 ELSE 0 END)    AS mid,
    SUM(CASE WHEN seniority = 'senior' THEN 1 ELSE 0 END) AS senior
  FROM IDENTIFIER(:catalog || '.' || :schema || '.silver_analysts')
  GROUP BY client_id
)
SELECT
  e.engagement_id,
  e.client_id,
  e.client_name,
  e.practice,
  COALESCE(cl.region, e.region)                         AS region,
  CONCAT('Tier ', CAST(COALESCE(cl.tier, CAST(k.tier AS INT)) AS STRING)) AS account_tier,
  CASE WHEN e.is_fixed_fee THEN 'Fixed-fee' ELSE 'Time & materials' END AS service_line,
  e.revenue_usd,
  e.delivered_cost_usd,
  CASE WHEN e.is_fixed_fee THEN 1 ELSE 0 END             AS is_fixed_fee,
  e.effort_growth_pct,
  k.margin_target_pct,
  k.arr_usd,
  -- same rule as gold_practice_rollup / gold_vp_kpis: at_risk/watch AND renewal within renewal_risk_horizon_days
  CASE WHEN cl.health_status IN ('at_risk','watch')
        AND cl.renewal_in_days <= (SELECT renewal_risk_horizon_days FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_detection_rules'))
       THEN 1 ELSE 0 END AS at_risk,
  COALESCE(p.junior, 0) AS junior,
  COALESCE(p.mid, 0)    AS mid,
  COALESCE(p.senior, 0) AS senior
FROM IDENTIFIER(:catalog || '.' || :schema || '.silver_engagement') e
LEFT JOIN IDENTIFIER(:catalog || '.' || :schema || '.silver_contract') k ON k.client_id = e.client_id
LEFT JOIN clients cl ON cl.client_id = e.client_id
LEFT JOIN pyr p      ON p.client_id = e.client_id
ORDER BY e.practice, e.client_name
