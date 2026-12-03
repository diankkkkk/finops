"""AC-14 (FR-10, FR-11, D13 layer one): the vendored kit's `ExactApprovalBroker`, driven directly on a fake
Lakebase transaction. The wheel is the pinned one; the broker refuses each of the five bad cases with
nothing written; only the exact approval succeeds, and only once.

The Lakebase and UC SQL behind the fakes is checked against the workspace in Phase B (AC-15)."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

from importlib.metadata import version

import pytest
from fins_coworker import (
    ApprovalDeniedError,
    ApprovalError,
    ApprovalExpiredError,
    ApprovalStaleStateError,
    ApprovalUnavailableError,
    OBOIdentity,
)

from fraud_false_decline_demo.backend.live.governance import REGISTRY, TOOL, signed_rows
from scripts.stage_vendor import verify

from .fakes import AGENT_SP, APP_SP, broker_plane, proposal_record

T0 = datetime(2026, 10, 21, 15, 0, tzinfo=UTC)
APPROVER = OBOIdentity("spencer.cook@databricks.com", "approver-obo-token")
OUTSIDER = OBOIdentity("someone.else@databricks.com", "outsider-obo-token")
APP_SP_CALLER = OBOIdentity(APP_SP, "app-sp-obo-token")
US = timedelta(microseconds=1)


@pytest.fixture
def plane():
    p = broker_plane(now=lambda: T0)
    p.me.user("approver-obo-token", "7001", "spencer.cook@databricks.com")
    p.me.user("outsider-obo-token", "7002", "someone.else@databricks.com", groups=("users",))
    # A service principal never approves, even one in the approvers group (the app SP is not a member).
    p.me.service_principal("app-sp-obo-token", "7003", APP_SP)
    p.record = proposal_record()
    p.ledger.add(p.record)
    p.v1 = p.lakebase.rows()
    return p


def run(coro):
    return asyncio.run(coro)


def propose(plane, now=T0, writer=APPROVER):
    """The broker's routing write is bound to `writer`, the approver who will execute (parent note 7)."""
    return run(plane.governance.propose(plane.record, now, writer=writer))


def assert_nothing_written(plane):
    assert plane.store.writes == [] and plane.store.audit == []
    assert plane.lakebase.rows() == plane.v1
    assert plane.lakebase.executions == [] and plane.lakebase.claims == set()


def test_exact_broker_refusals_and_single_use(plane):
    # The wheel the broker comes from is the pinned one (the tamper half is tests/test_vendor.py).
    assert verify().name == f"fins_coworker_kit-{version('fins-coworker-kit')}-py3-none-any.whl"
    broker, attestor, proposal = propose(plane)

    # 1. No approval.
    with pytest.raises(ApprovalDeniedError):
        run(broker.execute(proposal, None, identity=APPROVER, executed_at=T0 + 2 * US))  # type: ignore[arg-type]

    # 2. An approval for another digest: the same change, proposed again, is a different exact proposal.
    _, _, other = propose(plane, T0 + 5 * US)
    assert other.digest != proposal.digest
    other_approval = run(broker.approve(other, identity=APPROVER, approved_at=T0 + 6 * US))
    with pytest.raises(ApprovalDeniedError, match="exact proposal"):
        run(broker.execute(proposal, other_approval, identity=APPROVER, executed_at=T0 + 7 * US))

    # 3. Approver equals proposer.
    with pytest.raises(ApprovalDeniedError, match="distinct"):
        run(broker.approve(proposal, identity=attestor.proposer_identity(), approved_at=T0 + US))

    # 4. A service principal in the approvers group, and a user outside it.
    for caller in (APP_SP_CALLER, OUTSIDER):
        with pytest.raises(ApprovalDeniedError, match="lacks approve"):
            run(broker.approve(proposal, identity=caller, approved_at=T0 + US))

    assert_nothing_written(plane)

    # The exact approval, by an approvers-group member, executed as that member: version 2, once.
    approval = run(broker.approve(proposal, identity=APPROVER, approved_at=T0 + US))
    result, record = run(broker.execute(proposal, approval, identity=APPROVER, executed_at=T0 + 2 * US))
    assert result["routing_version"] == "2" and result["recovered"] is False
    assert record.proposer_subject == AGENT_SP and record.approver_subject == "7001"
    [change] = plane.store.writes
    assert change.version == "2" and change.approver.email == "spencer.cook@databricks.com"
    # The fraud.rule_version write ran on the approver's own token, not an SP's (parent note 7).
    assert plane.store.writers == [APPROVER]
    assert change.superseded_rule_version_ids == [r["rule_version_id"] for r in signed_rows(plane.record.current_rows)]
    assert [a["segment_code"] for a in plane.store.audit] == sorted(plane.record.segment_codes)
    active = {r["segment_code"]: r for r in plane.lakebase.rows()}
    changed = {s for s, r in active.items() if r["version_number"] == "2"}
    assert changed == set(plane.record.segment_codes)
    assert all(active[s]["deciding_source"] == "issuer_inhouse" for s in changed)
    assert len(plane.lakebase.executions) == 1
    # The Lakebase transaction (claims, execution record, active-row upsert) ran on the approver's own
    # credential (lane gov V1): the app SP has no Lakebase write.
    assert plane.lakebase.writers == ["spencer.cook@databricks.com"]

    # 5. A replay of the spent approval: refused, and still exactly one version 2.
    with pytest.raises(ApprovalError):
        run(broker.execute(proposal, approval, identity=APPROVER, executed_at=T0 + 3 * US))
    assert len(plane.store.writes) == 1 and len(plane.lakebase.executions) == 1


