-- D2 Story Checks — PASS/FAIL per assertion.
WITH c AS (
  SELECT
    (SELECT count(*) FROM {{ns}}.bronze_macro_daily) AS macro_rows,
    (SELECT max(date_key) FROM {{ns}}.bronze_macro_daily) AS macro_max,
    (SELECT count(*) FROM {{ns}}.bronze_macro_daily
       WHERE bbb_oas_bps IS NULL OR hy_oas_bps IS NULL OR ust_10y_pct IS NULL OR vix IS NULL) AS macro_nulls,
    (SELECT count(*) FROM {{ns}}.bronze_macro_daily
       WHERE bbb_oas_bps<=0 OR hy_oas_bps<=0 OR vix<=0 OR hy_oas_bps<bbb_oas_bps) AS macro_implausible,
    -- every macro date is a real trading day in dim_date
    (SELECT count(*) FROM {{ns}}.bronze_macro_daily m
       LEFT JOIN {{ns}}.dim_date d ON m.date_key=d.date_key
       WHERE d.date_key IS NULL) AS macro_orphan_dates,
    -- FOMC: a doc exists for every flagged FOMC date in dim_date
    (SELECT count(*) FROM {{ns}}.dim_date WHERE is_fomc_day) AS fomc_flagged,
    (SELECT count(*) FROM {{ns}}.bronze_fomc) AS fomc_docs,
    (SELECT count(*) FROM {{ns}}.dim_date d
       LEFT JOIN {{ns}}.bronze_fomc f ON d.date_key=f.meeting_date
       WHERE d.is_fomc_day AND f.meeting_date IS NULL) AS fomc_missing,
    (SELECT count(*) FROM {{ns}}.bronze_fomc
       WHERE minutes_text IS NULL OR length(minutes_text) < 1000) AS fomc_empty
)
SELECT 'macro continuous to DEMO_AS_OF' AS assertion,
       concat(CAST(macro_rows AS STRING),' rows, max ',CAST(macro_max AS STRING)) AS observed,
       IF(macro_rows=893 AND macro_max=DATE'{{demo_as_of}}','PASS','FAIL') AS result FROM c
UNION ALL SELECT 'macro no nulls', CAST(macro_nulls AS STRING), IF(macro_nulls=0,'PASS','FAIL') FROM c
UNION ALL SELECT 'macro plausible (OAS>0, HY>=BBB)', CAST(macro_implausible AS STRING), IF(macro_implausible=0,'PASS','FAIL') FROM c
UNION ALL SELECT 'macro dates resolve to dim_date', CAST(macro_orphan_dates AS STRING), IF(macro_orphan_dates=0,'PASS','FAIL') FROM c
UNION ALL SELECT 'FOMC doc per flagged date',
       concat(CAST(fomc_docs AS STRING),' docs / ',CAST(fomc_flagged AS STRING),' flagged'),
       IF(fomc_missing=0 AND fomc_docs=fomc_flagged,'PASS','FAIL') FROM c
UNION ALL SELECT 'FOMC text non-empty', CAST(fomc_empty AS STRING), IF(fomc_empty=0,'PASS','FAIL') FROM c;
