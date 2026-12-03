"""Lane gov V5: every approved routing change rebuilds from its proposal digest, the kit's execution record and
`fraud_ops.routing_change_audit`: who proposed, who approved, the exact rows, and the versions before and after.

The approval runs through the real route, the kit broker and the UC SQL readers on the fake warehouse; the kit
execution record comes from the fake Lakebase transaction."""

from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from fins_coworker import ApprovalExecutionRecord, ApprovalUnavailableError, OBOIdentity

from fraud_false_decline_demo.backend.live.approval_state import EXECUTION_COLUMNS, read_executions
from fraud_false_decline_demo.backend.live.governance import signed_rows
from fraud_false_decline_demo.backend.live.reconstruction import ReconstructionError, reconstruct

from . import fakes
from .test_live_datasource import APPROVER, live_source


@pytest.fixture
def approved(monkeypatch):
    """One proposal approved through `POST /api/proposals/{id}/approve` in live mode."""
    from fraud_false_decline_demo.backend.app import app

    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    source, plane, bp = live_source(json_strings=False)
    with TestClient(app) as c:
        app.state.datasource = source
        ok = c.post(f"/api/proposals/{bp.record.proposal_id}/approve",
                    json={"proposal_hash": bp.record.proposal_digest}, headers=APPROVER)
    assert ok.status_code == 200, ok.text
    return SimpleNamespace(source=source, plane=plane, bp=bp, gov=source._governance)


def _records(a):
    """The three records, read the way an auditor reads them: audit and proposal from UC, execution from Lakebase."""
    digest = a.bp.record.proposal_digest
    audit = a.gov.store.audit_rows(digest)
    proposal = a.gov.ledger.get(audit[0]["proposal_id"])
    return digest, proposal, list(a.bp.lakebase.executions), audit


def test_routing_change_reconstructs_end_to_end(approved):
    digest, proposal, executions, audit = _records(approved)
    change = reconstruct(digest, proposal, executions, audit)
    [ex] = executions

    assert change.proposal_id == approved.bp.record.proposal_id
    assert change.proposer_subject == fakes.AGENT_SP == proposal.proposed_by
    assert change.approver_subject == "7001" and change.approver_email == APPROVER["X-Forwarded-Email"]
    assert change.approver_subject != change.proposer_subject
    assert (change.before_version, change.after_version) == ("1", "2")
    assert change.before_rows == signed_rows(approved.bp.record.current_rows)
    assert change.after_rows == signed_rows(approved.bp.record.proposed_rows)
    assert [r["segment_code"] for r in change.after_rows] == sorted(approved.bp.record.segment_codes)
    assert (change.kit_proposal_digest, change.approval_digest) == (ex.exact_proposal_digest, ex.approval_digest)
    assert change.recovered is False
    # The audit read back carries the same rows the active routing now serves.
    live = {r["segment_code"]: r for r in approved.bp.lakebase.rows()}
    assert all(live[r["segment_code"]]["rule_version_id"] == r["rule_version_id"] for r in change.after_rows)


def test_recovered_retry_reconstructs_as_one_change():
    # FR-11 step 5: the Lakebase leg failed after UC committed; the retry's result says recovered.
    bp = fakes.broker_plane()
    bp.me.user("approver-obo-token", "7001", "spencer.cook@databricks.com")
    bp.record = fakes.proposal_record()
    bp.ledger.add(bp.record)
    approver = OBOIdentity("spencer.cook@databricks.com", "approver-obo-token")
    bp.lakebase.fail_upsert = 1
    with pytest.raises(ApprovalUnavailableError):
        bp.governance.approve(bp.record, approver)
    bp.governance.approve(bp.record, approver)

    digest = bp.record.proposal_digest
    change = reconstruct(digest, bp.ledger.get(bp.record.proposal_id), bp.lakebase.executions, bp.store.audit_rows(digest))
    assert change.recovered is True and change.after_version == "2"


def _tamper_audit(field, value, row=0):
    def f(proposal, executions, audit):
        audit[row] = {**audit[row], field: value}
        return proposal, executions, audit
    return f


def _tamper_execution(**changes):
    def f(proposal, executions, audit):
        return proposal, [replace(executions[0], **changes)], audit
    return f


