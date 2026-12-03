"""AC-2: with FRAUD_DEMO_DATA=live on fakes that replay gate 1 payloads (endpoint responses in the served
shape, UC rows as the statement API returns them, Lakebase routing rows), every existing route returns a
body that validates against the unchanged models and has the same shape as mock. The OpenAPI schema for
the existing routes equals the mock snapshot. Nested and JSON-string (gate 1 R7) score payloads both
validate, and the app always emits the nested shape.

The approval goes through the real kit broker with the live UC ledger and rule-version store SQL classes
over the fake warehouse; only the Lakebase transaction is in memory (AC-14 covers it)."""

import asyncio
import dataclasses
import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from fins_coworker import ApprovalDeniedError
from pydantic import BaseModel

from fraud_false_decline_demo.backend.datasource import LiveDataSource
from fraud_false_decline_demo.backend.live.governance import Governance, proposal_content_digest
from fraud_false_decline_demo.backend.live.uc import UcProposalLedger, UcRuleVersionStore
from fraud_false_decline_demo.backend.models import (
    ApproveOut,
    AuthorizationOut,
    ComparisonOut,
    ErrorOut,
    FeedOut,
    FeedStateOut,
    MeOut,
    ProposalsOut,
    RoutingOut,
    VersionOut,
)

from . import fakes
from .test_api_schema_snapshot import live_contract, load_snapshot, mock_contract, schema_differences

APPROVER_TOKEN = "approver-obo-token"
APPROVER = {"X-Forwarded-Access-Token": APPROVER_TOKEN, "X-Forwarded-Email": "spencer.cook@databricks.com"}
COMMIT_VERSION = 7


class LakebaseRouting:
    """The app SP's routing read over the same in-memory Lakebase the approval writes, plus the fallback row."""

    def __init__(self, lake: fakes.FakeLakebase):
        self._lake, self._fallback = lake, fakes.FakeRoutingStore().rows()[-1]

    def rows(self) -> list[dict[str, Any]]:
        return [*self._lake.rows(), self._fallback]


def live_source(json_strings: bool) -> tuple[LiveDataSource, fakes.LivePlane, fakes.BrokerPlane]:
    """LiveDataSource on fakes, with a pending proposal the agent SP drafted and committed."""
    tables = fakes.Tables.from_fixtures(json_strings=json_strings)
    plane = fakes.live_plane(tables)
    bp = fakes.broker_plane()
    bp.me.user(APPROVER_TOKEN, "7001", APPROVER["X-Forwarded-Email"])
    row = tables.routing_proposal[0]
    drafted = fakes.proposal_record(tuple(json.loads(row["segment_codes"])), row["proposal_id"])
    # The digest covers exactly what the row stores (the agent mints it over the stored content).
    stored = dataclasses.replace(drafted, proposed_rows=[{**r, "updated_at": None} for r in drafted.proposed_rows],
                                 replay=json.loads(row["replay"]), evidence_refs=tuple(json.loads(row["evidence_refs"])))
    bp.record = dataclasses.replace(stored, proposal_digest=proposal_content_digest(stored))
    row.update(proposal_digest=bp.record.proposal_digest, proposed_by=fakes.AGENT_SP,
               current_rows=json.dumps(bp.record.current_rows), proposed_rows=json.dumps(stored.proposed_rows))
    tables.commit_versions[row["proposal_id"]] = [COMMIT_VERSION]
    tables.delta_history = [{"version": COMMIT_VERSION + 1, "userName": "spencer.cook@databricks.com"},
                            {"version": COMMIT_VERSION, "userName": fakes.AGENT_SP}]
    warehouse = plane.source._warehouse
    gov = Governance(user_client=bp.me.user_client, agent_sp=fakes.AGENT_SP, approvers_group=fakes.APPROVERS,
                     ledger=UcProposalLedger(warehouse.as_app()), store=UcRuleVersionStore(warehouse.as_app(), warehouse.as_user),
                     routing=bp.lakebase, executor_for=bp.lakebase.executor)
    source = LiveDataSource(warehouse, LakebaseRouting(bp.lakebase), plane.feed_jobs, plane.source._scoring, gov)
    return source, plane, bp


