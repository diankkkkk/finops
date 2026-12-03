-- Gate 2 Unity Catalog grants (FR-12, D13 layer two). Applied by job apply_grants_gate2
-- (src/schema/grants/apply_grants.py), which substitutes the principals from job parameters.
-- Re-run after any table recreate: a recreated table loses its grants (gate 1 lesson).
--
-- This file is the whole intended state for the four gate 2 principals below. AC-17 compares
-- SHOW GRANTS against it: none missing, none extra. One statement per line.
--
-- Principals:
--   ${approvers_group}  fraud-demo-approvers (account group): people only, never a service principal. The only
--                       MODIFY on fraud.rule_version. An approver writes the routing version under their own OBO
--                       identity, through the approval broker (parent note 7, 2026-10-21).
--   ${readers_group}    fraud-demo-readers (account group, C16): the demo's other users (Marc). The OBO read set.
--   ${agent_sp}         fraud-demo-agent-sp application id (Q2). Reads, EXECUTE on its three tools, appends its proposals.
--   ${app_sp}           the app's service principal. No MODIFY on any fraud table and not an approver: T5 proves its
--                       direct write to fraud.rule_version is refused, the same as the agent SP's.
--
-- Grants this file does not make, which AC-17 expects as they are (the deployer is the owner of every table):
-- expect: CATALOG ${catalog} ${deployer} ALL_PRIVILEGES
-- expect: CATALOG ${catalog} ${deployer} MANAGE
--
-- Every ON CATALOG grant below is catalog-level: applying this file needs Spencer's go-ahead (escalate_on).

