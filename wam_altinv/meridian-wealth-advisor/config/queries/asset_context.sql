-- asset context (seeded all 6 households 2026-07-21; comment busts appkit md5 result cache)
SELECT household_id, net_value, as_of, alloc_label, alloc_pct, sort_order
FROM {{SCHEMA_FQN}}.gold_app_asset_context
WHERE household_id = :household_id
ORDER BY sort_order