def _call_all(c: TestClient, headers: dict[str, str], proposal_hash: str, rescore_id: int | None) -> dict[str, Any]:
    """Every existing route, in beat order, with the model its body must validate against."""
    feed = c.get("/api/feed", params={"limit": 20}, headers=headers)
    first = feed.json()["items"][0]["request"]["authorization_id"]
    proposal_id = c.get("/api/proposals", headers=headers).json()["proposals"][0]["proposal_id"]
    calls = {
        "version": (c.get("/api/version", headers=headers), 200, VersionOut),
        "me": (c.get("/api/me", headers=headers), 200, MeOut),
        "feed": (feed, 200, FeedOut),
        "feed_start": (c.post("/api/feed/start", headers=headers), 200, FeedStateOut),
        "feed_stop": (c.post("/api/feed/stop", headers=headers), 200, FeedStateOut),
        "auth": (c.get(f"/api/auth/{first}", headers=headers), 200, AuthorizationOut),
        "auth_404": (c.get("/api/auth/999999999", headers=headers), 404, ErrorOut),
        "comparison": (c.get("/api/comparison", headers=headers), 200, ComparisonOut),
        "proposals": (c.get("/api/proposals", headers=headers), 200, ProposalsOut),
        "routing": (c.get("/api/routing", headers=headers), 200, RoutingOut),
        "write_without_approval": (c.post("/api/routing", json={"proposal_id": proposal_id}, headers=headers), 403, None),
        "approve_stale_hash": (c.post(f"/api/proposals/{proposal_id}/approve", json={"proposal_hash": "0" * 16},
                                      headers=headers), 409, ErrorOut),
        "approve": (c.post(f"/api/proposals/{proposal_id}/approve", json={"proposal_hash": proposal_hash},
                           headers=headers), 200, ApproveOut),
    }
    calls["approve_again"] = (c.post(f"/api/proposals/{proposal_id}/approve", json={"proposal_hash": proposal_hash},
                                     headers=headers), 409, ErrorOut)
    calls["routing_after"] = (c.get("/api/routing", headers=headers), 200, RoutingOut)
    calls["proposals_after"] = (c.get("/api/proposals", headers=headers), 200, ProposalsOut)
    if rescore_id is not None:
        calls["auth_rescored"] = (c.get(f"/api/auth/{rescore_id}", headers=headers), 200, AuthorizationOut)
    return calls


# The Interface's one optional request field (A19). contract.ScoringRequest omits it when unset, so a mock
# request without it and a live rescore with it are the same shape.
OMITTED_WHEN_UNSET = {"replay_ref"}


def shape_differences(mock: Any, live: Any, path: str = "$") -> list[str]:
    """Where the live body's structure differs from mock's: object keys, and list items by their first entry.
    Scalar values may differ, null stands in for any scalar, and an OMITTED_WHEN_UNSET key may be absent."""
    if isinstance(mock, dict) and isinstance(live, dict):
        extra = sorted((set(live) ^ set(mock)) - OMITTED_WHEN_UNSET)
        out = [f"{path}: keys {extra}"] if extra else []
        return out + [d for k in mock.keys() & live.keys() for d in shape_differences(mock[k], live[k], f"{path}.{k}")]
    if isinstance(mock, list) and isinstance(live, list):
        return shape_differences(mock[0], live[0], f"{path}[0]") if mock and live else []
    if mock is None or live is None or not isinstance(mock, dict | list) and not isinstance(live, dict | list):
        return []
    return [f"{path}: {type(mock).__name__} in mock, {type(live).__name__} in live"]


def _validated(name: str, call: tuple[Any, int, type[BaseModel] | None]) -> Any:
    r, status, model = call
    assert r.status_code == status, (name, r.status_code, r.text)
    body = r.json()
    if model is not None:
        model.model_validate(body)
    return body


