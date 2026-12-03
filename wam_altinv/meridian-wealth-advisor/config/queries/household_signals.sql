-- @param household_id STRING
-- Per-family bespoke AI-insight signals for the Opportunities AI Insights card,
-- the Insights feed, and the Talking Points sub-page. One row per household.
SELECT household_id, responsiveness_narrative, engagement_score,
       financial_complexity, propensity_to_expand,
       liquidity_signal, nextgen_signal, philanthropic_signal
FROM {{SCHEMA_FQN}}.gold_app_household_signals
WHERE household_id = :household_id
