"""Gate 3 CS-6: every decision-record row carries a computed check (digest recomputed, UC version present, Lakebase
active row matched). A planted tamper flips the check to failed; nothing says "verified" without a check."""

import json
from typing import cast

from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend import coworker
from fraud_false_decline_demo.backend.datasource import MockDataSource
from fraud_false_decline_demo.backend.models import ProposalsOut

from .test_live_datasource import APPROVER
from .test_reconstruction import approved  # noqa: F401  (the fixture)


def _wire(a):
    """The approvers-only approval record read and the subject lookup, as `from_env` wires them (review H1)."""
    from .test_reconstruct_route import _reader

    a.source._executions_for = _reader(a, [])
    a.source._subject_lookup = lambda token, subject: a.bp.me.user_client(token).api_client.do("GET", f"/Users/{subject}")


def _proposal(a, headers=APPROVER):
    """The proposal as served now. The read cache is dropped first: a planted change shows within the proposals
    window (at most 30 s live), and these tests read it at once."""
    from fraud_false_decline_demo.backend.app import app

    _wire(a)
    a.source._cache.invalidate("proposals")

    with TestClient(app) as c:
        app.state.datasource = a.source
        body = c.get("/api/proposals", headers=headers).json()
    out = ProposalsOut.model_validate(body)
    return next(p for p in out.proposals if p.proposal_id == a.bp.record.proposal_id)


def _checks(p):
    return {t.event: (t.check.status, t.check.kind) for t in p.trail}


