-- D5 Story Checks — PASS/FAIL per assertion.
WITH
-- BA covenant z-score non-increasing over filed_date (monotonic deterioration)
ba_z AS (
  SELECT covenant_zscore, LAG(covenant_zscore) OVER (ORDER BY filed_date) prev
  FROM {{ns}}.silver_extracted_sentiment WHERE ticker='BA'),
ba_z_bad AS (SELECT count(*) c FROM ba_z WHERE prev IS NOT NULL AND covenant_zscore > prev),
-- tone: BA mean vs MSFT mean; BA fresh/fallen-angel docs negative; MSFT non-negative
tone AS (SELECT
  (SELECT avg(mgmt_tone_score) FROM {{ns}}.silver_extracted_sentiment WHERE ticker='BA') ba_avg,
  (SELECT avg(mgmt_tone_score) FROM {{ns}}.silver_extracted_sentiment WHERE ticker='MSFT') msft_avg,
  (SELECT mgmt_tone_score FROM {{ns}}.silver_extracted_sentiment WHERE ticker='BA' AND filed_date=DATE'{{demo_as_of}}') ba_fresh,
  (SELECT avg(mgmt_tone_score) FROM {{ns}}.silver_extracted_sentiment
     WHERE ticker='BA' AND doc_type IN ('10-Q','10-K') AND filed_date BETWEEN DATE'2025-01-01' AND DATE'2025-09-05') ba_pre_fa),
-- cross-source agreement: BA HIGH at the 3 event weeks; MSFT never HIGH
agr AS (SELECT
  (SELECT count(*) FROM {{ns}}.silver_cross_source_agreement
     WHERE ticker='BA' AND agreement_label='HIGH'
       AND week_start IN (date_trunc('WEEK',DATE'2024-01-31'), date_trunc('WEEK',DATE'2025-09-05'), date_trunc('WEEK',DATE'{{demo_as_of}}'))) ba_high_events,
  (SELECT count(*) FROM {{ns}}.silver_cross_source_agreement WHERE ticker='MSFT' AND agreement_label='HIGH') msft_high),
-- integrity: every sentiment row has model_card + resolvable doc_id
integ AS (SELECT
  (SELECT count(*) FROM {{ns}}.silver_extracted_sentiment WHERE model_card IS NULL) no_model,
  (SELECT count(*) FROM {{ns}}.silver_extracted_sentiment s
     LEFT JOIN {{ns}}.bronze_documents d ON s.doc_id=d.doc_id WHERE d.doc_id IS NULL) orphan),
feat AS (SELECT count(*) c, sum(CASE WHEN oas_chg_7d IS NULL AND date_key>DATE'2023-03-01' THEN 1 ELSE 0 END) bad
         FROM {{ns}}.silver_signal_features_daily)
SELECT 'BA covenant z-score monotonic ↓'         AS assertion, CAST((SELECT c FROM ba_z_bad) AS STRING) AS observed, IF((SELECT c FROM ba_z_bad)=0,'PASS','FAIL') AS result
UNION ALL SELECT 'BA mean tone < MSFT mean tone', concat(CAST(round((SELECT ba_avg FROM tone),2) AS STRING),' vs ',CAST(round((SELECT msft_avg FROM tone),2) AS STRING)), IF((SELECT ba_avg FROM tone) < (SELECT msft_avg FROM tone),'PASS','FAIL')
UNION ALL SELECT 'BA fresh-escalation tone < 0', CAST((SELECT ba_fresh FROM tone) AS STRING), IF((SELECT ba_fresh FROM tone) < 0,'PASS','FAIL')
UNION ALL SELECT 'BA tone negative pre-fallen-angel earnings', CAST(round((SELECT ba_pre_fa FROM tone),2) AS STRING), IF((SELECT ba_pre_fa FROM tone) < 0,'PASS','FAIL')
UNION ALL SELECT 'MSFT tone non-negative (control)', CAST(round((SELECT msft_avg FROM tone),2) AS STRING), IF((SELECT msft_avg FROM tone) >= 0,'PASS','FAIL')
UNION ALL SELECT 'BA cross-source HIGH at 3 event weeks', CAST((SELECT ba_high_events FROM agr) AS STRING), IF((SELECT ba_high_events FROM agr)=3,'PASS','FAIL')
UNION ALL SELECT 'MSFT never HIGH agreement (control)', CAST((SELECT msft_high FROM agr) AS STRING), IF((SELECT msft_high FROM agr)=0,'PASS','FAIL')
UNION ALL SELECT 'sentiment rows have model_card', CAST((SELECT no_model FROM integ) AS STRING), IF((SELECT no_model FROM integ)=0,'PASS','FAIL')
UNION ALL SELECT 'sentiment links to bronze_documents', CAST((SELECT orphan FROM integ) AS STRING), IF((SELECT orphan FROM integ)=0,'PASS','FAIL')
UNION ALL SELECT 'signal_features populated (44×893)', CAST((SELECT c FROM feat) AS STRING), IF((SELECT c FROM feat)=44*893,'PASS','FAIL');
