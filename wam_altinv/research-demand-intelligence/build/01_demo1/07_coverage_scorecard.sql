-- ACME AI Demo Suite — AI Functions: score the WHOLE coverage universe in SQL.
-- One ai_query + ai_analyze_sentiment per covered name over its real 10-K text,
-- joined to client flow, materiality, and the house recommendation.

CREATE OR REPLACE TABLE ${catalog}.${schema}.coverage_scorecard AS
WITH chunks AS (
  SELECT concat('CO_', ticker) AS company_id, ticker, paragraph_idx,
         left(content, 420) AS snip,
         row_number() OVER (PARTITION BY ticker ORDER BY paragraph_idx) AS rn
  FROM ${catalog}.${schema}.filing_chunks
  WHERE doc_type = '10-K'
    AND content RLIKE '(?i)(margin|leverage|debt|guidance|demand|outlook|risk|covenant|backlog|organic|cash flow|interest)'
),
agg AS (
  SELECT company_id, ticker, concat_ws('\n---\n', collect_list(snip)) AS txt
  FROM chunks WHERE rn <= 18 GROUP BY company_id, ticker
),
scored AS (
  SELECT company_id, ticker,
    ai_query('databricks-claude-sonnet-4-6',
      concat(
        'You are an equity research analyst. Based ONLY on these 10-K excerpts, respond with a ',
        'single minified JSON object and nothing else, with keys: ',
        'management_tone (one of Positive, Neutral, Cautious, Negative), ',
        'guidance_direction (one of Raised, Maintained, Lowered, Unclear), ',
        'top_risk (<=8 words), investment_thesis (one sentence <=25 words), ',
        'leverage_concern (true or false). Excerpts:\n', txt)
    ) AS raw,
    ai_analyze_sentiment(txt) AS filing_sentiment
  FROM agg
),
parsed AS (
  SELECT company_id, ticker, filing_sentiment,
    from_json(regexp_extract(raw, '(?s)\\{.*\\}', 0),
      'STRUCT<management_tone:STRING, guidance_direction:STRING, top_risk:STRING, investment_thesis:STRING, leverage_concern:BOOLEAN>') AS j
  FROM scored
),
flow AS (
  SELECT company_id,
         max(CASE WHEN net_client_flow_mm < 0 THEN session_count ELSE 0 END) AS net_sell_streak,
         round(max_by(net_client_flow_mm, date), 1) AS latest_net_flow_mm
  FROM ${catalog}.${schema}.internal_flow_signal GROUP BY company_id
),
mat AS (
  SELECT company_id, count(*) AS material_flag_count
  FROM ${catalog}.${schema}.materiality_flags
  WHERE abs(pct_change) > materiality_threshold GROUP BY company_id
)
SELECT
  u.company_id, u.ticker, u.company_name, u.sector, u.recommendation,
  p.j.management_tone        AS management_tone,
  p.j.guidance_direction     AS guidance_direction,
  p.j.top_risk               AS top_risk,
  p.j.investment_thesis      AS investment_thesis,
  p.j.leverage_concern       AS leverage_concern,
  p.filing_sentiment         AS filing_sentiment,
  coalesce(f.net_sell_streak, 0)        AS net_sell_streak,
  coalesce(f.latest_net_flow_mm, 0)     AS latest_net_flow_mm,
  coalesce(m.material_flag_count, 0)    AS material_flag_count,
  current_timestamp()                   AS scored_ts
FROM ${catalog}.${schema}.covered_universe u
LEFT JOIN parsed p ON p.company_id = u.company_id
LEFT JOIN flow   f ON f.company_id = u.company_id
LEFT JOIN mat    m ON m.company_id = u.company_id;