def _mock_bodies(monkeypatch) -> dict[str, Any]:
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        p = c.get("/api/proposals").json()["proposals"][0]
        return {k: _validated(k, v) for k, v in _call_all(c, {}, p["proposal_hash"], None).items()}


@pytest.mark.parametrize("json_strings", [False, True], ids=["nested", "json_string"])
def test_live_routes_match_mock_contract(monkeypatch, json_strings):
    # Schema half: 0 differences from the mock snapshot, in mock and in live.
    snap = load_snapshot()
    assert schema_differences(snap, mock_contract(monkeypatch)) == []
    assert schema_differences(snap, live_contract(monkeypatch)) == []

    mock = _mock_bodies(monkeypatch)
    source, plane, bp = live_source(json_strings)
    rescore = plane.tables.history[0]
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        app.state.datasource = source
        live = {k: _validated(k, v) for k, v in _call_all(c, APPROVER, bp.record.proposal_digest,
                                                         rescore["authorization_id"]).items()}

    # Payload half: same structure as mock on every route.
    for name, body in mock.items():
        assert shape_differences(body, live[name]) == [], name
    assert shape_differences(mock["auth"], live["auth_rescored"]) == []
    assert live["feed"]["data_mode"] == "live" and mock["feed"]["data_mode"] == "mock"
    assert live["write_without_approval"] == mock["write_without_approval"] == {"error": "approval_required"}
    assert live["approve_stale_hash"]["error"] == "proposal_changed"
    assert live["approve_again"]["error"] == "already_approved"

    # Served JSON strings are decoded; the app always emits the nested shape.
    for item in [*live["feed"]["items"], live["auth"], live["auth_rescored"]]:
        r = item["response"]
        assert isinstance(r["scores"], list) and isinstance(r["inhouse_reasons"], list) and isinstance(r["timing_ms"], dict)

    # The rescored detail is the endpoint's response to the history row's request, read as the user,
    # scored as the app SP; nothing predicted.
    (endpoint, records), = plane.service.serving_endpoints.queries
    assert endpoint == "fraud-demo-scoring" and records[0]["authorization_id"] == rescore["authorization_id"]
    # A19: a replayed request names its own authorization and keeps the recorded timestamp, so the endpoint
    # scores it with the as-of features (an unresolved replay_ref is an endpoint error, never a fallback).
    assert records[0]["replay_ref"] == str(rescore["authorization_id"])
    assert records[0]["request_timestamp"] == rescore["request_timestamp"]
    assert live["auth_rescored"]["request"] == records[0]
    served = plane.tables.predictions[rescore["authorization_id"]]
    assert live["auth_rescored"]["response"]["recommendation"] == served["recommendation"]
    # Two history lookups (the rescored id and the 404), both as the user; only the found one is scored.
    rescores = [e for e in plane.log if e.route == "rescore"]
    assert len(rescores) == 2 and all(e.token == APPROVER_TOKEN for e in rescores)

    # The approval wrote version 2 once, through the UC store, and routing reads it back from Lakebase.
    assert live["approve"]["routing_version"] == "2"
    assert live["approve"]["approval"]["approved_by"] == APPROVER["X-Forwarded-Email"]
    assert live["approve"]["proposal"]["status"] == "approved"
    assert live["routing_after"]["routing_version"] == "2" and live["routing"]["routing_version"] == "1"
    assert len(live["routing_after"]["rows"]) == 73
    segments = set(bp.record.segment_codes)
    new = [r for r in plane.tables.rule_version.values() if r["version_number"] == "2"]
    assert {json.loads(r["condition_logic"])["segment_code"] for r in new} == segments and len(new) == len(segments)
    assert {a["segment_code"] for a in plane.tables.audit} == segments and len(plane.tables.audit) == len(segments)
    assert [p["status"] for p in live["proposals_after"]["proposals"]] == ["approved"]
    # Both writes, the fraud.rule_version MERGE and the fraud_ops.routing_change_audit insert, ran as the approver
    # (parent note 7, lane gov V1: the app SP holds no MODIFY on either); the ledger reads and the recovery check
    # ran as the app SP; every other read ran as the approver.
    # CS-6 adds one: which audited rule versions exist in fraud.rule_version, an integrity read like audit_applied
    # (readers hold no SELECT there); only the record check's pass or fail reaches the user.
    app_sp_routes = {"ledger_proposal", "ledger_commit_start", "ledger_commit_version", "ledger_history", "audit_applied",
                     "record_rule_versions"}
    # Gate-3 review M3: the rule-version read runs only for a viewer who can read the approval record; this source
    # wires no approvers-only reader, so it is not run here (test_record_checks covers the approver path).
    assert "record_rule_versions" not in {e.route for e in plane.log}
    assert (app_sp_routes - {"record_rule_versions"}) | {"rule_version_merge", "audit_insert"} <= {e.route for e in plane.log}
    assert all(e.token == fakes.SERVICE_TOKEN for e in plane.log if e.route in app_sp_routes)
    assert all(e.token == APPROVER_TOKEN for e in plane.log if e.route not in app_sp_routes)
    assert [e.token for e in plane.log if e.route in ("rule_version_merge", "audit_insert")] == [APPROVER_TOKEN] * 2


