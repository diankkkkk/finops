SELECT household_id, activity_date, event, actor, icon_type
FROM {{SCHEMA_FQN}}.gold_app_relationship_activity
WHERE household_id = :household_id
