-- D4 Story Checks — PASS/FAIL per assertion.
WITH bd AS (SELECT * FROM {{ns}}.bronze_documents),
fa_txt AS (
  SELECT value AS t FROM read_files(
    '{{vol}}/filings/edgar/BA/8K_2025-09-05_SYNTH_fallen_angel.txt',
    format=>'text', wholeText=>'true')
)
SELECT 'every doc: uc_path + hash + ingest_ts non-null' AS assertion,
       CAST((SELECT count(*) FROM bd WHERE uc_path IS NULL OR file_hash IS NULL OR ingest_ts IS NULL) AS STRING) AS observed,
       IF((SELECT count(*) FROM bd WHERE uc_path IS NULL OR file_hash IS NULL OR ingest_ts IS NULL)=0,'PASS','FAIL') AS result
UNION ALL SELECT 'all 44 issuers have >=1 filing',
       CAST((SELECT count(DISTINCT ticker) FROM bd WHERE ticker<>'FOMC') AS STRING),
       IF((SELECT count(DISTINCT ticker) FROM bd WHERE ticker<>'FOMC')=44,'PASS','FAIL')
UNION ALL SELECT 'FOMC docs linked (27)',
       CAST((SELECT count(*) FROM bd WHERE ticker='FOMC') AS STRING),
       IF((SELECT count(*) FROM bd WHERE ticker='FOMC')=27,'PASS','FAIL')
UNION ALL SELECT 'BA spans arc: history doc (<2024-01)',
       CAST((SELECT count(*) FROM bd WHERE ticker='BA' AND filed_date<DATE'2024-01-01') AS STRING),
       IF((SELECT count(*) FROM bd WHERE ticker='BA' AND filed_date<DATE'2024-01-01')>=1,'PASS','FAIL')
UNION ALL SELECT 'BA spans arc: door-plug 8-K (2024-01..02)',
       CAST((SELECT count(*) FROM bd WHERE ticker='BA' AND doc_type='8-K' AND filed_date BETWEEN DATE'2024-01-01' AND DATE'2024-02-29') AS STRING),
       IF((SELECT count(*) FROM bd WHERE ticker='BA' AND doc_type='8-K' AND filed_date BETWEEN DATE'2024-01-01' AND DATE'2024-02-29')>=1,'PASS','FAIL')
UNION ALL SELECT 'BA spans arc: fallen-angel (2025 synthetic)',
       CAST((SELECT count(*) FROM bd WHERE ticker='BA' AND is_synthetic AND filed_date BETWEEN DATE'2025-07-01' AND DATE'2025-12-31') AS STRING),
       IF((SELECT count(*) FROM bd WHERE ticker='BA' AND is_synthetic AND filed_date BETWEEN DATE'2025-07-01' AND DATE'2025-12-31')>=1,'PASS','FAIL')
UNION ALL SELECT 'BA spans arc: fresh escalation (2026-06)',
       CAST((SELECT count(*) FROM bd WHERE ticker='BA' AND is_synthetic AND filed_date>=DATE'2026-05-01') AS STRING),
       IF((SELECT count(*) FROM bd WHERE ticker='BA' AND is_synthetic AND filed_date>=DATE'2026-05-01')>=1,'PASS','FAIL')
UNION ALL SELECT 'covenant passage exists (5.8x vs 6.0x, page 3)',
       IF((SELECT t FROM fa_txt) LIKE '%net debt-to-EBITDA ratio of 5.8x%6.0x%','found','missing'),
       IF((SELECT t FROM fa_txt) LIKE '%net debt-to-EBITDA ratio of 5.8x%6.0x%','PASS','FAIL');
