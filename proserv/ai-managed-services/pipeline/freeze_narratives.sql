-- Freeze AI narrative text (specifications/13-state-and-modes.md).
-- narrative_cache is OUTSIDE the SDP pipeline (a plain Delta table). gold_findings
-- and gold_insights read it first and only call ai_query on a cache MISS (evidence
-- changed). This script records whatever text gold currently shows, so the next
-- pipeline run reproduces it exactly. Run after every pipeline update (job task),
-- and once to seed. Idempotent.
CREATE TABLE IF NOT EXISTS solution_builder.demo_managed_services_incident_cockpit_d849bb.narrative_cache (
  kind STRING NOT NULL,            -- 'finding' | gold_insights.surface
  subject STRING NOT NULL,         -- finding_id | gold_insights.subject
  evidence_hash STRING NOT NULL,   -- sha2 of the exact model input facts
  headline STRING, subline STRING, body STRING, ai_judgment STRING, action STRING,
  text_source STRING,
  frozen_at TIMESTAMP
);

MERGE INTO solution_builder.demo_managed_services_incident_cockpit_d849bb.narrative_cache c
USING (
  SELECT 'finding' AS kind, finding_id AS subject, sha2(evidence, 256) AS evidence_hash,
         title AS headline, CAST(NULL AS STRING) AS subline, summary AS body,
         CAST(NULL AS STRING) AS ai_judgment, recommended_action AS action, text_source
  FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_findings
  UNION ALL
  SELECT surface, subject, sha2(concat_ws('\n', instructions, evidence), 256),
         headline, subline, body, ai_judgment, CAST(NULL AS STRING), text_source
  FROM solution_builder.demo_managed_services_incident_cockpit_d849bb.gold_insights
) s
ON c.kind = s.kind AND c.subject = s.subject AND c.evidence_hash = s.evidence_hash
WHEN NOT MATCHED THEN INSERT (kind, subject, evidence_hash, headline, subline, body, ai_judgment, action, text_source, frozen_at)
  VALUES (s.kind, s.subject, s.evidence_hash, s.headline, s.subline, s.body, s.ai_judgment, s.action, s.text_source, current_timestamp());