def test_execute_identity_must_be_the_approver(plane):
    broker, _, proposal = propose(plane)
    plane.me.user("second-approver-token", "7009", "marc@databricks.com")
    approval = run(broker.approve(proposal, identity=APPROVER, approved_at=T0 + US))
    with pytest.raises(ApprovalDeniedError, match="execution identity"):
        run(broker.execute(proposal, approval, identity=OBOIdentity("marc@databricks.com", "second-approver-token"),
                           executed_at=T0 + 2 * US))
    assert_nothing_written(plane)


@pytest.mark.parametrize("writer", [None, APP_SP_CALLER, OUTSIDER, OBOIdentity("spencer.cook@databricks.com", None)])
def test_routing_write_runs_only_as_the_attested_approver(plane, writer):
    """The dispatcher is bound to one identity; it writes only when that is the approver the kit attested.
    A broker wired to the app SP, another user or a tokenless identity refuses, and nothing is written."""
    broker, _, proposal = propose(plane, writer=writer)
    approval = run(broker.approve(proposal, identity=APPROVER, approved_at=T0 + US))
    # A tokenless writer is refused before the Lakebase connection opens; a wrong one inside the dispatcher.
    with pytest.raises(ApprovalDeniedError, match="attested approver|own Lakebase credential"):
        run(broker.execute(proposal, approval, identity=APPROVER, executed_at=T0 + 2 * US))
    assert_nothing_written(plane)
    assert plane.store.writers == [] and plane.lakebase.writers == []


@pytest.mark.parametrize("caller", [
    OBOIdentity("spencer.cook@databricks.com", None),          # no token
    OBOIdentity(None, "approver-obo-token"),                   # no forwarded email
    OBOIdentity("not.spencer@databricks.com", "approver-obo-token"),  # forwarded email is not the token's
    OBOIdentity("spencer.cook@databricks.com", "revoked-token"),      # the workspace rejects the token
    OBOIdentity(AGENT_SP, None),                               # the agent, claiming to approve
])
def test_unattested_approver_is_refused(plane, caller):
    broker, _, proposal = propose(plane)
    with pytest.raises(ApprovalDeniedError):
        run(broker.approve(proposal, identity=caller, approved_at=T0 + US))
    assert_nothing_written(plane)


def test_proposer_attested_only_by_the_agent_commit(plane):
    # The row says the agent proposed it, but the Delta commit was made by someone else: not the agent's proposal.
    plane.ledger.authors[plane.record.proposal_id] = APP_SP
    with pytest.raises(ApprovalDeniedError, match="proposer"):
        propose(plane)
    assert_nothing_written(plane)


def test_expired_approval_is_refused(plane):
    broker, _, proposal = propose(plane)
    approval = run(broker.approve(proposal, identity=APPROVER, approved_at=T0 + US))
    with pytest.raises(ApprovalExpiredError):
        run(broker.execute(proposal, approval, identity=APPROVER, executed_at=T0 + timedelta(minutes=5)))
    assert_nothing_written(plane)


def test_routing_moved_since_draft_is_stale(plane):
    # Another approved version landed for one of the segments after the proposal was drafted.
    seg = plane.record.segment_codes[0]
    plane.lakebase.active[seg] = {**plane.lakebase.active[seg], "decline_threshold": 640.0}
    v_moved = plane.lakebase.rows()
    with pytest.raises(ApprovalStaleStateError):
        plane.governance.approve(plane.record, APPROVER)
    assert plane.store.writes == [] and plane.lakebase.rows() == v_moved and plane.lakebase.claims == set()