-- Approvers (D13). MODIFY on fraud.rule_version goes to this group and to no other principal. The broker's
-- dispatch runs the MERGE and the audit rows on the approver's OBO session, so both commits name the approver.
GRANT USE CATALOG ON CATALOG `${catalog}` TO `${approvers_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`fraud` TO `${approvers_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`fraud_ops` TO `${approvers_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`idm_ext` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud`.`rule_version` TO `${approvers_group}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud`.`rule_version` TO `${approvers_group}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`routing_change_audit` TO `${approvers_group}`;
-- Reset the demo (10/24): an approver's press inserts one request row on the approver's own session, and the reset job's
-- table-update trigger starts the run. A serverless INSERT also needs SELECT on the target. Nobody else writes it.
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`demo_reset_request` TO `${approvers_group}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`demo_reset_request` TO `${approvers_group}`;
-- Per-presenter runs (docs/PER-PRESENTER-RUNS-PLAN.md): Start my run is one request row on the presenter's own session
-- (SELECT too: a serverless INSERT needs it); start_run (the deployer) writes the result. The presenter reads both.
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`run_request` TO `${approvers_group}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`run_request` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`run_result` TO `${approvers_group}`;
-- Join a run (ADR 0023 item 5): one request row on the joiner's own session (SELECT too: a serverless INSERT needs it);
-- join_run (the deployer) writes the result. Approvers and readers may join; the auditors group holds read only (CS-10).
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`run_join_request` TO `${approvers_group}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`run_join_request` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`run_join_result` TO `${approvers_group}`;
-- A run's approved versions (idm_ext.rule_version_run), written on the approver's own session inside the broker dispatch.
GRANT SELECT ON TABLE `${catalog}`.`idm_ext`.`rule_version_run` TO `${approvers_group}`;
GRANT MODIFY ON TABLE `${catalog}`.`idm_ext`.`rule_version_run` TO `${approvers_group}`;
-- Override (issue #89, 10/25): an approver's override with a reason is one row on the approver's own session. Approvers hold
-- SELECT (a serverless INSERT needs it) and MODIFY. Nobody else writes it. Readers read it beside the proposal (below).
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`routing_override` TO `${approvers_group}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`routing_override` TO `${approvers_group}`;

-- The OBO read set (FR-3): what the screens read as the signed-in user. Approvers and readers alike (R8, C16).
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`feed_event` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud`.`segment_metrics` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`routing_proposal` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`routing_change_audit` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`demo_run` TO `${approvers_group}`;
-- The chat resolves "Avery T." to the beat 1 hero on the analyst's own identity (g2-chat, 10/24).
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`injector_pick` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`t4_offline_result` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`t4_source_matrix` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`gate_run` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`idm_ext`.`v_authorization_enriched` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`idm_ext`.`v_score_wide` TO `${approvers_group}`;
-- Same Genie close read set as readers (below).
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`dispute` TO `${approvers_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`transaction` TO `${approvers_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`cardholder` TO `${approvers_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`fraud_ml` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`dispute`.`dispute_case` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`transaction`.`authorization` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud`.`score_event` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud`.`fraud_rule` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`cardholder`.`segment` TO `${approvers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ml`.`auth_features` TO `${approvers_group}`;

GRANT USE CATALOG ON CATALOG `${catalog}` TO `${readers_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`fraud` TO `${readers_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`fraud_ops` TO `${readers_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`idm_ext` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`feed_event` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud`.`segment_metrics` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`routing_proposal` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`routing_change_audit` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`routing_override` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`demo_run` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`run_join_request` TO `${readers_group}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`run_join_request` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`run_join_result` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`injector_pick` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`t4_offline_result` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`t4_source_matrix` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`gate_run` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`idm_ext`.`v_authorization_enriched` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`idm_ext`.`v_score_wide` TO `${readers_group}`;
-- The Genie close (chargebacks by source, trusted SQL in src/genie/sql) reads these base tables, so readers need them
-- for the close to run under their own identity (Spencer, 2026-10-22). Read-only, synthetic data.
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`dispute` TO `${readers_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`transaction` TO `${readers_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`cardholder` TO `${readers_group}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`fraud_ml` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`dispute`.`dispute_case` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`transaction`.`authorization` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud`.`score_event` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud`.`fraud_rule` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`cardholder`.`segment` TO `${readers_group}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ml`.`auth_features` TO `${readers_group}`;

-- Agent SP (D4, FR-6, FR-7). Read-only on everything it reasons over; MODIFY only on its own append-only
-- proposal table and on fraud_ops.t5_refusal, where gate_t5's attempt task records its own refused writes (an INSERT on
-- serverless also needs SELECT on the target: 42501 without it, live 10/22; the app SP holds the same pair). It never
-- holds MODIFY on any fraud table (AC-17) and no grant on fraud.rule_version beyond SELECT (AC-26).
GRANT USE CATALOG ON CATALOG `${catalog}` TO `${agent_sp}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`fraud` TO `${agent_sp}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`fraud_ops` TO `${agent_sp}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`idm_ext` TO `${agent_sp}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`fraud_ml` TO `${agent_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud`.`segment_metrics` TO `${agent_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud`.`rule_version` TO `${agent_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`t4_offline_result` TO `${agent_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`t4_source_matrix` TO `${agent_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`idm_ext`.`v_authorization_enriched` TO `${agent_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`idm_ext`.`v_score_wide` TO `${agent_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`routing_proposal` TO `${agent_sp}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`routing_proposal` TO `${agent_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`routing_change_audit` TO `${agent_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`demo_run` TO `${agent_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`t5_refusal` TO `${agent_sp}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`t5_refusal` TO `${agent_sp}`;
GRANT EXECUTE ON FUNCTION `${catalog}`.`fraud`.`read_segment_metrics` TO `${agent_sp}`;
GRANT EXECUTE ON FUNCTION `${catalog}`.`fraud`.`replay_routing` TO `${agent_sp}`;
GRANT EXECUTE ON FUNCTION `${catalog}`.`fraud`.`draft_routing_proposal` TO `${agent_sp}`;

-- App SP (FR-3: the Lakebase read and upsert, the attestor's ledger read, job triggers, the injector). It reads
-- fraud.rule_version and writes nothing in fraud. MODIFY on fraud_ops.t5_refusal is for gate_t5's app-SP attempt, which
-- records its own refused write (the same grant the agent SP holds).
GRANT USE CATALOG ON CATALOG `${catalog}` TO `${app_sp}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`fraud` TO `${app_sp}`;
GRANT USE SCHEMA ON SCHEMA `${catalog}`.`fraud_ops` TO `${app_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud`.`rule_version` TO `${app_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`routing_proposal` TO `${app_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`t5_refusal` TO `${app_sp}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`t5_refusal` TO `${app_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`routing_change_audit` TO `${app_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`demo_run` TO `${app_sp}`;
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`injector_pick` TO `${app_sp}`;
-- Serverless INSERT also needs SELECT on the target (42501 without it, live 10/23 on inject-next; the same rule as
-- fraud_ops.t5_refusal). Spencer approved 2026-10-23.
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`feed_event` TO `${app_sp}`;
-- Model spend (G9, 2026-10-24): the app SP appends one row per metered model call and reads one day's totals at
-- startup. A serverless INSERT also needs SELECT on the target. No user holds either: a person's budget and the app total
-- come from the app's own ledger, not from a read of this table.
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`ai_spend` TO `${app_sp}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`ai_spend` TO `${app_sp}`;
-- The AI budget log (issue #82): the app SP appends a request or an approval after its own check, and reads one day's rows.
GRANT SELECT ON TABLE `${catalog}`.`fraud_ops`.`ai_budget_events` TO `${app_sp}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`ai_budget_events` TO `${app_sp}`;
GRANT MODIFY ON TABLE `${catalog}`.`fraud_ops`.`feed_event` TO `${app_sp}`;
