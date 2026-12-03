-- outreach drafts (added Whitfield + Delgado rows 2026-07-21; comment busts appkit md5 result cache)
SELECT household_id, opportunity_id, draft_text
FROM {{SCHEMA_FQN}}.gold_app_outreach_drafts
WHERE opportunity_id = :opportunity_id
