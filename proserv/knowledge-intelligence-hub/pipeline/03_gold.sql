-- Gold: the lifecycle consumption layer.

-- THE HARD-RULE GATE: only Cleared assets with an approved sanitized derivative are discoverable.
CREATE OR REFRESH MATERIALIZED VIEW gold_discoverable_assets AS
SELECT
  a.asset_id, a.title, a.content_type, a.format, a.practice, a.industry, a.geography,
  a.confidentiality_tier, a.source_system, a.native_file_type, a.preview_uri,
  a.author_name, a.owner_partner_id, a.client_alias AS engagement_name,
  a.created_date, a.reuse_count, a.freshness_score,
  a.asset_category, a.topic_area, a.topic_sub,
  a.confidentiality_tier AS required_tier,
  array(a.practice) AS required_practices
FROM silver_assets a
WHERE a.lifecycle_state = 'Cleared'
  AND EXISTS (
    SELECT 1 FROM silver_sanitization s
    WHERE s.asset_id = a.asset_id AND s.decision = 'approved'
  );

-- Sanitization queue: in-sanitization (+ recently cleared) assets with triage detail for the console
CREATE OR REFRESH MATERIALIZED VIEW gold_sanitization_queue AS
SELECT
  a.asset_id, a.title, a.content_type, a.format, a.confidentiality_tier,
  a.source_system, a.native_file_type, a.practice, a.engagement_id,
  a.client_alias AS engagement_name, a.owner_partner_id, a.author_name,
  a.lifecycle_state, a.preview_uri,
  a.asset_category, a.topic_area, a.topic_sub,
  s.san_id, s.triage_route, s.confidence_score, s.decision,
  s.entity_count, s.count_client_name, s.count_person_pii, s.count_financials,
  s.count_project_codename, s.detected_entities,
  s.before_preview_uri, s.after_preview_uri, s.redaction_box_coords, s.timestamp AS san_timestamp
FROM silver_assets a
JOIN silver_sanitization s ON a.asset_id = s.asset_id
WHERE a.lifecycle_state IN ('In-sanitization', 'Cleared');

-- Asset lifecycle: drives Enrich (stale / retirement / dedup)
CREATE OR REFRESH MATERIALIZED VIEW gold_asset_lifecycle AS
SELECT
  asset_id, title, practice, content_type, lifecycle_state, freshness_score,
  is_stale, retirement_flag, dedup_cluster_id, is_canonical, reuse_count,
  last_reviewed_date, owner_partner_id, owner_partner_name, confidentiality_tier
FROM silver_assets;

-- Knowledge health: the MEASURE aggregate (dims: snapshot_date, practice, tier)
-- Asset-state metrics snapshot as of today; search metrics rolled up by event date.
CREATE OR REFRESH MATERIALIZED VIEW gold_knowledge_health AS
WITH asset_snapshot AS (
  SELECT
    current_date() AS snapshot_date,
    practice,
    confidentiality_tier,
    COUNT(*) AS total_assets,
    SUM(CASE WHEN lifecycle_state = 'Cleared' THEN 1 ELSE 0 END) AS cleared_assets,
    SUM(CASE WHEN is_stale THEN 1 ELSE 0 END) AS stale_assets,
    SUM(CASE WHEN confidentiality_tier >= 2 THEN 1 ELSE 0 END) AS tier_2_3_assets,
    SUM(reuse_count) AS total_reuse
  FROM silver_assets
  GROUP BY practice, confidentiality_tier
),
-- sanitization throughput by clear date (approx: use san timestamp date), spread across practice/tier
throughput AS (
  SELECT
    CAST(s.timestamp AS DATE) AS snapshot_date,
    a.practice,
    a.confidentiality_tier,
    COUNT(*) AS sanitized_count
  FROM silver_sanitization s
  JOIN silver_assets a ON s.asset_id = a.asset_id
  WHERE s.decision = 'approved'
  GROUP BY CAST(s.timestamp AS DATE), a.practice, a.confidentiality_tier
),
-- search events rolled to practice/tier via the user's practice + clicked asset's tier (approximation)
search AS (
  SELECT
    e.event_date AS snapshot_date,
    COALESCE(p.practice, 'Strategy') AS practice,
    COALESCE(a.confidentiality_tier, 1) AS confidentiality_tier,
    COUNT(*) AS search_events,
    SUM(CASE WHEN e.clicked_asset_id IS NOT NULL THEN 1 ELSE 0 END) AS search_success,
    SUM(e.entitlement_filtered_count) AS entitlement_blocks
  FROM silver_retrieval_events e
  LEFT JOIN bronze_people p ON e.user_id = p.person_id
  LEFT JOIN silver_assets a ON e.clicked_asset_id = a.asset_id
  GROUP BY e.event_date, COALESCE(p.practice, 'Strategy'), COALESCE(a.confidentiality_tier, 1)
)
SELECT
  COALESCE(a.snapshot_date, t.snapshot_date, s.snapshot_date) AS snapshot_date,
  COALESCE(a.practice, t.practice, s.practice) AS practice,
  COALESCE(a.confidentiality_tier, t.confidentiality_tier, s.confidentiality_tier) AS confidentiality_tier,
  COALESCE(a.total_assets, 0) AS total_assets,
  COALESCE(a.cleared_assets, 0) AS cleared_assets,
  COALESCE(a.stale_assets, 0) AS stale_assets,
  COALESCE(a.tier_2_3_assets, 0) AS tier_2_3_assets,
  COALESCE(t.sanitized_count, 0) AS sanitized_count,
  COALESCE(a.total_reuse, 0) AS total_reuse,
  COALESCE(s.search_events, 0) AS search_events,
  COALESCE(s.search_success, 0) AS search_success,
  COALESCE(s.entitlement_blocks, 0) AS entitlement_blocks
FROM asset_snapshot a
FULL OUTER JOIN throughput t
  ON a.practice = t.practice AND a.confidentiality_tier = t.confidentiality_tier AND a.snapshot_date = t.snapshot_date
FULL OUTER JOIN search s
  ON COALESCE(a.practice, t.practice) = s.practice
  AND COALESCE(a.confidentiality_tier, t.confidentiality_tier) = s.confidentiality_tier
  AND COALESCE(a.snapshot_date, t.snapshot_date) = s.snapshot_date;