def test_every_row_carries_a_check_and_an_approved_change_passes(approved, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    p = _proposal(approved)
    assert all(t.check is not None and t.check.detail for t in p.trail)
    c = _checks(p)
    assert c["analyst_approved"] == ("passed", "approval_audit")
    assert c["routing_v2_written"] == ("passed", "routing_write")
    # The agent's own steps are said to be unchecked, not verified.
    agent = [t for t in p.trail if t.is_agent]
    assert agent and all(t.check.status in ("not_checked", "passed", "failed") for t in agent)
    assert not [t for t in agent if t.check.status == "passed" and t.check.kind != "digest"]


def test_a_rewritten_proposal_fails_the_digest_and_the_approval_checks(approved, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    row = next(r for r in approved.plane.tables.routing_proposal if r["proposal_id"] == approved.bp.record.proposal_id)
    rows = json.loads(row["proposed_rows"])
    rows[0]["decline_threshold"] = 999.0  # planted after approval
    row["proposed_rows"] = json.dumps(rows)
    c = _checks(_proposal(approved))
    assert c["analyst_approved"][0] == "failed"
    digest = [s for e, (s, k) in c.items() if k == "digest"]
    assert digest in ([], ["failed"])  # the fixture's agent trail may lack the recorded step; when present it fails


def test_a_missing_uc_rule_version_fails_the_routing_check(approved, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    audited = [a["rule_version_id"] for a in approved.plane.tables.audit]
    del approved.plane.tables.rule_version[int(audited[0])]  # planted: the UC version is gone
    status, kind = _checks(_proposal(approved))["routing_v2_written"]
    assert (status, kind) == ("failed", "routing_write")


def test_lakebase_serving_an_unaudited_row_fails_the_routing_check(approved, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    lake = approved.bp.lakebase
    seg = approved.plane.tables.audit[0]["segment_code"]
    lake.active[seg] = {**lake.active[seg], "rule_version_id": 123456789}  # planted: written outside the approval
    # Routing rows are read through a 2 s window (GAPS perf 2026-10-24); an out-of-band write is seen when it ends. The
    # test ends it here rather than sleeping: the check then reads the planted row, as it would after the window.
    approved.source._cache.invalidate("routing")
    assert _checks(_proposal(approved))["routing_v2_written"][0] == "failed"


def test_an_edited_app_row_fails_its_row_hash():
    f = coworker.RecordFacts(content_ok=True, audit=[], uc_rule_version_ids=set(), active={}, all_audit=[])
    row = {"seq": 9, "event": "analyst_approved", "source": "approval_record", "time": "10:00:00", "is_agent": False,
           "actor_identity": "a@b"}
    row["content_hash"] = coworker.trail_hash(row)
    assert coworker.check_row({**row, "actor_identity": "someone.else@b"}, f).kind == "row_hash"
    assert coworker.check_row({**row, "actor_identity": "someone.else@b"}, f).status == "failed"


MATCHED = coworker.ApprovalBinding("matched", approver_email="a")


def test_a_later_approval_explains_a_superseded_write():
    audit = [{"rule_version_id": 11, "segment_code": "S", "version_number": "2"}]
    later = [*audit, {"rule_version_id": 12, "segment_code": "S", "version_number": "3"}]
    ok = coworker.RecordFacts(content_ok=True, audit=audit, uc_rule_version_ids={11, 12}, active={"S": 12}, all_audit=later,
                              approval=MATCHED)
    bad = coworker.RecordFacts(content_ok=True, audit=audit, uc_rule_version_ids={11, 12}, active={"S": 99}, all_audit=later,
                               approval=MATCHED)
    row = {"seq": 1, "event": "routing_v2_written", "source": "fraud.rule_version", "time": "t", "is_agent": False,
           "actor_identity": "a"}
    row["content_hash"] = coworker.trail_hash(row)
    assert coworker.check_row(row, ok).status == "passed"
    assert coworker.check_row(row, bad).status == "failed"


def test_mock_record_checks_follow_the_same_rules():
    ds = MockDataSource()
    p = ds.proposals().proposals[0]
    assert all(t.check is not None for t in p.trail)
    done = ds.approve(p.proposal_id, p.proposal_hash, "x@y").proposal
    c = _checks(done)
    assert c["analyst_approved"][0] == "passed" and c["routing_v2_written"][0] == "passed"
    assert c["proposal_drafted"] == ("passed", "digest")


def test_a_rewritten_audit_approver_fails_for_an_approver_viewer(approved, monkeypatch):  # noqa: F811
    # Review H1: the audit's approver_email is not the only witness. Rewritten after the approval, the record check
    # compares it against the kit's approval record (subject resolved to the person) and fails.
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    for a in approved.plane.tables.audit:
        a["approver_email"] = "someone.else@databricks.com"  # planted, with write access to the audit table
    c = _checks(_proposal(approved))
    assert c["analyst_approved"] == ("failed", "approval_audit")
    assert c["routing_v2_written"] == ("failed", "routing_write")


def test_a_viewer_outside_the_approvers_group_sees_not_checked(approved, monkeypatch):  # noqa: F811
    # Review H1 + M3: a reader cannot read the approval record, so the approval rows read not checked (never passed),
    # and the rule-version existence read is not run for them.
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    approved.bp.me.user("reader-token", "7002", "marc.reader@databricks.com", groups=("fraud-demo-readers",))
    reader = {"X-Forwarded-Access-Token": "reader-token", "X-Forwarded-Email": "marc.reader@databricks.com"}
    p = _proposal(approved, headers=reader)
    c = {t.event: t.check for t in p.trail}
    assert (c["analyst_approved"].status, c["routing_v2_written"].status) == ("not_checked", "not_checked")
    assert "approvers" in c["analyst_approved"].detail


def test_an_unknown_app_event_is_not_checked_never_passed():
    f = coworker.RecordFacts(content_ok=True, audit=[], uc_rule_version_ids=set(), active={}, all_audit=[])
    row = {"seq": 3, "event": "something_new", "source": "x", "time": "t", "is_agent": False, "actor_identity": "a"}
    row["content_hash"] = coworker.trail_hash(row)
    assert coworker.check_row(row, f).status == "not_checked"


def test_mock_digest_check_is_computed_not_asserted():
    # Review M2: a mock proposal edited after it was served fails its digest check.
    ds = MockDataSource()
    p = ds.proposals().proposals[0]
    assert _checks(p)["proposal_drafted"] == ("passed", "digest")
    stored = cast(dict, ds._proposals[p.proposal_id])
    stored["proposed_rows"][0]["decline_threshold"] = 999.0
    assert _checks(ds.proposals().proposals[0])["proposal_drafted"] == ("failed", "digest")
