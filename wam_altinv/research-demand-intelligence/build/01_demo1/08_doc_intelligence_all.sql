-- Extend doc_intelligence to the 7 non-hero covered names via per-chunk AI Functions.
-- Citations come for free (each finding keeps its own chunk's doc_title/paragraph_idx).
-- HON/EMR/PH curated findings are preserved (we only delete+reinsert the 7 new names).

DELETE FROM ${catalog}.${schema}.doc_intelligence
WHERE company_id IN ('CO_GE','CO_MMM','CO_ITW','CO_ETN','CO_DOV','CO_ROK','CO_PNR');

INSERT INTO ${catalog}.${schema}.doc_intelligence
WITH cand AS (
  SELECT concat('CO_', ticker) AS company_id, doc_title, paragraph_idx, content,
    row_number() OVER (PARTITION BY ticker ORDER BY
       CASE WHEN content RLIKE '(?i)(covenant|leverage|net debt|interest coverage)' THEN 0
            WHEN content RLIKE '(?i)(margin|organic|backlog|guidance|cash flow)'    THEN 1
            ELSE 2 END, paragraph_idx) AS rn
  FROM ${catalog}.${schema}.filing_chunks
  WHERE ticker IN ('GE','MMM','ITW','ETN','DOV','ROK','PNR')
    AND content RLIKE '(?i)(margin|leverage|debt|guidance|demand|outlook|risk|covenant|backlog|organic|cash flow|interest|segment)'
),
ext AS (
  SELECT company_id, doc_title, paragraph_idx, left(content, 600) AS source_excerpt,
    ai_query('databricks-claude-sonnet-4-6',
      concat(
        'You are an equity research analyst. If this filing excerpt contains a decision-relevant ',
        'finding (KPI change, leverage/debt, management tone, or risk), respond with a single ',
        'minified JSON object {"kpi_name":"<snake_case label>","finding":"<one sentence>",',
        '"value":"<number or short quote or empty string>"}. If not, respond with exactly NONE. ',
        'Excerpt:\n', content)
    ) AS raw
  FROM cand WHERE rn <= 8
),
parsed AS (
  SELECT company_id, doc_title, paragraph_idx, source_excerpt,
    from_json(regexp_extract(raw, '(?s)\\{.*\\}', 0),
      'STRUCT<kpi_name:STRING, finding:STRING, value:STRING>') AS j
  FROM ext
  WHERE raw NOT RLIKE '(?i)^\\s*NONE'
)
SELECT company_id, j.kpi_name, j.finding, j.value, doc_title, paragraph_idx, source_excerpt
FROM parsed
WHERE j.finding IS NOT NULL AND length(j.finding) > 0;
