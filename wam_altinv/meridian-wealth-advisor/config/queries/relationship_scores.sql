-- relationship_scores (added 2026-07-21; comment busts appkit md5 result cache)
SELECT household_id, trust_referral_likelihood, expansion_propensity,
       to_json(referral_spark)  AS referral_spark,
       to_json(expansion_spark) AS expansion_spark
FROM {{SCHEMA_FQN}}.gold_app_relationship_scores
WHERE household_id = :household_id
