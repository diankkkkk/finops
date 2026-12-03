-- cache-bust: 2026-07-22 r5 surface 11 new families in switcher (17 total)
SELECT
  household_id,
  advisor_id,
  name,
  tier,
  location,
  family_members,
  trust_officer,
  relationship_since,
  next_review,
  est_total_wealth,
  managed_assets,
  held_away_assets,
  wallet_share,
  attrition_level,
  trust_entities,
  access_tier
FROM {{SCHEMA_FQN}}.gold_app_households
WHERE ('ALL' = :advisor_id OR advisor_id = :advisor_id)
ORDER BY managed_assets DESC
