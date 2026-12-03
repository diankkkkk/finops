-- @param advisor_id STRING
-- Book-wide relationship-intelligence feed for the Insights screen.
--
-- REWRITTEN 2026-07-21: this key previously read the legacy investment-signal
-- feed (gold_app_alerts + app_client_communications), which only carried ADV001
-- rows. That left every persona backed by the ADV002 book — including the Head of
-- Wealth Management — on an EMPTY Insights screen even though Home surfaced three
-- "Top Insights for You". The feed is now derived from the SAME governed household
-- tables that back Home's insight cards (attrition risk, wallet-share opportunity,
-- trust-review flags), scoped to the advisor's book, so "View all insights" is a
-- true superset of the Home cards for the selected household — for every persona.
-- Result columns are unchanged (appKitTypes.d.ts + InsightsPage.tsx stay valid);
-- this comment also busts the appkit md5 result cache.
-- cache-bust: 2026-07-22 r3 firm-wide ALL scope + household_id projection
WITH book AS (
  SELECT household_id, name, advisor_id
  FROM {{SCHEMA_FQN}}.gold_app_households
  WHERE ('ALL' = :advisor_id OR advisor_id = :advisor_id)
),
wallet AS (
  SELECT
    b.household_id,
    b.name,
    SUM(w.opportunity_value)                         AS total_opportunity,
    MAX_BY(w.opportunity_area, w.opportunity_value)  AS top_area
  FROM book b
  JOIN {{SCHEMA_FQN}}.gold_app_wallet_share w ON w.household_id = b.household_id
  GROUP BY b.household_id, b.name
),
trust_flags AS (
  SELECT b.household_id, b.name, t.trust_name
  FROM book b
  JOIN {{SCHEMA_FQN}}.gold_app_trusts t ON t.household_id = b.household_id
  WHERE t.status = 'Review Needed'
)

-- Attrition-risk signal, one per household
SELECT
  CONCAT('INS-ATT-', a.household_id)                             AS signal_id,
  a.household_id                                                AS household_id,
  ''                                                            AS symbol,
  b.name                                                        AS company_name,
  CAST('2025-05-15' AS DATE)                                    AS signal_date,
  'Relationship Signal'                                         AS source_type,
  CONCAT('Attrition risk — ', b.name)                           AS source_description,
  CASE a.risk_level WHEN 'High' THEN 'Negative' WHEN 'Elevated' THEN 'Negative'
                    WHEN 'Moderate' THEN 'Neutral' ELSE 'Positive' END AS sentiment,
  CASE a.risk_level WHEN 'High' THEN 0.9 WHEN 'Elevated' THEN 0.85
                    WHEN 'Moderate' THEN 0.6 WHEN 'Low' THEN 0.3 ELSE 0.5 END AS severity_score,
  (a.risk_level IN ('High', 'Elevated'))                        AS advisor_action_needed,
  'Attrition Risk'                                              AS signal_type,
  CONCAT(a.risk_level, ' attrition outlook')                    AS signal,
  a.score                                                       AS signal_value,
  CAST(NULL AS DOUBLE)                                          AS total_exposure,
  CONCAT(a.risk_level, ' attrition outlook (90-day). Key factors: ',
         array_join(a.risk_factors, ' · '), '.')               AS rationale
FROM {{SCHEMA_FQN}}.gold_app_attrition_risk a
JOIN book b ON b.household_id = a.household_id

UNION ALL

-- Wallet-share expansion opportunity, aggregated per household
SELECT
  CONCAT('INS-OPP-', household_id)                              AS signal_id,
  household_id                                                  AS household_id,
  ''                                                            AS symbol,
  name                                                          AS company_name,
  CAST('2025-05-14' AS DATE)                                    AS signal_date,
  'Relationship Signal'                                         AS source_type,
  CONCAT('Wallet-share opportunity — ', name)                   AS source_description,
  'Positive'                                                    AS sentiment,
  CASE WHEN total_opportunity >= 25000000 THEN 0.75
       WHEN total_opportunity >= 5000000  THEN 0.55 ELSE 0.35 END AS severity_score,
  (total_opportunity >= 25000000)                               AS advisor_action_needed,
  'Wallet-Share Opportunity'                                    AS signal_type,
  CONCAT('Expansion via ', top_area)                            AS signal,
  total_opportunity                                             AS signal_value,
  total_opportunity                                             AS total_exposure,
  CONCAT('Approximately $', format_number(total_opportunity, 0),
         ' of external and expansion assets could transition to Meridian Partners, led by ',
         top_area, '.')                                         AS rationale
FROM wallet

UNION ALL

-- Trust flagged Review Needed by the Clause Intelligence agent
SELECT
  CONCAT('INS-TRUST-', household_id)                            AS signal_id,
  household_id                                                  AS household_id,
  ''                                                            AS symbol,
  name                                                          AS company_name,
  CAST('2025-05-12' AS DATE)                                    AS signal_date,
  'Trust & Estate Signal'                                       AS source_type,
  CONCAT('Trust review — ', name)                               AS source_description,
  'Neutral'                                                     AS sentiment,
  0.8                                                           AS severity_score,
  true                                                          AS advisor_action_needed,
  'Trust & Estate'                                              AS signal_type,
  CONCAT(trust_name, ' flagged for review')                     AS signal,
  CAST(NULL AS DOUBLE)                                          AS signal_value,
  CAST(NULL AS DOUBLE)                                          AS total_exposure,
  CONCAT(trust_name, ' has not been reviewed recently and beneficiary circumstances may have changed. Recommend a trust & estate review.') AS rationale
FROM trust_flags

ORDER BY severity_score DESC, signal_date DESC
