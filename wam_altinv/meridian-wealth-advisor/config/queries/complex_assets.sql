-- complex assets (seeded all 6 households 2026-07-21; comment busts appkit md5 result cache)
SELECT household_id, asset_class, value, pct
FROM {{SCHEMA_FQN}}.gold_app_complex_assets
WHERE household_id = :household_id
ORDER BY value DESC
