-- Gate runs and test results (FR-11 to FR-15). Results are recorded even when a gate fails.
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`gate_run` (
    `gate_id` STRING NOT NULL COMMENT 'T1, T2, T4 or T7.',
    `run_id` STRING NOT NULL COMMENT 'Unique run id (job run id when run as a job).',
    `run_ts` TIMESTAMP NOT NULL COMMENT 'Run time (UTC).',
    `git_sha` STRING NOT NULL COMMENT 'Git SHA of the code under test.',
    `plant` STRING NOT NULL COMMENT 'Planted failure mode, or none for a real run.',
    `passed` BOOLEAN NOT NULL COMMENT 'Gate verdict.',
    `metrics` STRING COMMENT 'JSON metrics.',
    `config` STRING COMMENT 'JSON config (split bounds, endpoint, thresholds, settings).'
) COMMENT 'One row per gate run. Plant runs must fail before the real run counts.';
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`t4_offline_result` (
    `run_id` STRING NOT NULL,
    `run_ts` TIMESTAMP NOT NULL,
    `plant` STRING NOT NULL,
    `scope` STRING NOT NULL COMMENT 'hero or a segment_code.',
    `split` STRING NOT NULL COMMENT 'validation or test.',
    `n_good` BIGINT, `n_fraud` BIGINT,
    `fdr_baseline` DOUBLE, `fdr_inhouse` DOUBLE,
    `catch_baseline` DOUBLE, `catch_inhouse` DOUBLE,
    `t_star` DOUBLE COMMENT 'In-house decline threshold chosen on the validation window (0-999).',
    `relative_reduction` DOUBLE COMMENT '1 - fdr_inhouse / fdr_baseline.',
    `ci_low` DOUBLE, `ci_high` DOUBLE COMMENT 'Bootstrap 95% interval for relative_reduction (hero scope only).',
    `passed` BOOLEAN
) COMMENT 'T4 offline: hero-cohort false-decline rate, in-house vs network DI plus rules, on held-out labeled history.';
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`t4_source_matrix` (
    `run_id` STRING NOT NULL,
    `run_ts` TIMESTAMP NOT NULL,
    `plant` STRING NOT NULL,
    `segment_code` STRING NOT NULL,
    `source` STRING NOT NULL COMMENT 'network_di, plaid, ews or issuer_inhouse (screen labels: Network score, Consortium score, Bureau score, Issuer model).',
    `n_good` BIGINT, `n_fraud` BIGINT COMMENT 'Test-window counts in the segment.',
    `threshold_used` DOUBLE COMMENT 'Chosen on validation in this segment: the highest threshold whose catch is at least the matrix catch (0.80).',
    `fdr` DOUBLE COMMENT 'Test-window false-decline rate at threshold_used.',
    `catch` DOUBLE COMMENT 'Test-window fraud catch at threshold_used.',
    `is_lowest_fdr` BOOLEAN COMMENT 'This source has the lowest test FDR in the segment.'
) COMMENT 'T4 source matrix (AC-25, Genie N6/C14, Spencer 2026-10-20): every source held to the same 80% catch per segment on validation, compared on test.';
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`t1_result` (
    `run_id` STRING NOT NULL,
    `run_ts` TIMESTAMP NOT NULL,
    `plant` STRING NOT NULL,
    `metric` STRING NOT NULL COMMENT 'e2e, server_total, serving_overhead, feature_lookup, qps, qps_pct_of_5000_tps, failures.',
    `percentile` STRING COMMENT 'p50, p95, p99, or null for scalar metrics.',
    `value` DOUBLE COMMENT 'Milliseconds for latency metrics.'
) COMMENT 'T1 latency. End-to-end and serving overhead are separate rows and never merged with T6.';
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`t7_scan_result` (
    `run_id` STRING NOT NULL,
    `run_ts` TIMESTAMP NOT NULL,
    `plant` STRING NOT NULL,
    `schema` STRING NOT NULL,
    `table` STRING NOT NULL,
    `column` STRING NOT NULL,
    `match_count` BIGINT NOT NULL,
    `sample_hash` STRING COMMENT 'SHA-256 of one matched value. Never the value itself.'
) COMMENT 'T7 PAN-shaped value scan, one row per scanned column (UC and Lakebase online store).';
