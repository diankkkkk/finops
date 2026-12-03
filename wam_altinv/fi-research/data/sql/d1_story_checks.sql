-- D1 Story Checks — each row returns PASS/FAIL with the observed value.
WITH c AS (
  SELECT
    (SELECT count(*) FROM {{ns}}.dim_issuer) AS issuers,
    (SELECT count(*) FROM {{ns}}.dim_issuer WHERE is_bdc) AS bdcs,
    (SELECT count(*) FROM {{ns}}.dim_issuer WHERE ticker='BA' AND sector='Industrials') AS ba_ind,
    (SELECT count(*) FROM {{ns}}.dim_issuer WHERE is_control) AS controls,
    (SELECT count(*) FROM {{ns}}.dim_strategy WHERE holds_boeing) AS holds_ba,
    (SELECT max(date_key) FROM {{ns}}.dim_date) AS max_date,
    -- gap check: # of distinct weekdays present vs expected weekdays in range
    (SELECT count(*) FROM {{ns}}.dim_date) AS date_rows,
    (SELECT count(*) FROM (
        SELECT explode(sequence(DATE'{{start_date}}', DATE'{{demo_as_of}}', INTERVAL 1 DAY)) d
      ) WHERE dayofweek(d) NOT IN (1,7)) AS expected_weekdays,
    (SELECT count(*) FROM {{ns}}.dim_bond) AS bonds,
    -- orphan bonds: bonds whose ticker is not in dim_issuer
    (SELECT count(*) FROM {{ns}}.dim_bond b
       LEFT JOIN {{ns}}.dim_issuer i ON b.ticker=i.ticker
       WHERE i.ticker IS NULL) AS orphan_bonds,
    -- orphan strategies: benchmark_id not in dim_benchmark
    (SELECT count(*) FROM {{ns}}.dim_strategy s
       LEFT JOIN {{ns}}.dim_benchmark bm ON s.benchmark_id=bm.benchmark_id
       WHERE bm.benchmark_id IS NULL) AS orphan_strats
)
SELECT 'issuers = 44'                AS assertion, CAST(issuers AS STRING)   AS observed, IF(issuers=44,'PASS','FAIL') AS result FROM c
UNION ALL SELECT 'BDCs = 16',            CAST(bdcs AS STRING),            IF(bdcs=16,'PASS','FAIL') FROM c
UNION ALL SELECT 'BA in Industrials',    CAST(ba_ind AS STRING),          IF(ba_ind=1,'PASS','FAIL') FROM c
UNION ALL SELECT 'exactly 1 control',    CAST(controls AS STRING),        IF(controls=1,'PASS','FAIL') FROM c
UNION ALL SELECT 'exactly 1 holds_boeing',CAST(holds_ba AS STRING),       IF(holds_ba=1,'PASS','FAIL') FROM c
UNION ALL SELECT 'dim_date ends DEMO_AS_OF', CAST(max_date AS STRING),    IF(max_date=DATE'{{demo_as_of}}','PASS','FAIL') FROM c
UNION ALL SELECT 'dim_date gap-free',    concat(CAST(date_rows AS STRING),'/',CAST(expected_weekdays AS STRING)), IF(date_rows=expected_weekdays,'PASS','FAIL') FROM c
UNION ALL SELECT 'bonds = 176',          CAST(bonds AS STRING),           IF(bonds=176,'PASS','FAIL') FROM c
UNION ALL SELECT 'no orphan bonds',      CAST(orphan_bonds AS STRING),    IF(orphan_bonds=0,'PASS','FAIL') FROM c
UNION ALL SELECT 'no orphan strategies', CAST(orphan_strats AS STRING),   IF(orphan_strats=0,'PASS','FAIL') FROM c;
