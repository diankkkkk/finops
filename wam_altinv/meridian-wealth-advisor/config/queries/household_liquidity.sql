-- household liquidity (seeded all 6 households 2026-07-21; comment busts appkit md5 result cache)
-- cache-bust 2026-07-24 demo-polish batch (Whitfield available/lines 420M)
SELECT household_id, available, sufficiency_note, line_label, line_value, sort_order
FROM {{SCHEMA_FQN}}.gold_app_household_liquidity
WHERE household_id = :household_id
ORDER BY sort_order
