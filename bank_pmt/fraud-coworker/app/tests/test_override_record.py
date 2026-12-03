"""Issue #89: an approver's override with a reason, recorded beside the approval. It never writes routing and never approves.

The record is the kit's (fins_coworker.overrides): who decided, the agent's recommendation, the decision, the reason, and
the time. Idempotent per proposal and person. Refused unless the caller's own groups include the approvers group.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from fraud_false_decline_demo.backend import datasource
from fraud_false_decline_demo.backend.live.override_store import INSERT_SQL, TABLE, WarehouseOverrideStore
from fraud_false_decline_demo.backend.router import MOCK_USER

PROPOSAL = "prop-0001"
REASON = "Chargeback spike on segment B this week"


def _proposal(client) -> dict:
    return client.get("/api/proposals").json()["proposals"][0]


def _override(client, reason: str = REASON, proposal_hash: str | None = None, pid: str = PROPOSAL):
    digest = proposal_hash if proposal_hash is not None else _proposal(client)["proposal_hash"]
    return client.post(f"/api/proposals/{pid}/override", json={"proposal_hash": digest, "reason": reason})


def _routing(client) -> dict:
    body = client.get("/api/routing").json()
    return {"routing_version": body["routing_version"], "rows": body["rows"]}


def test_an_approver_overrides_with_a_reason_and_the_record_holds_who_what_why_and_when(client):
    p = _proposal(client)
    r = _override(client)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["recorded_by"] == MOCK_USER and out["already_recorded"] is False and out["override_id"]
    records = client.get("/api/overrides").json()["overrides"]
    assert [(o["proposal_id"], o["proposal_hash"], o["recommendation"], o["decision"], o["recorded_by"], o["reason"])
            for o in records] == [(PROPOSAL, p["proposal_hash"], p["title"], "override", MOCK_USER, REASON)]
    assert records[0]["recorded_at"].endswith("Z")


def test_an_override_never_writes_routing_and_never_approves(client):
    before = _routing(client)
    assert _override(client).status_code == 200
    assert _routing(client) == before
    p = _proposal(client)
    assert p["status"] == "pending_approval" and p["approval"] is None


@pytest.mark.parametrize("reason", ["", "   "])
def test_the_reason_is_required(client, reason):
    r = _override(client, reason=reason)
    assert r.status_code == 422, r.text
    assert r.json()["error"] == "reason-required"
    assert client.get("/api/overrides").json()["overrides"] == []


def test_the_reason_is_bounded(client):
    r = _override(client, reason="x" * 1001)
    assert r.status_code == 422 and r.json()["error"] == "reason-too-long"
    assert client.get("/api/overrides").json()["overrides"] == []


def test_only_an_approver_on_the_callers_own_groups_may_override(client, monkeypatch):
    monkeypatch.setattr(datasource.MockDataSource, "caller_groups", lambda self, *, fresh=True: frozenset())
    r = _override(client)
    assert r.status_code == 403 and r.json() == {"error": "approvers_only"}
    assert client.get("/api/overrides").json()["overrides"] == []


def test_a_draft_that_changed_since_it_was_read_is_refused(client):
    r = _override(client, proposal_hash="sha256:not-the-draft-you-read")
    assert r.status_code == 409 and r.json()["error"] == "proposal_changed"
    assert client.get("/api/overrides").json()["overrides"] == []


def test_an_unknown_proposal_is_404(client):
    r = _override(client, pid="prop-9999")
    assert r.status_code == 404 and r.json()["error"] == "not_found"


def test_an_approved_proposal_cannot_be_overridden(client):
    p = _proposal(client)
    approved = client.post(f"/api/proposals/{PROPOSAL}/approve", json={"proposal_hash": p["proposal_hash"]})
    assert approved.status_code == 200, approved.text
    r = _override(client, proposal_hash=p["proposal_hash"])
    assert r.status_code == 409 and r.json()["error"] == "not_pending"
    assert client.get("/api/overrides").json()["overrides"] == []


def test_a_second_override_by_the_same_approver_is_the_first_record(client):
    assert _override(client, reason="first reason").status_code == 200
    again = _override(client, reason="a different reason")
    assert again.status_code == 200 and again.json()["already_recorded"] is True
    records = client.get("/api/overrides").json()["overrides"]
    assert [o["reason"] for o in records] == ["first reason"]


class _FakeSession:
    """Records each statement the store runs; reads return the rows it is given."""

    def __init__(self, rows=()):
        self.calls: list[tuple[str, str, dict]] = []
        self._rows = list(rows)

    def query(self, name, sql, **params):
        self.calls.append((name, sql, params))
        return list(self._rows)


def test_the_warehouse_store_appends_one_row_on_the_callers_session_and_reads_the_subject():
    from fins_coworker.overrides import OVERRIDE, OverrideRecord

    rec = OverrideRecord("ov-1", "routing_proposal", PROPOSAL, "sha256:abc", "Route B to v6", OVERRIDE, MOCK_USER, REASON,
                         datetime(2026, 10, 25, 15, 0, tzinfo=UTC))
    session = _FakeSession()
    store = WarehouseOverrideStore(lambda: session)
    store.append(rec)
    (name, sql, params), = session.calls
    assert name == "override_insert" and sql == INSERT_SQL and TABLE == "fraud_ops.routing_override"
    assert "INSERT INTO fraud_ops.routing_override" in sql
    row = json.loads(params["rows_json"])[0]
    assert row["override_id"] == "ov-1" and row["actor"] == MOCK_USER and row["reason"] == REASON
    assert row["recorded_at"] == "2026-10-25T15:00:00+00:00"

    read = _FakeSession(rows=[{**row, "recorded_at": "2026-10-25 15:00:00"}])
    got = WarehouseOverrideStore(lambda: read).records("routing_proposal", PROPOSAL)
    assert got == [rec]
    assert read.calls[0][2] == {"subject_kind": "routing_proposal", "subject_id": PROPOSAL}
