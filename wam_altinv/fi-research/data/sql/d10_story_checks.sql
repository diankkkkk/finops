-- D10 Story Checks — PASS/FAIL per assertion.
WITH lead AS (
  SELECT lead_ticker, generated_at FROM {{ns}}.app_morning_briefings
  QUALIFY row_number() OVER (ORDER BY section_order) = 1),
orphan AS (  -- citations not resolving to a doc, or page beyond page_count
  SELECT count(*) c FROM {{ns}}.alert_citations c
  LEFT JOIN {{ns}}.bronze_documents d ON d.doc_id = c.doc_id
  WHERE d.doc_id IS NULL OR c.page_no > d.page_count OR c.page_no < 1),
cit AS (SELECT count(*) n FROM {{ns}}.alert_citations),
memo AS (SELECT * FROM {{ns}}.escalation_memos WHERE ticker='BA'),
memo_lineage AS (
  SELECT count(*) c FROM {{ns}}.escalation_memos m
  JOIN {{ns}}.gold_strategy_drift g ON g.drift_id = m.lineage_ref WHERE m.ticker='BA'),
-- verify the fresh-escalation covenant snippet is verbatim in the volume doc
fresh_txt AS (
  SELECT value t FROM read_files('{{vol}}/filings/edgar/BA/8K_{{demo_as_of}}_SYNTH_fresh_escalation.txt',
                                 format=>'text', wholeText=>'true'))
SELECT 'briefing top section leads with Boeing' AS assertion, (SELECT lead_ticker FROM lead) AS observed,
       IF((SELECT lead_ticker FROM lead)='BA','PASS','FAIL') AS result
UNION ALL SELECT 'briefing generated_at = DEMO_AS_OF', CAST(to_date((SELECT generated_at FROM lead)) AS STRING), IF(to_date((SELECT generated_at FROM lead))=DATE'{{demo_as_of}}','PASS','FAIL')
UNION ALL SELECT 'no orphan citations', CAST((SELECT c FROM orphan) AS STRING), IF((SELECT c FROM orphan)=0,'PASS','FAIL')
UNION ALL SELECT 'citations present (≥3)', CAST((SELECT n FROM cit) AS STRING), IF((SELECT n FROM cit)>=3,'PASS','FAIL')
UNION ALL SELECT 'escalation memo names BA', (SELECT ticker FROM memo), IF((SELECT ticker FROM memo)='BA','PASS','FAIL')
UNION ALL SELECT 'memo cites breached constraint', (SELECT breached_constraint FROM memo), IF((SELECT breached_constraint FROM memo)='IG_ONLY','PASS','FAIL')
UNION ALL SELECT 'memo has concrete action (trim/reallocate)', substr((SELECT recommended_action FROM memo),1,28), IF(lower((SELECT recommended_action FROM memo)) LIKE '%trim%' OR lower((SELECT recommended_action FROM memo)) LIKE '%reallocate%','PASS','FAIL')
UNION ALL SELECT 'memo lineage resolves to drift', CAST((SELECT c FROM memo_lineage) AS STRING), IF((SELECT c FROM memo_lineage)=1,'PASS','FAIL')
UNION ALL SELECT 'cited covenant snippet verbatim in doc', IF((SELECT t FROM fresh_txt) LIKE '%6.1x, exceeding the maximum permitted leverage covenant of 6.0x%','found','missing'), IF((SELECT t FROM fresh_txt) LIKE '%6.1x, exceeding the maximum permitted leverage covenant of 6.0x%','PASS','FAIL');