TAMPERS = {
    "one audit row names another approver": _tamper_audit("approver_subject", "7002", row=1),
    "an audited row is not a proposed row": _tamper_audit("rule_version_id", 1),
    "audit rows disagree on the kit digest": _tamper_audit("kit_proposal_digest", "f" * 64, row=2),
    "an audit row is missing": lambda p, e, a: (p, e, a[1:]),
    "an audit row is doubled": lambda p, e, a: (p, e, [*a, a[0]]),
    "no execution record": lambda p, e, a: (p, [], a),
    "two execution records": lambda p, e, a: (p, [*e, *e], a),
    "execution approval digest differs": _tamper_execution(approval_digest="e" * 64),
    "execution approver differs": _tamper_execution(approver_subject="7002"),
    "execution proposer differs": _tamper_execution(proposer_subject="someone-else"),
    "execution case version differs": _tamper_execution(case_version=2),
    "execution result differs": _tamper_execution(result_digest="d" * 64),
    "execution is another attempt that did not recover": _tamper_execution(exact_proposal_digest="b" * 64),
    "execution idempotency key differs": _tamper_execution(idempotency_key="a" * 64),
    "approver is the proposer": lambda p, e, a: (
        p, [replace(e[0], approver_subject=e[0].proposer_subject)],
        [{**r, "approver_subject": e[0].proposer_subject} for r in a]),
    "proposal row is not the one audited": lambda p, e, a: (replace(p, proposal_digest="c" * 64), e, a),
    "proposal rows changed after approval": lambda p, e, a: (
        replace(p, proposed_rows=[{**p.proposed_rows[0], "decline_threshold": 700.0}, *p.proposed_rows[1:]]), e, a),
}


@pytest.mark.parametrize("case", sorted(TAMPERS))
def test_reconstruction_refuses_records_that_disagree(approved, case):
    digest, proposal, executions, audit = _records(approved)
    proposal, executions, audit = TAMPERS[case](proposal, executions, audit)
    with pytest.raises(ReconstructionError):
        reconstruct(digest, proposal, executions, audit)


def test_execution_reader_matches_what_the_broker_writes():
    from fraud_false_decline_demo.backend.live import approval_state

    insert_cols = approval_state._COMPLETE_SQL.split("(")[1].split(")")[0].replace("\n", " ")
    assert tuple(c.strip() for c in insert_cols.split(",")) == EXECUTION_COLUMNS

    class Conn:
        def __init__(self, rows):
            self.rows, self.sql = rows, []

        def execute(self, sql, params):
            self.sql.append((sql, params))
            return SimpleNamespace(fetchall=lambda: self.rows)

    bp = fakes.broker_plane()
    bp.me.user("approver-obo-token", "7001", "spencer.cook@databricks.com")
    bp.record = fakes.proposal_record()
    bp.ledger.add(bp.record)
    bp.governance.approve(bp.record, OBOIdentity("spencer.cook@databricks.com", "approver-obo-token"))
    [ex] = bp.lakebase.executions
    conn = Conn([tuple(getattr(ex, c) for c in EXECUTION_COLUMNS)])
    assert read_executions(conn, ex.exact_proposal_digest) == [ex]
    assert conn.sql[0][1] == {"exact_proposal_digest": ex.exact_proposal_digest}
    assert isinstance(read_executions(conn, ex.exact_proposal_digest)[0], ApprovalExecutionRecord)


def test_a_long_user_id_stored_grouped_for_t7_still_reconstructs():
    # FR-15: the audit stores a 16-digit SCIM user id digit-grouped (backend/t7safe.py); the kit record keeps it raw.
    bp = fakes.broker_plane()
    bp.me.user("approver-obo-token", "8941546193605859", "spencer.cook@databricks.com")
    bp.record = fakes.proposal_record()
    bp.ledger.add(bp.record)
    bp.governance.approve(bp.record, OBOIdentity("spencer.cook@databricks.com", "approver-obo-token"))
    digest = bp.record.proposal_digest
    audit = bp.store.audit_rows(digest)
    assert {r["approver_subject"] for r in audit} == {"8_941_546_193_605_859"}
    change = reconstruct(digest, bp.ledger.get(bp.record.proposal_id), bp.lakebase.executions, audit)
    assert change.approver_subject == "8941546193605859"
    # Grouping is not a loophole: a different id, grouped or not, still disagrees.
    other = [{**r, "approver_subject": "8_941_546_193_605_850"} for r in audit]
    with pytest.raises(ReconstructionError):
        reconstruct(digest, bp.ledger.get(bp.record.proposal_id), bp.lakebase.executions, other)
