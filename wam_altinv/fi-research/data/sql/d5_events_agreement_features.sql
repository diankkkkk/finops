-- ============================================================================
-- D5 (part 2) · silver_categorized_events + silver_cross_source_agreement
--               + silver_signal_features_daily
-- Events: ai_classify over the curated doc subset. Agreement: weekly per-issuer
-- bearish-signal concordance (BA -> HIGH at event weeks, MSFT never HIGH).
-- Signal features: rolling OAS features + covenant z-score per issuer/day.
-- ============================================================================

-- A) silver_categorized_events -----------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.silver_categorized_events
COMMENT 'Per-document event classification via ai_classify over the curated corpus subset. Links to bronze_documents.doc_id.'
AS
WITH corpus AS (
  SELECT regexp_extract(_metadata.file_path, 'edgar/(.*)$', 1) AS rel, value AS doc_text
  FROM read_files('{{vol}}/filings/edgar/', format=>'text', wholeText=>'true')
),
subset AS (
  SELECT doc_id, ticker, doc_type, filed_date, regexp_extract(uc_path,'edgar/(.*)$',1) AS rel
  FROM (
    SELECT doc_id, ticker, doc_type, filed_date, uc_path,
           row_number() OVER (PARTITION BY ticker ORDER BY filed_date DESC) rn
    FROM {{ns}}.bronze_documents WHERE ticker<>'FOMC')
  WHERE ticker IN ('BA','MSFT')
     OR (ticker IN ('JPM','GS','INTC','T','FDX','GE','CVX','NEE','AAPL','NVDA') AND rn=1)
)
SELECT s.doc_id, s.ticker, s.doc_type, s.filed_date,
  ai_classify(substr(c.doc_text,1,4000),
    array('credit_risk','regulatory','guidance','litigation','m_and_a','fundamental_update')) AS event_type,
  'databricks (ai_classify default)' AS model_card
FROM subset s JOIN corpus c ON c.rel = s.rel;

-- B) silver_cross_source_agreement -------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.silver_cross_source_agreement
COMMENT 'Weekly per-issuer cross-source agreement: concordance of bearish signals (spread widening, negative event, deteriorating covenant). HIGH = multiple sources agree. BA -> HIGH at event weeks; MSFT never HIGH (control).'
AS
WITH wk AS (
  SELECT ticker, date_trunc('WEEK', date_key) AS week_start,
         ROUND(max_by(oas_bps,date_key) - min_by(oas_bps,date_key), 2) AS oas_chg_wk
  FROM {{ns}}.silver_issuer_spread_daily
  GROUP BY ticker, date_trunc('WEEK', date_key)
),
covq AS (
  SELECT ticker, period_end_date,
         covenant_headroom < LAG(covenant_headroom) OVER (PARTITION BY ticker ORDER BY period_end_date) AS falling
  FROM {{ns}}.bronze_fundamentals_quarterly
),
ev_rating AS (
  SELECT ticker, date_trunc('WEEK', action_date) AS week_start
  FROM {{ns}}.bronze_rating_actions
  WHERE action_type IN ('DOWNGRADE','WATCH_NEGATIVE') OR (action_type='OUTLOOK_CHANGE' AND new_outlook='Negative')
),
scored AS (
  SELECT
    w.ticker, w.week_start, w.oas_chg_wk,
    (w.oas_chg_wk > 3)                                                      AS s_spread,
    (er.week_start IS NOT NULL
     OR EXISTS (SELECT 1 FROM {{ns}}.bronze_case_studies cs
                WHERE cs.ticker=w.ticker AND cs.start_date IS NOT NULL
                  AND w.week_start BETWEEN date_trunc('WEEK',cs.start_date) AND date_trunc('WEEK',cs.peak_date))) AS s_event,
    coalesce(cq.falling,false)                                             AS s_covenant
  FROM wk w
  LEFT JOIN ev_rating er ON er.ticker=w.ticker AND er.week_start=w.week_start
  LEFT JOIN covq cq ON cq.ticker=w.ticker AND cq.period_end_date <= w.week_start
  QUALIFY row_number() OVER (PARTITION BY w.ticker, w.week_start ORDER BY cq.period_end_date DESC) = 1
)
SELECT ticker, week_start, oas_chg_wk,
  s_spread, s_event, s_covenant,
  CAST(s_spread AS INT)+CAST(s_event AS INT)+CAST(s_covenant AS INT)        AS bearish_count,
  ROUND(100.0*(CAST(s_spread AS INT)+CAST(s_event AS INT)+CAST(s_covenant AS INT))/3.0, 0) AS agreement_pct,
  CASE WHEN CAST(s_spread AS INT)+CAST(s_event AS INT)+CAST(s_covenant AS INT) >= 2 THEN 'HIGH'
       WHEN CAST(s_spread AS INT)+CAST(s_event AS INT)+CAST(s_covenant AS INT) = 1 THEN 'MEDIUM'
       ELSE 'LOW' END                                                       AS agreement_label
FROM scored;

-- C) silver_signal_features_daily --------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.silver_signal_features_daily
COMMENT 'Rolling per-issuer/day signal features: OAS, 1d/7d/30d changes, 60d z-score, and as-of covenant z-score. Feeds the Screen-3 factor model and Screen-1 watchlist.'
AS
WITH base AS (
  SELECT ticker, date_key, oas_bps,
    ROUND(oas_bps - LAG(oas_bps,1)  OVER w, 2) AS oas_chg_1d,
    ROUND(oas_bps - LAG(oas_bps,5)  OVER w, 2) AS oas_chg_7d,
    ROUND(oas_bps - LAG(oas_bps,21) OVER w, 2) AS oas_chg_30d,
    AVG(oas_bps)    OVER w60 AS oas_avg_60d,
    STDDEV(oas_bps) OVER w60 AS oas_std_60d
  FROM {{ns}}.silver_issuer_spread_daily
  WINDOW w AS (PARTITION BY ticker ORDER BY date_key),
         w60 AS (PARTITION BY ticker ORDER BY date_key ROWS BETWEEN 59 PRECEDING AND CURRENT ROW)
)
SELECT b.ticker, b.date_key, b.oas_bps, b.oas_chg_1d, b.oas_chg_7d, b.oas_chg_30d,
  ROUND((b.oas_bps - b.oas_avg_60d)/NULLIF(b.oas_std_60d,0), 2)             AS oas_zscore_60d,
  ROUND((f.covenant_headroom - 1.0)/0.55, 2)                               AS covenant_zscore,
  ROUND(GREATEST(0, (b.oas_bps - b.oas_avg_60d)/NULLIF(b.oas_std_60d,0))
        + GREATEST(0, -(f.covenant_headroom - 1.0)/0.55), 2)               AS conviction_score
FROM base b
LEFT JOIN {{ns}}.bronze_fundamentals_quarterly f
  ON f.ticker = b.ticker AND f.period_end_date <= b.date_key
QUALIFY row_number() OVER (PARTITION BY b.ticker, b.date_key ORDER BY f.period_end_date DESC) = 1;