def test_rows_rewritten_after_drafting_are_refused_even_with_the_stored_digest(plane):
    # Review H1: the agent SP can MODIFY fraud_ops.routing_proposal. A rewrite of proposed_rows that leaves
    # proposal_digest alone must not reach the write: the approval binds the content, not the digest column.
    from dataclasses import replace

    rewritten = replace(plane.record, proposed_rows=[{**r, "decline_threshold": 999.0} for r in plane.record.proposed_rows])
    plane.ledger.add(rewritten)
    with pytest.raises(ApprovalStaleStateError):
        plane.governance.approve(rewritten, APPROVER)
    assert_nothing_written(plane)
    replayed = replace(plane.record, replay={"rows": [{"segment_code": "T3OXTRV", "good_declines_avoided": 99999}]})
    plane.ledger.add(replayed)
    with pytest.raises(ApprovalStaleStateError):
        plane.governance.approve(replayed, APPROVER)
    assert_nothing_written(plane)


def test_concurrent_approvals_write_one_version(plane):
    # Two approvals of the same proposal prepared at version 1 (NFR-5): the first writes, the second is refused.
    b1, _, p1 = propose(plane)
    b2, _, p2 = propose(plane, T0 + 10 * US)
    a1 = run(b1.approve(p1, identity=APPROVER, approved_at=T0 + US))
    a2 = run(b2.approve(p2, identity=APPROVER, approved_at=T0 + 11 * US))
    run(b1.execute(p1, a1, identity=APPROVER, executed_at=T0 + 2 * US))
    with pytest.raises(ApprovalStaleStateError):
        run(b2.execute(p2, a2, identity=APPROVER, executed_at=T0 + 12 * US))
    assert len(plane.store.writes) == 1 and len(plane.lakebase.executions) == 1


def test_lakebase_failure_after_uc_write_converges_on_retry(plane):
    # FR-11 step 5: UC committed, the Lakebase leg failed. The kit claim rolled back with it, so a retry with
    # the same idempotency key goes through, finds the audit rows, and does only the Lakebase step.
    plane.lakebase.fail_upsert = 1
    with pytest.raises(ApprovalUnavailableError):
        plane.governance.approve(plane.record, APPROVER)
    assert len(plane.store.writes) == 1 and plane.lakebase.rows() == plane.v1 and plane.lakebase.claims == set()

    applied = plane.governance.approve(plane.record, APPROVER)
    assert applied.result["recovered"] is True and applied.result["routing_version"] == "2"
    assert len(plane.store.writes) == 1, "a retry never writes a second UC version"
    assert {r["segment_code"] for r in plane.lakebase.rows() if r["version_number"] == "2"} == set(plane.record.segment_codes)


def test_dispatch_only_inside_the_broker_transaction(plane):
    # The registry declares exactly one tool and it is consequential: approval is the only way to it.
    [tool] = REGISTRY.publishable()
    assert tool.name == TOOL and tool.requires_approval
    broker, _, proposal = propose(plane)
    approval = run(broker.approve(proposal, identity=APPROVER, approved_at=T0 + US))
    from fins_coworker import ApprovedAction

    with pytest.raises(RuntimeError, match="approval transaction"):
        run(broker.dispatcher.dispatch(tool, ApprovedAction(proposal, approval)))
    assert_nothing_written(plane)


