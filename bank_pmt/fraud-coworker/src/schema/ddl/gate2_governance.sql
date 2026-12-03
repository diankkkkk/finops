-- Gate 2 governance tables (FR-8, FR-11, FR-14). Run by job apply_grants_gate2 before the grants, with
-- ${catalog} substituted. CREATE TABLE IF NOT EXISTS only: a rerun never drops a row or a grant.
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`routing_proposal` (
    `proposal_id` STRING NOT NULL COMMENT 'prop-<yyyymmdd>-<seq>.',
    `created_at` TIMESTAMP NOT NULL,
    `proposed_by` STRING NOT NULL COMMENT 'Agent SP application id. The attestor also checks the Delta commit author (P10).',
    `proposed_by_name` STRING,
    `agent_run_id` STRING COMMENT 'portfolio_agent Jobs run id, digit-grouped like fraud_ops.gate_run.run_id (T7).',
    `thread_id` STRING,
    `mlflow_trace_id` STRING,
    `segment_codes` ARRAY<STRING> NOT NULL,
    `current_rows` STRING NOT NULL COMMENT 'JSON: the active routing rows the proposal was drafted against.',
    `proposed_rows` STRING NOT NULL COMMENT 'JSON: the routing rows version N+1 would write.',
    `replay` STRING NOT NULL COMMENT 'JSON: fraud.replay_routing output the card numbers come from.',
    `card` STRING NOT NULL COMMENT 'JSON: title and the card rails, rendered by fraud.draft_routing_proposal.',
    `evidence_refs` ARRAY<STRING> NOT NULL,
    `trail` STRING NOT NULL COMMENT 'JSON array of {seq, event, source, time, content_hash}.',
    `proposal_digest` STRING NOT NULL COMMENT 'sha256 of canonical JSON {proposal_id, segment_codes, current_rows, proposed_rows, replay, evidence_refs}.',
    `copy_check` STRING COMMENT 'JSON copy scorer results.',
    `run_id` STRING COMMENT 'Per-presenter runs: the run this copy belongs to (src/agent/copy_proposal.py). NULL for the agent''s own draft.'
) COMMENT 'Routing proposals drafted by the portfolio agent, one row per draft, appended by the agent SP only. Change Data Feed is on from version 0 so the approval attestor can read each row''s insert commit (_commit_version) and that commit''s author (DESCRIBE HISTORY userName, Genie P10).'
TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true', 'delta.appendOnly' = 'true');
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`routing_change_audit` (
    `rule_version_id` BIGINT NOT NULL,
    `segment_code` STRING NOT NULL,
    `version_number` STRING NOT NULL,
    `proposal_id` STRING NOT NULL,
    `proposal_digest` STRING NOT NULL COMMENT 'The FR-11 step 5 recovery key: a retry that finds these rows only replays the Lakebase step.',
    `kit_proposal_digest` STRING NOT NULL,
    `approval_envelope_digest` STRING NOT NULL,
    `idempotency_key` STRING NOT NULL,
    `proposer_subject` STRING NOT NULL,
    `approver_subject` STRING NOT NULL,
    `approver_email` STRING NOT NULL,
    `executed_at` TIMESTAMP NOT NULL,
    `lakebase_committed_at` TIMESTAMP COMMENT 'NULL: UC is written before the Lakebase commit (FR-11 order); the kit execution row holds the commit.',
    `run_id` STRING COMMENT 'Per-presenter runs: the run this approval belonged to (its rows are in idm_ext.rule_version_run). NULL: live routing.'
) COMMENT 'One row per segment written by an approved routing change, appended on the approver''s OBO session inside the approval broker dispatch. T5 fails on any fraud.rule_version row past the seed with no row here.'
TBLPROPERTIES ('delta.appendOnly' = 'true');
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`t5_refusal` (
    `run_id` STRING NOT NULL COMMENT 'gate_t5 Jobs run id, digit-grouped like fraud_ops.gate_run.run_id (T7).',
    `plant` STRING NOT NULL,
    `layer` STRING NOT NULL COMMENT 'approval_broker, uc_grant or lakebase_role.',
    `principal` STRING NOT NULL COMMENT 'Who made the attempt, as the workspace saw it (current_user / SCIM Me).',
    `attempt` STRING NOT NULL COMMENT 'The call or SQL shape attempted. No values that could be a credential.',
    `target` STRING NOT NULL COMMENT 'The table or tool the attempt aimed at (the scratch probe under a plant).',
    `refused` BOOLEAN NOT NULL,
    `error_class` STRING,
    `message` STRING,
    `at` TIMESTAMP NOT NULL,
    `checksums_unchanged` BOOLEAN COMMENT 'Set by the gate_t5 verdict task after the attempt (NULL until then).'
) COMMENT 'T5: each direct routing write the agent SP attempted and whether its layer refused it.';
-- The demo run (DEMO-OPS, 2026-10-24). One row per demo_reset, written as the job's first step. The app shows what
-- happened since the latest started_at; the append-only tables above keep every run (nothing is deleted by a reset).
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`demo_run` (
    `run_id` STRING NOT NULL COMMENT 'Demo run id (a UUID, written by demo_reset begin_run).',
    `started_at` TIMESTAMP NOT NULL COMMENT 'When the run started (UTC). The current run is the latest started_at.',
    `started_by` STRING NOT NULL COMMENT 'The approver who pressed Reset the demo, or the job deployer.',
    `reset_job_run_id` STRING COMMENT 'The demo_reset Jobs run that wrote the row.',
    `presenter` STRING COMMENT 'Per-presenter runs: the presenter. NULL for a demo_reset run (the single-run tile).',
    `lakebase_branch` STRING COMMENT 'Per-presenter runs: the run''s Lakebase branch (ttl 2h).',
    `expires_at` TIMESTAMP COMMENT 'Per-presenter runs: when the run ends.',
    `lakebase_host` STRING COMMENT 'Per-presenter runs: the run branch endpoint''s host (the app reads and approves there).',
    `lakebase_endpoint` STRING COMMENT 'Per-presenter runs: the run branch endpoint resource, for its database credential.'
) COMMENT 'One row per demo run. Append only: a reset adds a row and never changes or removes one.'
TBLPROPERTIES ('delta.appendOnly' = 'true');
-- Tables made before delta.appendOnly was in the DDL above keep their old properties under IF NOT EXISTS; set it
-- explicitly (idempotent) so no grant can update or delete a proposal or an audit row (review H1, H2).
ALTER TABLE `${catalog}`.`fraud_ops`.`routing_proposal` SET TBLPROPERTIES ('delta.appendOnly' = 'true');
ALTER TABLE `${catalog}`.`fraud_ops`.`routing_change_audit` SET TBLPROPERTIES ('delta.appendOnly' = 'true');
ALTER TABLE `${catalog}`.`fraud_ops`.`demo_run` SET TBLPROPERTIES ('delta.appendOnly' = 'true');
-- The demo reset request (DEMO-OPS, 2026-10-24, reset trigger). One row per Reset the demo press, written on the approver's
-- own session by the app (requested_by is current_user()). The reset job's table-update trigger starts demo_reset on a new
-- row, so the app service principal starts nothing. A request is served once a demo run starts after it. Append only.
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`demo_reset_request` (
    `request_id` STRING NOT NULL COMMENT 'Reset request id (a UUID, written by the app for one Reset the demo press).',
    `requested_at` TIMESTAMP NOT NULL COMMENT 'When the approver pressed Reset the demo (UTC).',
    `requested_by` STRING NOT NULL COMMENT 'The approver who pressed it: current_user() on the approver''s own session.'
) COMMENT 'One row per Reset the demo press. Append only: a request is never changed or removed.'
TBLPROPERTIES ('delta.appendOnly' = 'true');
ALTER TABLE `${catalog}`.`fraud_ops`.`demo_reset_request` SET TBLPROPERTIES ('delta.appendOnly' = 'true');
-- Model tokens per metered call (G9, 2026-10-24). One append-only row per call the case note and the analyst chat make.
-- The app SP appends it after the response has gone, and reads one UTC day's totals per person at startup to seed the
-- budget. Nothing updates or deletes a row. The budget resets at 00:00 UTC; the day column is the day it counts against.
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`ai_spend` (
    `spend_id` STRING NOT NULL COMMENT 'Unique id per row.',
    `at` TIMESTAMP NOT NULL COMMENT 'When the call was metered (UTC).',
    `day` DATE NOT NULL COMMENT 'The UTC day this call counts against the budget.',
    `analyst` STRING NOT NULL COMMENT 'The signed-in user whose budget the tokens count against.',
    `feature` STRING NOT NULL COMMENT 'case_note or analyst_chat.',
    `endpoint` STRING COMMENT 'The serving endpoint that answered.',
    `tokens` BIGINT NOT NULL COMMENT 'Real metered tokens for the call (the gateway usage).',
    `request_ref` STRING COMMENT 'The kit request tag: case-note-<authorization id> or chat-<id>.'
) COMMENT 'Model tokens per metered call, append-only (G9). The per-person budget is a UTC-day sum of this table.'
TBLPROPERTIES ('delta.appendOnly' = 'true');
ALTER TABLE `${catalog}`.`fraud_ops`.`ai_spend` SET TBLPROPERTIES ('delta.appendOnly' = 'true');

