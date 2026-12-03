-- ============================================================================
-- D5 · silver_extracted_sentiment — FM-API extraction over the document corpus.
-- REAL ai_query management-tone scoring (sonnet for BA hero, haiku for the rest)
-- on a curated doc subset (all BA + all MSFT + a per-sector sample), to control
-- cost. covenant_zscore is sourced deterministically from the D3 quarterly
-- fundamentals (guarantees BA's monotonic deterioration); surprise_score derived
-- from covenant deviation. Every row carries a model_card and a doc_id FK.
-- ============================================================================

CREATE OR REPLACE TABLE {{ns}}.silver_extracted_sentiment
COMMENT 'Per-document FM-extracted signals: management tone (real ai_query), covenant z-score (from fundamentals), surprise score, model card. Links to bronze_documents.doc_id. BA tone deteriorates / covenant z-score falls; MSFT stays neutral (control).'
AS
WITH corpus AS (
  SELECT regexp_extract(_metadata.file_path, 'edgar/(.*)$', 1) AS rel, value AS doc_text
  FROM read_files('{{vol}}/filings/edgar/',
                  format=>'text', wholeText=>'true')
),
docs AS (
  SELECT doc_id, ticker, doc_type, filed_date, is_synthetic,
         regexp_extract(uc_path, 'edgar/(.*)$', 1) AS rel,
         row_number() OVER (PARTITION BY ticker ORDER BY filed_date DESC) AS rn
  FROM {{ns}}.bronze_documents
  WHERE ticker <> 'FOMC'
),
subset AS (
  SELECT * FROM docs
  WHERE ticker IN ('BA','MSFT')
     OR (ticker IN ('JPM','GS','INTC','T','FDX','GE','CVX','NEE','AAPL','NVDA') AND rn = 1)
),
joined AS (
  SELECT s.doc_id, s.ticker, s.doc_type, s.filed_date, s.is_synthetic, c.doc_text
  FROM subset s JOIN corpus c ON c.rel = s.rel
),
prompts AS (
  SELECT j.*,
    concat('You are a credit analyst. Read this excerpt from a ', j.doc_type,
           ' filing for ', j.ticker,
           '. Rate MANAGEMENT TONE about the company''s credit and financial outlook on a scale from -1.0 (very negative / distressed) to 1.0 (very positive / confident). Respond with ONLY a number between -1 and 1.\n\n',
           substr(j.doc_text, 1, 6000)) AS prompt
  FROM joined j
),
scored AS (
  -- BA hero -> sonnet
  SELECT doc_id, ticker, doc_type, filed_date, is_synthetic,
         try_cast(ai_query('databricks-claude-sonnet-4-5', prompt) AS DOUBLE) AS mgmt_tone_score,
         'databricks-claude-sonnet-4-5' AS model
  FROM prompts WHERE ticker = 'BA'
  UNION ALL
  -- everything else -> haiku
  SELECT doc_id, ticker, doc_type, filed_date, is_synthetic,
         try_cast(ai_query('databricks-claude-haiku-4-5', prompt) AS DOUBLE) AS mgmt_tone_score,
         'databricks-claude-haiku-4-5' AS model
  FROM prompts WHERE ticker <> 'BA'
)
SELECT
  sc.doc_id, sc.ticker, sc.doc_type, sc.filed_date, sc.is_synthetic,
  ROUND(sc.mgmt_tone_score, 3)                                   AS mgmt_tone_score,
  ROUND((f.covenant_headroom - 1.0) / 0.55, 2)                   AS covenant_zscore,
  f.debt_to_ebitda, f.covenant_headroom,
  ROUND(LEAST(1.0, GREATEST(0.0, ABS((f.covenant_headroom - 1.0)/0.55)/3.0
                                   + CASE WHEN sc.is_synthetic THEN 0.30 ELSE 0.0 END)), 2) AS surprise_score,
  sc.model                                                       AS model_card
FROM scored sc
LEFT JOIN {{ns}}.bronze_fundamentals_quarterly f
  ON f.ticker = sc.ticker AND f.period_end_date <= sc.filed_date
QUALIFY row_number() OVER (PARTITION BY sc.doc_id ORDER BY f.period_end_date DESC) = 1;

ALTER TABLE {{ns}}.silver_extracted_sentiment ALTER COLUMN doc_id COMMENT 'FK to bronze_documents.doc_id.';
ALTER TABLE {{ns}}.silver_extracted_sentiment ALTER COLUMN mgmt_tone_score COMMENT 'Management tone (-1 very negative .. 1 very positive), extracted by ai_query (model in model_card).';
ALTER TABLE {{ns}}.silver_extracted_sentiment ALTER COLUMN covenant_zscore COMMENT 'Standardized covenant headroom (from bronze_fundamentals_quarterly). Negative = tight/deteriorating. BA falls monotonically across the arc.';
ALTER TABLE {{ns}}.silver_extracted_sentiment ALTER COLUMN model_card COMMENT 'FM endpoint used for the tone extraction.';
