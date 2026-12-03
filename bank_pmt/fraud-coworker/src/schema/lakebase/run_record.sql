-- A run's own record (ADR 0023 item 3, docs/PER-PRESENTER-RUNS-PLAN.md). start_run runs this file as the deployer on each
-- new run branch, never on production, then grants it per hat (src/demo/hats.py). The approval transaction writes here as
-- the approving person's own role. No hat holds UPDATE or DELETE on this schema, so every row is append-only. The kit's
-- claims and execution records for a run live here too, so a run's approval never touches the approvals schema.
CREATE SCHEMA IF NOT EXISTS run;

-- The routing versions the run approved. fraud.rule_version stays the bank's record of live routing.
CREATE TABLE IF NOT EXISTS run.rule_version (
    rule_version_id BIGINT PRIMARY KEY,
    fraud_rule_id BIGINT NOT NULL,
    segment_code TEXT NOT NULL,
    version_number TEXT NOT NULL,
    condition_logic JSONB NOT NULL,
    proposal_id TEXT NOT NULL,
    approver_email TEXT NOT NULL,
    executed_at TIMESTAMPTZ NOT NULL
);

-- One row per segment an approved change wrote. approval_envelope_digest is the kit execution record's approval_digest:
-- the one envelope's digest, or the kit's combined digest for a two-person change.
CREATE TABLE IF NOT EXISTS run.routing_change_audit (
    rule_version_id BIGINT NOT NULL,
    segment_code TEXT NOT NULL,
    version_number TEXT NOT NULL,
    proposal_id TEXT NOT NULL,
    proposal_digest TEXT NOT NULL,
    kit_proposal_digest TEXT NOT NULL,
    approval_envelope_digest TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    proposer_subject TEXT NOT NULL,
    approver_subject TEXT NOT NULL,
    approver_email TEXT NOT NULL,
    co_approver_subjects TEXT[] NOT NULL DEFAULT '{}',
    co_approver_emails TEXT[] NOT NULL DEFAULT '{}',
    executed_at TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (proposal_digest, segment_code)
);

-- The quorum lock (fins_coworker.runs.lock_quorum), one per kit proposal. proposed_at lets the second approver rebuild the
-- same exact proposal. A window ends at proposed_at plus the approval TTL.
CREATE TABLE IF NOT EXISTS run.quorum_lock (
    kit_proposal_digest TEXT PRIMARY KEY,
    proposal_id TEXT NOT NULL,
    quorum SMALLINT NOT NULL CHECK (quorum IN (1, 2)),
    proposed_at TIMESTAMPTZ NOT NULL,
    locked_at TIMESTAMPTZ NOT NULL,
    locked_by TEXT NOT NULL DEFAULT current_user CHECK (locked_by = current_user)
);

-- The issued-approval store: each envelope ExactApprovalBroker.approve returned in this run, whole, so execute_quorum can
-- count it later (its issued check). One per person per kit proposal. approver_email is bound to the writing role, so
-- nobody can insert an approval under another person's name.
CREATE TABLE IF NOT EXISTS run.approval (
    envelope_digest TEXT PRIMARY KEY,
    kit_proposal_digest TEXT NOT NULL,
    proposal_id TEXT NOT NULL,
    approver_subject TEXT NOT NULL,
    approver_email TEXT NOT NULL DEFAULT current_user CHECK (approver_email = current_user),
    approved_at TIMESTAMPTZ NOT NULL,
    case_id TEXT NOT NULL,
    case_version BIGINT NOT NULL,
    tool_name TEXT NOT NULL,
    effect TEXT NOT NULL,
    required_capability TEXT NOT NULL,
    registry_digest TEXT NOT NULL,
    scope_digest TEXT NOT NULL,
    schema_version TEXT NOT NULL,
    UNIQUE (kit_proposal_digest, approver_subject)
);

-- The kit's replay claims and execution records for this run (approval_state.py shapes, plus co_approver_subjects).
CREATE TABLE IF NOT EXISTS run.approval_claims (
    claim_kind TEXT NOT NULL CHECK (claim_kind IN ('proposal', 'approval', 'idempotency')),
    claim_digest TEXT NOT NULL,
    claimed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (claim_kind, claim_digest)
);

CREATE TABLE IF NOT EXISTS run.approval_executions (
    exact_proposal_digest TEXT PRIMARY KEY,
    approval_digest TEXT NOT NULL UNIQUE,
    case_id TEXT NOT NULL,
    case_version BIGINT NOT NULL,
    tool_name TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    proposer_subject TEXT NOT NULL,
    approver_subject TEXT NOT NULL,
    executed_at TIMESTAMPTZ NOT NULL,
    result_digest TEXT NOT NULL,
    co_approver_subjects TEXT[] NOT NULL DEFAULT '{}'
);

-- Hats (fins_coworker.runs.join_run). One hat per person per run: the unique key serializes joins (the kit's contract).
CREATE TABLE IF NOT EXISTS run.hat_grant (
    run_name TEXT NOT NULL CHECK (run_name ~ '^run-[0-9a-f]{8}$'),
    person TEXT NOT NULL,
    hat TEXT NOT NULL CHECK (hat IN ('viewer', 'auditor', 'co_approver')),
    granted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (run_name, person)
);