def test_from_env_wires_the_kit_broker_on_uc_and_lakebase(monkeypatch):
    """Live approve is not a 503 stub: startup builds the broker on the UC ledger and store and the Lakebase executor."""
    from fraud_false_decline_demo.backend.live.approval_state import LakebaseApprovalExecutor

    from .test_datasource import StartupPlane

    StartupPlane().install(monkeypatch)
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app):
        gov = app.state.datasource._governance
        assert isinstance(gov, Governance)
        assert isinstance(gov.ledger, UcProposalLedger) and isinstance(gov.store, UcRuleVersionStore)
        executor = gov.executor_for(("T3OXTRV",), None)
        assert isinstance(executor, LakebaseApprovalExecutor)
        # Wired to ApproverLakebase: no user token, no Lakebase connection (lane gov V1).
        with pytest.raises(ApprovalDeniedError, match="own Lakebase credential"):
            asyncio.run(executor.transact(lambda state: None))
        assert gov.agent_sp == fakes.AGENT_SP and gov.approvers_group == fakes.APPROVERS


def test_commit_author_needs_one_insert_commit_by_name():
    tables = fakes.Tables.from_fixtures()
    plane = fakes.live_plane(tables)
    ledger = UcProposalLedger(plane.source._warehouse.as_app())
    tables.delta_history = [{"version": 3, "userName": fakes.AGENT_SP}, {"version": 4, "userName": "someone@x"}]
    tables.commit_versions = {"a": [3], "b": [4], "c": [], "d": [3, 4]}
    assert ledger.commit_author("a") == fakes.AGENT_SP
    assert ledger.commit_author("b") == "someone@x"
    assert ledger.commit_author("c") is None and ledger.commit_author("d") is None


def test_commit_author_reads_the_change_feed_from_the_rows_own_time_never_version_0():
    # Delta keeps change-feed files 168 h; version 0 of routing_proposal aged out on 2026-11-09 and every attestation
    # then failed ("proposer identity could not be attested"). The read starts at the proposal's created_at instead.
    from fraud_false_decline_demo.backend.live import uc
    assert "', 0)" not in uc._COMMIT_VERSION_SQL and ":start" in uc._COMMIT_VERSION_SQL
    tables = fakes.Tables.from_fixtures()
    plane = fakes.live_plane(tables)
    ledger = UcProposalLedger(plane.source._warehouse.as_app())
    tables.delta_history = [{"version": 3, "userName": fakes.AGENT_SP}]
    tables.commit_versions = {"a": [3]}
    tables.proposal_starts = {"a": "2026-11-10 14:50:00"}
    assert ledger.commit_author("a") == fakes.AGENT_SP
    assert tables.commit_version_starts == ["2026-11-10 14:50:00"]
    # No row (or no created_at) means no start, so no author: fail closed, never fall back to version 0.
    assert ledger.commit_author("missing") is None


