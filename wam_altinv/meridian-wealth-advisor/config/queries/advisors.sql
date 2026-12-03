-- advisor identities (4 personas / 3 roles; 2026-07-22 r3 title→'Financial Advisor'; comment busts appkit md5 result cache)
SELECT
  advisor_id,
  full_name                                        AS name,
  title,
  role,
  CONCAT(LEFT(first_name, 1), LEFT(last_name, 1)) AS initials
FROM {{SCHEMA_FQN}}.advisors
ORDER BY rank_order, full_name
