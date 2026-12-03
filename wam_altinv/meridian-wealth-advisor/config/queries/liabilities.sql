-- liabilities (added 2026-07-21; comment busts appkit md5 result cache)
SELECT household_id, liability_type, balance, rate, lender
FROM {{SCHEMA_FQN}}.gold_app_liabilities
WHERE household_id = :household_id