# --- review M7: a pending draft that can no longer be approved is shown and refused as superseded ---

def test_an_older_draft_is_superseded_by_a_newer_one_and_refused(monkeypatch):
    from fraud_false_decline_demo.backend.app import app

    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    source, plane, bp = live_source(json_strings=True)
    rows = plane.tables.routing_proposal
    older = rows[0]
    rows.insert(0, {**older, "proposal_id": "prop-newer-1", "created_at": "2099-01-01T00:00:00Z",
                    "proposal_digest": "f" * 64})
    with TestClient(app) as c:
        app.state.datasource = source
        listed = {p["proposal_id"]: p for p in c.get("/api/proposals", headers=APPROVER).json()["proposals"]}
        assert listed["prop-newer-1"]["status"] == "pending_approval"
        assert listed[older["proposal_id"]]["status"] == "superseded"
        assert listed[older["proposal_id"]]["superseded_reason"] == "a newer draft replaces it"
        r = c.post(f"/api/proposals/{older['proposal_id']}/approve", json={"proposal_hash": bp.record.proposal_digest},
                   headers=APPROVER)
    assert r.status_code == 409 and r.json() == {"error": "proposal_changed"}
    assert bp.lakebase.executions == []


def test_mark_superseded_on_moved_routing():
    from fraud_false_decline_demo.backend.datasource import MockDataSource, mark_superseded

    ds = MockDataSource()
    props = ds.proposals().proposals
    active = ds.routing().rows
    assert [p.status for p in mark_superseded(props, active)] == [p.status for p in props]  # nothing moved
    moved = [r.model_copy(update={"decline_threshold": r.decline_threshold + 1}) for r in active]
    out = mark_superseded(props, moved)
    pend = [p for p, q in zip(props, out) if p.status == "pending_approval"]
    assert pend and all(q.status == "superseded" and q.superseded_reason == "routing changed since it was drafted"
                        for p, q in zip(props, out) if p.status == "pending_approval")


def test_an_approved_newer_draft_keeps_an_older_pending_one_superseded():
    # 10/23: prop-20261023-2 (drafted on stale metrics) came back as pending once the newer prop-20261023-3 was
    # approved. Any newer draft, whatever its status, supersedes an older pending one.
    from fraud_false_decline_demo.backend.datasource import MockDataSource, mark_superseded

    ds = MockDataSource()
    base = ds.proposals().proposals[0]
    active = ds.routing().rows
    newer = base.model_copy(update={"proposal_id": "prop-new", "status": "approved"})
    older = base.model_copy(update={"proposal_id": "prop-old", "status": "pending_approval"})
    out = mark_superseded([newer, older], active)
    assert [q.status for q in out] == ["approved", "superseded"]
    assert out[1].superseded_reason == "a newer draft replaces it"


def test_a_refused_approval_drops_the_cached_proposals(monkeypatch):
    # Review L3: after a 409 the screen re-reads proposals and routing instead of a cached view.
    from fraud_false_decline_demo.backend.app import app
    from fins_coworker.mechanics.read_cache import identity_key

    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    source, plane, bp = live_source(json_strings=True)
    with TestClient(app) as c:
        app.state.datasource = source
        c.get("/api/proposals", headers=APPROVER)
        ikey = identity_key(APPROVER_TOKEN)
        assert source._cache.peek("proposals", ikey, ()) is not None
        r = c.post(f"/api/proposals/{bp.record.proposal_id}/approve", json={"proposal_hash": "0" * 64}, headers=APPROVER)
    assert r.status_code == 409
    assert source._cache.peek("proposals", ikey, ()) is None
