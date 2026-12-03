-- Gate 2 Lakebase grants on fraud_online (FR-11 Genie P5, FR-12, lane gov V1 2026-10-22). Applied by job
-- apply_grants_gate2 as the deployer (the project owner role), with the role names substituted from job parameters.
-- SP roles are OAuth roles named by application id. Re-run after any table rebuild: GRANT ... ON a table does not
-- survive the table being dropped and recreated (gate 1 lesson).
--
-- What each role may do on routing.segment_routing_active, the table the endpoint reads every 2 seconds:
--   ${approvers_group}  SELECT, INSERT, UPDATE. The only writer. Lakebase maps a Databricks group to one Postgres
--                       role: an approver logs in as the group role name with a credential minted from their own
--                       OBO token, and membership is checked at login. The app opens that connection only inside
--                       the kit broker's approval transaction (approval_state.py).
--   ${app_sp}           SELECT only: the app's routing read and startup probe. No write on any Lakebase table.
--   ${scoring_sp}       SELECT only (R3).
--   ${agent_sp}         nothing. Its role exists only for the checkpointer schema `agent`; a write is refused 42501 (T5).
-- AC-17 compares has_schema_privilege and has_table_privilege for these four roles against this file.
-- One statement per line.

-- The approvers group role (V1). Created once; a group role cannot log in without a member's own credential.
CREATE EXTENSION IF NOT EXISTS databricks_auth;
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${approvers_group}') THEN PERFORM databricks_create_role('${approvers_group}', 'GROUP'); END IF; END $$;

-- Approval state (FR-10). The deployer owns the schema and both tables. The approval transaction runs on the
-- approver's group role, which may only add rows and read them: it cannot UPDATE or DELETE a claim, so a spent
-- approval can never be made unspent. The app SP holds nothing here.
CREATE SCHEMA IF NOT EXISTS approvals;
CREATE TABLE IF NOT EXISTS approvals.coworker_approval_claims (claim_kind TEXT NOT NULL CHECK (claim_kind IN ('proposal', 'approval', 'idempotency')), claim_digest TEXT NOT NULL, claimed_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (claim_kind, claim_digest));
CREATE TABLE IF NOT EXISTS approvals.coworker_approval_executions (exact_proposal_digest TEXT PRIMARY KEY, approval_digest TEXT NOT NULL UNIQUE, case_id TEXT NOT NULL, case_version BIGINT NOT NULL, tool_name TEXT NOT NULL, idempotency_key TEXT NOT NULL UNIQUE, proposer_subject TEXT NOT NULL, approver_subject TEXT NOT NULL, executed_at TIMESTAMPTZ NOT NULL, result_digest TEXT NOT NULL);
REVOKE ALL ON SCHEMA approvals FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA approvals FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA approvals FROM "${app_sp}";
REVOKE ALL ON SCHEMA approvals FROM "${app_sp}";
GRANT USAGE ON SCHEMA approvals TO "${approvers_group}";
GRANT SELECT, INSERT ON approvals.coworker_approval_claims TO "${approvers_group}";
GRANT SELECT, INSERT ON approvals.coworker_approval_executions TO "${approvers_group}";

-- Routing (D12). SELECT ... FOR UPDATE in case_head needs UPDATE; the upsert needs INSERT, UPDATE and SELECT.
-- The REVOKE takes back the app SP write an earlier version of this file granted.
REVOKE ALL ON routing.segment_routing_active FROM PUBLIC;
REVOKE ALL ON routing.segment_routing_active FROM "${app_sp}";
GRANT USAGE ON SCHEMA routing TO "${approvers_group}";
GRANT SELECT, INSERT, UPDATE ON routing.segment_routing_active TO "${approvers_group}";
GRANT USAGE ON SCHEMA routing TO "${app_sp}";
GRANT SELECT ON routing.segment_routing_active TO "${app_sp}";

-- Scoring SP (R3), restated here so a rebuilt table gets its read grant back. Read-only on both schemas.
GRANT USAGE ON SCHEMA features TO "${scoring_sp}";
GRANT USAGE ON SCHEMA routing TO "${scoring_sp}";
GRANT SELECT ON ALL TABLES IN SCHEMA features TO "${scoring_sp}";
GRANT SELECT ON routing.segment_routing_active TO "${scoring_sp}";

-- Agent SP (FR-7): the LangGraph PostgresSaver creates and migrates its own tables in schema `agent`.
-- No grant on routing, features or approvals.
CREATE SCHEMA IF NOT EXISTS agent;
REVOKE ALL ON SCHEMA agent FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA agent TO "${agent_sp}";
