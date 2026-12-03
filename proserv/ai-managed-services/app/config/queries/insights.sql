-- Narrative page copy generated in the pipeline (gold_insights): SQL flags decide
-- the claims, ai_query words them, number guard + fallback. ai_judgment = AI-labelled.
-- @param catalog STRING = solution_builder
-- @param schema STRING = demo_managed_services_incident_cockpit_d849bb
SELECT surface, subject, headline, subline, body, ai_judgment, text_source
FROM IDENTIFIER(:catalog || '.' || :schema || '.gold_insights')
