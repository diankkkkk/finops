-- @param advisor_id STRING
-- Advisor-scoped saved-report gallery, newest first (re-themed 2026-07-21).
SELECT report_id, title, report_type, scope_label, updated_at, format
FROM {{SCHEMA_FQN}}.gold_app_saved_reports
WHERE advisor_id = :advisor_id
ORDER BY updated_at DESC
