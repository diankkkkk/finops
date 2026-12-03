-- Silver: parse JSON, join, classify. NOW threshold for staleness.

-- people: parse entitlement_practices JSON array
CREATE OR REFRESH MATERIALIZED VIEW silver_people AS
SELECT
  person_id, name, role, practice, geography,
  from_json(entitlement_practices, 'array<string>') AS entitlement_practices,
  entitlement_max_tier
FROM bronze_people;

-- assets joined to engagement + author/owner names; staleness flags
CREATE OR REFRESH MATERIALIZED VIEW silver_assets (
  CONSTRAINT valid_asset EXPECT (asset_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_tier EXPECT (confidentiality_tier BETWEEN 0 AND 3),
  CONSTRAINT valid_state EXPECT (lifecycle_state IS NOT NULL)
)
AS SELECT
  a.asset_id, a.title, a.content_type, a.format, a.confidentiality_tier,
  a.lifecycle_state, a.practice, a.industry, a.geography,
  a.engagement_id, e.engagement_name, e.client_alias,
  a.author_id, au.name AS author_name,
  a.owner_partner_id, ow.name AS owner_partner_name,
  CAST(a.created_date AS DATE) AS created_date,
  CAST(a.last_reviewed_date AS DATE) AS last_reviewed_date,
  a.source_system, a.native_file_type, a.native_object_id, a.preview_uri,
  a.page_count, a.reuse_count, a.freshness_score, a.retirement_flag,
  a.dedup_cluster_id, a.is_canonical,
  a.asset_category, a.topic_area, a.topic_sub,
  (datediff(current_date(), CAST(a.last_reviewed_date AS DATE)) > 730) AS is_stale,
  (a.confidentiality_tier >= 2) AS is_tier_2_or_3
FROM bronze_assets a
LEFT JOIN bronze_engagements e ON a.engagement_id = e.engagement_id
LEFT JOIN bronze_people au ON a.author_id = au.person_id
LEFT JOIN bronze_people ow ON a.owner_partner_id = ow.person_id;

-- sanitization: parse detected_entities + redaction coords, derive typed counts (the ai_classify/ai_extract signal)
CREATE OR REFRESH MATERIALIZED VIEW silver_sanitization (
  CONSTRAINT valid_san EXPECT (san_id IS NOT NULL) ON VIOLATION DROP ROW,
  CONSTRAINT valid_conf EXPECT (confidence_score BETWEEN 0 AND 1)
)
AS
WITH parsed AS (
  SELECT
    s.san_id, s.asset_id, s.run_id,
    from_json(s.detected_entities,
      'array<struct<entity_type:string,text:string,page:int,confidence:double>>') AS detected_entities,
    s.entity_count, s.confidence_score, s.triage_route, s.reviewer_id, s.decision,
    s.before_preview_uri, s.after_preview_uri,
    s.redaction_box_coords, s.timestamp
  FROM bronze_sanitization_log s
)
SELECT
  p.*,
  a.confidentiality_tier, a.content_type, a.practice, a.lifecycle_state,
  size(filter(p.detected_entities, x -> x.entity_type = 'client_name')) AS count_client_name,
  size(filter(p.detected_entities, x -> x.entity_type = 'person_pii')) AS count_person_pii,
  size(filter(p.detected_entities, x -> x.entity_type = 'financials')) AS count_financials,
  size(filter(p.detected_entities, x -> x.entity_type = 'project_codename')) AS count_project_codename,
  -- Independent SECOND-PASS detector for the offline corpus (mirrors the app's
  -- runtime cross-check). ai_query runs a strict, high-recall PII/entity
  -- extraction over the asset's available text signal (title + the primary
  -- detected spans), so later precision/recall analysis has a second signal to
  -- compare against detected_entities. from_json returns NULL on a bad parse.
  from_json(
    ai_query(
      'databricks-gpt-5-4-mini',
      CONCAT(
        'You are a strict, HIGH-RECALL PII and sensitive-entity detector auditing a consulting document. ',
        'Independently find EVERY span that could identify the client, a person, money, a specific number or date, ',
        'another company, or a project codename. Return ONLY a raw JSON array (no markdown) of objects ',
        '{"entity_type":"<client_name|person_pii|financials|number|date|competitor|project_codename>","text":"<exact span>","confidence":<0..1>}. ',
        'List each distinct identifier once.\n\nTEXT:\n',
        COALESCE(a.title, ''), '. ',
        COALESCE(array_join(transform(p.detected_entities, x -> x.text), ', '), '')
      )
    ),
    'array<struct<entity_type:string,text:string,confidence:double>>'
  ) AS detected_entities_secondary
FROM parsed p
LEFT JOIN bronze_assets a ON p.asset_id = a.asset_id;

-- retrieval events: parse returned_asset_ids array
CREATE OR REFRESH MATERIALIZED VIEW silver_retrieval_events AS
SELECT
  event_id, user_id, query_text,
  from_json(returned_asset_ids, 'array<string>') AS returned_asset_ids,
  entitlement_filtered_count, clicked_asset_id, reused_flag,
  CAST(timestamp AS TIMESTAMP) AS event_ts,
  CAST(timestamp AS DATE) AS event_date
FROM bronze_retrieval_events;