def test_routing_change_runs_only_through_the_registry(plane):
    """V4: `apply_routing_change` is the registry's ToolSpec. The kit validates its input and audit fields; the
    dispatcher refuses any tool or proposal that did not come from `REGISTRY`, even inside a live transaction."""
    from dataclasses import replace

    from fins_coworker import (ApprovalUnavailableError, Capability, ExactApprovalBroker, ProposalValidationError,
                               ToolEffect, ToolRegistry)

    from fraud_false_decline_demo.backend.live.governance import (APPLY_ROUTING_CHANGE, REGISTRY_DIGEST,
                                                                  FraudCapabilityAuthorizer, RoutingDispatcher)

    assert REGISTRY.get(TOOL) is APPLY_ROUTING_CHANGE
    assert APPLY_ROUTING_CHANGE.effect is ToolEffect.CONSEQUENTIAL
    assert APPLY_ROUTING_CHANGE.required_capability is Capability.APPROVE
    assert set(APPLY_ROUTING_CHANGE.audit_fields) <= set(APPLY_ROUTING_CHANGE.output_schema["required"])

    # The registry's input schema refuses a row outside the declared shape before anything is proposed.
    bad = replace(plane.record, proposed_rows=[{**plane.record.proposed_rows[0], "static_rules": [{}]},
                                               *plane.record.proposed_rows[1:]])
    with pytest.raises(ProposalValidationError, match="item count"):
        run(plane.governance.propose(bad, T0, writer=APPROVER))

    # A lookalike tool in another registry: same name, a looser row cap. Its broker runs the real transaction
    # and dispatcher, and the dispatcher refuses it there.
    schema = APPLY_ROUTING_CHANGE.input_schema
    lookalike = replace(APPLY_ROUTING_CHANGE, input_schema={**schema, "properties": {
        **schema["properties"], "proposed_rows": {**schema["properties"]["proposed_rows"], "maxItems": 73}}})
    gov = plane.governance
    _, attestor, _ = propose(plane)
    foreign = ExactApprovalBroker(
        ToolRegistry([lookalike]), attestor, FraudCapabilityAuthorizer(attestor, gov.agent_sp, gov.approvers_group),
        gov.executor_for(plane.record.segment_codes, APPROVER),
        RoutingDispatcher(gov.ledger, gov.store, gov.clock, APPROVER))
    p = run(foreign.propose(
        case_id=plane.record.proposal_id, case_version=1, tool_name=TOOL,
        scope={"case_id": plane.record.proposal_id}, payload={
            "case_id": plane.record.proposal_id, "proposal_digest": plane.record.proposal_digest,
            "proposed_rows": signed_rows(plane.record.proposed_rows)},
        evidence_refs=plane.record.evidence_refs, proposed_at=T0, expires_at=T0 + timedelta(minutes=5),
        idempotency_key="k" * 64, identity=attestor.proposer_identity()))
    assert p.registry_digest != REGISTRY_DIGEST
    a = run(foreign.approve(p, identity=APPROVER, approved_at=T0 + US))
    with pytest.raises(ApprovalUnavailableError) as refused:
        run(foreign.execute(p, a, identity=APPROVER, executed_at=T0 + 2 * US))
    assert "declared in REGISTRY" in str(refused.value.__cause__)
    assert_nothing_written(plane)

    # The real registry's tool goes through: the result carries the declared audit fields.
    applied = plane.governance.approve(plane.record, APPROVER)
    assert all(applied.result[f] for f in APPLY_ROUTING_CHANGE.audit_fields)


def test_approver_role_comes_from_the_kit_roster(plane, monkeypatch):
    """V6: the approve capability is the kit roster's answer on the routing_role axis, built from the person's
    own OBO `/Me` groups. A service principal is never on it; emptying the roster refuses even a group member."""
    from fins_coworker.mechanics.roster import RosterProvider

    from fraud_false_decline_demo.backend.live import governance
    from fraud_false_decline_demo.backend.live.governance import APPROVER_ROLE, ROLE_AXIS, SEGMENTATION, obo_roster

    from .fakes import APPROVERS

    # The role is an attribute axis, never the kit's platform-enforced isolation axis.
    assert [a.kind for a in SEGMENTATION.axes] == ["attribute"]
    assert all(a.row_filter_key is None and a.group_prefix is None for a in SEGMENTATION.axes)

    roster = obo_roster({"spencer.cook@databricks.com": frozenset({APPROVERS, "users"}),
                         "someone.else@databricks.com": frozenset({"users"})}, APPROVERS)
    assert isinstance(roster, RosterProvider)
    assert roster.members_on(ROLE_AXIS, APPROVER_ROLE) == ["spencer.cook@databricks.com"]
    assert roster.axis_value("someone.else@databricks.com", ROLE_AXIS) is None
    assert obo_roster({"spencer.cook@databricks.com": frozenset({APPROVERS})}, "").members_on(ROLE_AXIS, APPROVER_ROLE) == []

    # A service principal in the approvers group is attested but never on the roster.
    plane.me.service_principal("grouped-sp-token", "7004", "grouped-sp", groups=(APPROVERS,))
    broker, attestor, proposal = propose(plane)
    with pytest.raises(ApprovalDeniedError, match="approve capability"):
        run(broker.approve(proposal, identity=OBOIdentity("grouped-sp", "grouped-sp-token"), approved_at=T0 + US))
    assert attestor.subject_of("grouped-sp") is None

    # The authorizer reads the roster: with an empty one, the approver in the group is refused.
    real = governance.obo_roster
    monkeypatch.setattr(governance, "obo_roster", lambda people, group: real({}, group))
    with pytest.raises(ApprovalDeniedError, match="approve capability"):
        run(broker.approve(proposal, identity=APPROVER, approved_at=T0 + US))
    monkeypatch.setattr(governance, "obo_roster", real)
    assert run(broker.approve(proposal, identity=APPROVER, approved_at=T0 + US)).approver.email == APPROVER.email
    assert_nothing_written(plane)


