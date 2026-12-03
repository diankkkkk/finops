"""AC-3 (and FR-5, G5): a routing write without an approval record is refused with 403
{"error":"approval_required"}, and the routing version doesn't change.

Planted-failure check: `test_plant_guard_removed_is_caught` removes the guard (the broker's `require`
lets everything through) and shows the AC-3 assertions then fail, so the gate test can't pass vacuously.
"""

import pytest

from fraud_false_decline_demo.backend import datasource

PROPOSAL = "prop-0001"


def _version(client) -> str:
    return client.get("/api/routing").json()["routing_version"]


def assert_write_refused(client, body: dict) -> None:
    before = _version(client)
    rows_before = client.get("/api/routing").json()["rows"]
    r = client.post("/api/routing", json=body)
    assert r.status_code == 403, r.text
    assert r.json() == {"error": "approval_required"}
    assert _version(client) == before
    assert client.get("/api/routing").json()["rows"] == rows_before
    assert client.get("/api/feed?limit=1").json()["routing_version"] == before


def test_routing_write_requires_approval(client):
    assert _version(client) == "1"
    assert_write_refused(client, {"proposal_id": PROPOSAL})
    assert_write_refused(client, {"proposal_id": PROPOSAL, "approval_id": None})
    assert_write_refused(client, {"proposal_id": PROPOSAL, "approval_id": "apr-forged0000"})
    assert _version(client) == "1"
    assert client.get("/api/proposals").json()["proposals"][0]["status"] == "pending_approval"


def test_approval_is_spent_by_its_write(client):
    p = client.get("/api/proposals").json()["proposals"][0]
    r = client.post(f"/api/proposals/{PROPOSAL}/approve", json={"proposal_hash": p["proposal_hash"]})
    assert r.status_code == 200 and r.json()["routing_version"] == "2"
    # Replaying the spent approval on the direct write path is still refused.
    assert_write_refused(client, {"proposal_id": PROPOSAL, "approval_id": r.json()["approval"]["approval_id"]})
    assert _version(client) == "2"


def test_approval_must_match_the_exact_proposal(client):
    r = client.post(f"/api/proposals/{PROPOSAL}/approve", json={"proposal_hash": "not-the-hash"})
    assert r.status_code == 409 and r.json()["error"] == "proposal_changed"
    assert _version(client) == "1"


def test_plant_guard_removed_is_caught(client, monkeypatch):
    def no_guard(self, proposal, approval_id):  # the plant: approve anything
        return datasource.Approval(approval_id="apr-plant", proposal_id=proposal["proposal_id"],
                                   proposal_hash="plant", approved_by="nobody", approved_at="1970-01-01T00:00:00Z")

    monkeypatch.setattr(datasource.MockApprovalBroker, "require", no_guard)
    with pytest.raises(AssertionError):
        assert_write_refused(client, {"proposal_id": PROPOSAL})
    assert _version(client) == "2"  # the unguarded write went through, which is what the gate exists to stop
