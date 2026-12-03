"""Gate 3 CS-7: `GET /api/proposals/{id}/reconstruct` routes `live/reconstruction.reconstruct`: who proposed, who
approved, the exact rows and the versions before and after, every binding checked. The kit's approval record is
read on the signed-in user's own approvers-group Lakebase credential; anyone else is refused, and records that do
not bind each other are a 409, never a partial answer."""

import json

from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend.datasource import MockDataSource
from fraud_false_decline_demo.backend.live.governance import signed_rows
from fraud_false_decline_demo.backend.models import ReconstructionOut

from . import fakes
from .test_live_datasource import APPROVER
from .test_reconstruction import approved  # noqa: F401  (the fixture)


def _reader(a, seen):
    """The approvers-only Lakebase read, as `from_env` wires it: by idempotency key, on the caller's identity."""

    def read(identity, key):
        seen.append((identity.email if identity else None, key))
        if identity is None or identity.email != APPROVER["X-Forwarded-Email"]:
            raise PermissionError("permission denied for schema approvals")
        return [e for e in a.bp.lakebase.executions if e.idempotency_key == key]

    return read


def _get(a, headers, seen):
    from fraud_false_decline_demo.backend.app import app

    a.source._executions_for = _reader(a, seen)
    with TestClient(app) as c:
        app.state.datasource = a.source
        return c.get(f"/api/proposals/{a.bp.record.proposal_id}/reconstruct", headers=headers)


def test_an_approved_change_reconstructs_through_the_route(approved, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    seen = []
    r = _get(approved, APPROVER, seen)
    assert r.status_code == 200, r.text
    out = ReconstructionOut.model_validate(r.json())
    assert out.proposer_subject == fakes.AGENT_SP and out.approver_email == APPROVER["X-Forwarded-Email"]
    assert (out.before_version, out.after_version) == ("1", "2") and out.recovered is False
    assert out.after_rows == signed_rows(approved.bp.record.proposed_rows)
    assert out.before_rows == signed_rows(approved.bp.record.current_rows)
    assert seen == [(APPROVER["X-Forwarded-Email"], out.idempotency_key)]


def test_someone_outside_the_approvers_group_is_refused(approved, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    reader = {"X-Forwarded-Access-Token": "reader-token", "X-Forwarded-Email": "marc.reader@databricks.com"}
    r = _get(approved, reader, [])
    assert r.status_code == 403 and r.json()["error"] == "approvers_only"


def test_records_that_do_not_bind_are_a_409(approved, monkeypatch):  # noqa: F811
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    a = approved.plane.tables.audit[0]
    a["approver_email"] = "someone.else@databricks.com"  # planted: the audit no longer agrees with itself
    for x in approved.plane.tables.audit[1:]:
        x["approver_email"] = "a.third@databricks.com"
    r = _get(approved, APPROVER, [])
    assert r.status_code == 409 and r.json()["error"] == "records_disagree"


def test_a_pending_proposal_has_nothing_to_rebuild(monkeypatch):
    from fraud_false_decline_demo.backend.app import app

    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    with TestClient(app) as c:
        pid = c.get("/api/proposals").json()["proposals"][0]["proposal_id"]
        assert c.get(f"/api/proposals/{pid}/reconstruct").status_code == 404


def test_mock_reconstructs_its_own_approval():
    ds = MockDataSource()
    p = ds.proposals().proposals[0]
    ds.approve(p.proposal_id, p.proposal_hash, "x@y")
    out = ds.reconstruct(p.proposal_id)
    assert out.source == "mock fixture" and (out.before_version, out.after_version) == ("1", "2")
    assert out.approver_email == "x@y" and [r["segment_code"] for r in out.after_rows] == p.segment_codes
    json.dumps(out.model_dump())