@pytest.fixture
def live_approve(monkeypatch):
    """The real routes with LiveDataSource on fakes, its approvals going through the kit broker plane."""
    from fastapi.testclient import TestClient

    from fraud_false_decline_demo.backend.app import app
    from fraud_false_decline_demo.backend.datasource import LiveDataSource

    from .fakes import live_plane

    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    reads = live_plane()
    row = reads.tables.routing_proposal[0]
    bp = broker_plane()
    bp.me.user("approver-obo-token", "7001", "spencer.cook@databricks.com")
    bp.me.service_principal("app-sp-obo-token", "7003", APP_SP)
    bp.record = proposal_record(tuple(json.loads(row["segment_codes"])), row["proposal_id"])
    row["proposal_digest"] = bp.record.proposal_digest
    bp.ledger.add(bp.record)
    source = LiveDataSource(reads.source._warehouse, bp.lakebase, reads.feed_jobs, reads.source._scoring, bp.governance)
    with TestClient(app) as c:
        app.state.datasource = source
        yield c, bp


def _approve(c, bp, token, email, digest=None):
    return c.post(f"/api/proposals/{bp.record.proposal_id}/approve",
                  json={"proposal_hash": digest or bp.record.proposal_digest},
                  headers={"X-Forwarded-Access-Token": token, "X-Forwarded-Email": email})


def test_live_approve_route_refuses_rewritten_rows(live_approve):
    # Review H1 at the route: the presented digest equals the stored one, but the stored rows changed.
    from dataclasses import replace

    c, bp = live_approve
    bp.ledger.add(replace(bp.record, proposed_rows=[{**r, "decline_threshold": 999.0} for r in bp.record.proposed_rows]))
    r = _approve(c, bp, "approver-obo-token", "spencer.cook@databricks.com")
    assert r.status_code == 409 and r.json() == {"error": "proposal_changed"}
    assert bp.store.writes == [] and bp.lakebase.executions == []


def test_live_approve_route_heals_a_failed_lakebase_leg_on_retry(live_approve):
    # Review M1: UC committed and audited, the Lakebase upsert failed. The retry must reach the dispatcher's
    # recovery (UC is ahead, never behind), not stop at "already_approved" before governance runs.
    c, bp = live_approve
    bp.lakebase.fail_upsert = 1
    first = _approve(c, bp, "approver-obo-token", "spencer.cook@databricks.com")
    assert first.status_code >= 500 and len(bp.store.writes) == 1 and bp.lakebase.executions == []
    retry = _approve(c, bp, "approver-obo-token", "spencer.cook@databricks.com")
    assert retry.status_code == 200, retry.text
    assert retry.json()["routing_version"] == "2"
    assert len(bp.store.writes) == 1 and len(bp.lakebase.executions) == 1  # UC once, Lakebase now caught up
    again = _approve(c, bp, "approver-obo-token", "spencer.cook@databricks.com")
    assert again.status_code == 409 and again.json() == {"error": "already_approved"}


def test_live_approve_route_writes_once_and_maps_refusals(live_approve):
    c, bp = live_approve
    assert _approve(c, bp, "approver-obo-token", "spencer.cook@databricks.com", "0" * 64).json() == {"error": "proposal_changed"}
    sp = _approve(c, bp, "app-sp-obo-token", APP_SP)
    assert sp.status_code == 403 and sp.json() == {"error": "approval_denied", "reason": "not_an_approver"}
    assert bp.store.writes == []

    ok = _approve(c, bp, "approver-obo-token", "spencer.cook@databricks.com")
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["routing_version"] == "2"
    assert body["approval"]["approved_by"] == "spencer.cook@databricks.com"
    assert body["approval"]["proposal_hash"] == bp.record.proposal_digest

    again = _approve(c, bp, "approver-obo-token", "spencer.cook@databricks.com")
    assert again.status_code == 409 and again.json() == {"error": "already_approved"}
    assert len(bp.store.writes) == 1 and len(bp.lakebase.executions) == 1
    # A bare write without an approval envelope is still refused before anything is read.
    bare = c.post("/api/routing", json={"proposal_id": bp.record.proposal_id, "approval_id": "forged"},
                  headers={"X-Forwarded-Access-Token": "approver-obo-token", "X-Forwarded-Email": "spencer.cook@databricks.com"})
    assert bare.status_code == 403 and bare.json() == {"error": "approval_required"}