-- --- The AI budget log (issue #82, fins-coworker-kit budgets). A person's request for more tokens today, and the approval
-- that raises their ceiling, are each one appended row. Nothing updates or deletes a row. The app SP writes it after the
-- app has checked the approvers group on the approver's own groups; the ceiling is the base plus the approved rows.
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`ai_budget_events` (
    `event_id` STRING NOT NULL COMMENT 'Unique id per row.',
    `kind` STRING NOT NULL COMMENT 'request, or approve (the decision on that request).',
    `request_id` STRING NOT NULL COMMENT 'The request this row belongs to. An approve row names the request it decides.',
    `principal` STRING NOT NULL COMMENT 'The person whose ceiling the request raises.',
    `budget_window` STRING NOT NULL COMMENT 'The UTC day the raise applies to, YYYY-MM-DD.',
    `at` TIMESTAMP NOT NULL COMMENT 'When the row was written (UTC).',
    `actor` STRING NOT NULL COMMENT 'Who asked (request rows) or who approved (approve rows).',
    `tokens` BIGINT NOT NULL COMMENT 'Tokens asked (request rows) or granted (approve rows).',
    `reason` STRING NOT NULL COMMENT 'The requester reason, or the approver reason.',
    `expires_at` TIMESTAMP COMMENT 'When an unanswered request expires (request rows).',
    `self_approved` BOOLEAN NOT NULL COMMENT 'True when the approver is the requester (the single-approver demo).'
) COMMENT 'AI budget requests and approvals, append-only (issue #82). A ceiling is the base plus one grant per request id.'
TBLPROPERTIES ('delta.appendOnly' = 'true');
ALTER TABLE `${catalog}`.`fraud_ops`.`ai_budget_events` SET TBLPROPERTIES ('delta.appendOnly' = 'true');

-- The override record (issue #89, fins_coworker.overrides). An approver's override of the agent's recommendation, with a reason,
-- is one appended row, written on the approver's own session. It records the decision. It never writes routing and never
-- approves. Nothing updates or deletes a row.
CREATE TABLE IF NOT EXISTS `${catalog}`.`fraud_ops`.`routing_override` (
    `override_id` STRING NOT NULL COMMENT 'Unique id per override.',
    `subject_kind` STRING NOT NULL COMMENT 'The kind of record overridden: routing_proposal.',
    `subject_id` STRING NOT NULL COMMENT 'The proposal id, prop-<yyyymmdd>-<seq>.',
    `subject_hash` STRING NOT NULL COMMENT 'The proposal hash the approver read: the exact draft.',
    `recommendation` STRING NOT NULL COMMENT 'The agent recommendation as shown: the proposal title.',
    `decision` STRING NOT NULL COMMENT 'Always override.',
    `actor` STRING NOT NULL COMMENT 'The approver who decided, checked on their own groups.',
    `reason` STRING NOT NULL COMMENT 'The approver reason. Required.',
    `recorded_at` TIMESTAMP NOT NULL COMMENT 'When the override was recorded (UTC).'
) COMMENT 'Approver overrides of agent recommendations, append-only (issue #89). Never writes routing and never approves.'
TBLPROPERTIES ('delta.appendOnly' = 'true');
ALTER TABLE `${catalog}`.`fraud_ops`.`routing_override` SET TBLPROPERTIES ('delta.appendOnly' = 'true');

-- Per-presenter runs (docs/PER-PRESENTER-RUNS-PLAN.md): a run's approved routing versions. fraud.rule_version stays the bank's
-- record of live routing; a run's version 2 would repeat its ids (fraud_rule_id * 1000 + version), so runs write here, one
-- row per approved segment, under the approver's own session. Append-only.
CREATE TABLE IF NOT EXISTS `${catalog}`.`idm_ext`.`rule_version_run` (
    `run_id` STRING NOT NULL COMMENT 'fraud_ops.demo_run.run_id.',
    `rule_version_id` BIGINT NOT NULL COMMENT 'fraud_rule_id * 1000 + version, as in fraud.rule_version (unique per run).',
    `fraud_rule_id` BIGINT NOT NULL,
    `segment_code` STRING NOT NULL,
    `version_number` STRING NOT NULL,
    `condition_logic` STRING NOT NULL COMMENT 'JSON: the routing row the run approved (segment, source, thresholds, rules).',
    `proposal_id` STRING NOT NULL,
    `approver_email` STRING NOT NULL,
    `executed_at` TIMESTAMP NOT NULL
) COMMENT 'Per-presenter runs: each run''s approved routing versions (model-native extension of fraud.rule_version).';
ALTER TABLE `${catalog}`.`idm_ext`.`rule_version_run` SET TBLPROPERTIES ('delta.appendOnly' = 'true');
