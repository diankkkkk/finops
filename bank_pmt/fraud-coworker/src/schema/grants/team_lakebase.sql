-- Teams by segment in Lakebase (coworker parity, Spencer 2026-11-13). Applied by apply_grants_gate2 as the project owner,
-- after gate2_lakebase_grants.sql, only when both team approver groups are set. One statement per line.
--
-- Each team approves through its own group role: ${xb_approvers_group} (cross-border, X segments) and
-- ${dom_approvers_group} (domestic, D segments). Row-level security on routing.segment_routing_active lets each role
-- insert and update only its own team's rows, so the database refuses a domestic approver's write to a cross-border
-- segment. The approval's upsert (INSERT ... ON CONFLICT DO UPDATE) is refused with "new row violates row-level security
-- policy"; a plain UPDATE of another team's row matches zero rows and changes nothing, and SELECT ... FOR UPDATE does not
-- return it. The app refuses a cross-team approval before it connects. FALLBACK belongs to no team; no team role can write it.
--
-- Reads: routing_read lets every role that holds SELECT read every row. The scoring endpoint (${scoring_sp}) reads the
-- active routing every 2 seconds and the app (${app_sp}) reads it for the screens, so neither may ever see fewer rows.
-- ${approvers_group} keeps its grants but has no write policy, so with RLS on its writes are refused: an approval runs on
-- the team role. The table owner bypasses RLS (no FORCE), so seeding and resets as the owner are unchanged.

CREATE EXTENSION IF NOT EXISTS databricks_auth;
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${xb_approvers_group}') THEN PERFORM databricks_create_role('${xb_approvers_group}', 'GROUP'); END IF; END $$;
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${dom_approvers_group}') THEN PERFORM databricks_create_role('${dom_approvers_group}', 'GROUP'); END IF; END $$;

-- The approval transaction's claims and executions, as for the approvers group role.
GRANT USAGE ON SCHEMA approvals TO "${xb_approvers_group}";
GRANT SELECT, INSERT ON approvals.coworker_approval_claims TO "${xb_approvers_group}";
GRANT SELECT, INSERT ON approvals.coworker_approval_executions TO "${xb_approvers_group}";
GRANT USAGE ON SCHEMA approvals TO "${dom_approvers_group}";
GRANT SELECT, INSERT ON approvals.coworker_approval_claims TO "${dom_approvers_group}";
GRANT SELECT, INSERT ON approvals.coworker_approval_executions TO "${dom_approvers_group}";

-- Routing: the same rights the approvers group role holds; the policies below narrow them to one team's rows.
GRANT USAGE ON SCHEMA routing TO "${xb_approvers_group}";
GRANT SELECT, INSERT, UPDATE ON routing.segment_routing_active TO "${xb_approvers_group}";
GRANT USAGE ON SCHEMA routing TO "${dom_approvers_group}";
GRANT SELECT, INSERT, UPDATE ON routing.segment_routing_active TO "${dom_approvers_group}";

ALTER TABLE routing.segment_routing_active ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS routing_read ON routing.segment_routing_active;
CREATE POLICY routing_read ON routing.segment_routing_active FOR SELECT USING (true);
DROP POLICY IF EXISTS routing_insert_cross_border ON routing.segment_routing_active;
CREATE POLICY routing_insert_cross_border ON routing.segment_routing_active FOR INSERT TO "${xb_approvers_group}" WITH CHECK (substr(segment_code, 4, 1) = 'X');
DROP POLICY IF EXISTS routing_update_cross_border ON routing.segment_routing_active;
CREATE POLICY routing_update_cross_border ON routing.segment_routing_active FOR UPDATE TO "${xb_approvers_group}" USING (substr(segment_code, 4, 1) = 'X') WITH CHECK (substr(segment_code, 4, 1) = 'X');
DROP POLICY IF EXISTS routing_insert_domestic ON routing.segment_routing_active;
CREATE POLICY routing_insert_domestic ON routing.segment_routing_active FOR INSERT TO "${dom_approvers_group}" WITH CHECK (substr(segment_code, 4, 1) = 'D');
DROP POLICY IF EXISTS routing_update_domestic ON routing.segment_routing_active;
CREATE POLICY routing_update_domestic ON routing.segment_routing_active FOR UPDATE TO "${dom_approvers_group}" USING (substr(segment_code, 4, 1) = 'D') WITH CHECK (substr(segment_code, 4, 1) = 'D');
