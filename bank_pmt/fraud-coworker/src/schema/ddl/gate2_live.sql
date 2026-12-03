-- Gate 2 live-mode tables (FR-4, FR-5). Run by the jobs that write them (feed_simulator, injector_pick,
-- segment_metrics_eval) with ${catalog} substituted. CREATE TABLE IF NOT EXISTS only: a rerun never drops a row or a grant. Their
-- grants are in src/schema/grants/gate2_grants.sql; re-run apply_grants_gate2 once they exist.
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`feed_event` (
    `event_id` STRING NOT NULL COMMENT '<simulator_run_id>-<seq> for the simulator; a uuid for an injected send.',
    `simulator_run_id` STRING COMMENT 'feed_simulator Jobs run id. NULL for an injected send (the app sends it).',
    `scored_at` TIMESTAMP NOT NULL COMMENT 'When the endpoint response arrived.',
    `authorization_id` BIGINT NOT NULL,
    `request` STRING NOT NULL COMMENT 'JSON: the scoring request as sent (gate 1 Interface, replay_ref set).',
    `response` STRING NOT NULL COMMENT 'JSON: the endpoint response as returned.',
    `context` STRING NOT NULL COMMENT 'JSON: account facts, ground truth and the host outcome (the app AuthContext shape).',
    `routing_version` STRING NOT NULL COMMENT 'routing_version of the response.',
    `injected` BOOLEAN NOT NULL COMMENT 'true for a POST /api/feed/inject-next send.'
) COMMENT 'Live feed: every authorization the simulated auth host sent to fraud-demo-scoring, with the response. Replayed from the test window of labeled history; not an industry data model entity.';

CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`injector_pick` (
    `pick_id` STRING NOT NULL,
    `picked_at` TIMESTAMP NOT NULL,
    `picked_by_run_id` STRING NOT NULL COMMENT 'injector_pick Jobs run id.',
    `authorization_id` BIGINT NOT NULL,
    `request` STRING NOT NULL COMMENT 'JSON: the scoring request the injector sends.',
    `context` STRING NOT NULL COMMENT 'JSON: account facts and ground truth (AuthContext shape).',
    `response` STRING NOT NULL COMMENT 'JSON: the live endpoint response at pick time (routing version N, recommendation decline).',
    `routing_version` STRING NOT NULL,
    `issuer_score` DOUBLE NOT NULL COMMENT 'Live issuer_inhouse score at pick time; below t_star, so the proposed routing approves it.',
    `t_star` DOUBLE NOT NULL,
    `t4_run_id` STRING NOT NULL COMMENT 'fraud_ops.t4_offline_result run that supplied t_star.',
    `pick_query` STRING NOT NULL COMMENT 'The SQL that listed the candidates.'
) COMMENT 'FR-4 injector: the one scripted hero-cohort authorization sent on cue, chosen by its live response (Genie S17). Rechecked by the day-of health check.';

CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud`.`segment_metrics` (
    `metrics_run_id` STRING NOT NULL COMMENT 'One refresh: sm-<segment_metrics_eval Jobs run id>.',
    `mlflow_run_id` STRING NOT NULL COMMENT 'The MLflow run that logged this refresh.',
    `t4_run_id` STRING NOT NULL COMMENT 'The fraud_ops.t4_offline_result run that supplied t_star.',
    `computed_at` TIMESTAMP NOT NULL,
    `window_start` TIMESTAMP NOT NULL COMMENT 'First authorization of the T4 test split.',
    `window_end` TIMESTAMP NOT NULL COMMENT 'Last authorization of the T4 test split.',
    `window_label` STRING NOT NULL COMMENT 'the last <n> days, generated from the window.',
    `scope` STRING NOT NULL COMMENT 'segment (72 segments x 4 sources) or hero (the tier-filtered hero cohort).',
    `segment_code` STRING NOT NULL COMMENT 'The segment, or HERO for scope hero.',
    `score_source` STRING NOT NULL COMMENT 'network_di, plaid, ews or issuer_inhouse.',
    `decision_rule` STRING NOT NULL,
    `threshold_used` DOUBLE COMMENT '0 to 999.',
    `t_star` DOUBLE NOT NULL,
    `n_auth` BIGINT NOT NULL,
    `n_good` BIGINT NOT NULL,
    `n_fraud` BIGINT NOT NULL,
    `declined_good` BIGINT NOT NULL,
    `declined_fraud` BIGINT NOT NULL,
    `false_decline_rate` DOUBLE COMMENT 'declined_good / n_good.',
    `fraud_catch` DOUBLE COMMENT 'declined_fraud / n_fraud.',
    `approval_rate` DOUBLE COMMENT 'approved / n_auth; a referral is not approved.',
    `is_hero_segment` BOOLEAN NOT NULL
) COMMENT 'Derived F7 comparison on labeled history; not an industry data model entity. False-decline rate, fraud catch and approval rate by segment and score source on the T4 test window, one MLflow run per refresh.';
