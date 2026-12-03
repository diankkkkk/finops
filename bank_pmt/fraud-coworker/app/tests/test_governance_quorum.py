"""ADR 0023 item 7: the governance seams a run's two-person approval needs (live/governance.py). A proposal is rebuilt at
its first approval's time, a run brings its own authorizer, and the audit names both approvers and binds the kit record."""
import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from fins_coworker import ApprovalDeniedError, Capability, OBOIdentity

from fraud_false_decline_demo.backend.live import governance as G
from fraud_false_decline_demo.backend.live.approval_state import LakebaseApprovalExecutor, LakebaseApprovalState

from .fakes import AGENT_SP, broker_plane, proposal_record

NOW = datetime(2026, 11, 5, 18, 0, tzinfo=UTC)
OWNER, CO = "spencer.cook@databricks.com", "marc.leprince@databricks.com"
US = timedelta(microseconds=1)


class Both:
    """Approves anyone attested on this request, or an absent (subject, email) whose envelope the tile issued."""

    def __init__(self, attestor, absent=()):
        self.attestor, self.absent = attestor, set(absent)

    async def authorize(self, principal, capability):
        if principal.subject == AGENT_SP:
            return capability is Capability.INVESTIGATE
        return capability is Capability.APPROVE and (
            self.attestor.subject_of(principal.email) == principal.subject
            or (principal.subject, principal.email) in self.absent)


def plane():
    p = broker_plane(now=lambda: NOW)
    rec = proposal_record()
    p.ledger.add(rec)
    p.me.user("owner-tok", "1001", OWNER)
    p.me.user("co-tok", "1002", CO)
    return p, rec


def test_a_proposal_rebuilt_at_its_first_time_has_the_same_digest():
    p, rec = plane()

    async def three():
        _, _, first = await p.governance.propose(rec, NOW)
        _, _, again = await p.governance.propose(rec, NOW + timedelta(minutes=3), proposed_at=NOW)
        _, _, later = await p.governance.propose(rec, NOW + timedelta(minutes=3))
        return first, again, later

    first, again, later = asyncio.run(three())
    assert again.digest == first.digest and later.digest != first.digest
    assert again.expires_at == NOW + G.APPROVAL_TTL


def test_a_run_authorizer_replaces_the_group_roster_and_the_default_is_unchanged():
    p, rec = plane()
    p.me.user("reader-tok", "1003", "reader@x", groups=())
    reader = OBOIdentity("reader@x", "reader-tok")

    async def approve(g):
        broker, _, proposal = await g.propose(rec, NOW, writer=reader)
        return await broker.approve(proposal, identity=reader, approved_at=NOW + US)

    assert asyncio.run(approve(replace(p.governance, authorizer_for=lambda a: Both(a)))).approver.email == "reader@x"
    with pytest.raises(ApprovalDeniedError):
        asyncio.run(approve(p.governance))  # the default still wants the approvers group


def test_a_two_person_change_records_both_approvers_and_the_kits_combined_digest():
    p, rec = plane()
    owner, co = OBOIdentity(OWNER, "owner-tok"), OBOIdentity(CO, "co-tok")

    async def flow():
        b1, _, proposal = await replace(p.governance, authorizer_for=lambda a: Both(a)).propose(rec, NOW, writer=owner)
        first = await b1.approve(proposal, identity=owner, approved_at=NOW + US)
        g2 = replace(p.governance, authorizer_for=lambda a: Both(a, absent={("1001", OWNER)}))
        b2, _, again = await g2.propose(rec, NOW + timedelta(minutes=1), writer=co, proposed_at=NOW)
        second = await b2.approve(again, identity=co, approved_at=NOW + timedelta(minutes=1))

        async def issued(digest):
            return digest in {first.envelope_digest, second.envelope_digest}

        return await b2.execute_quorum(again, [first, second], quorum=2, identity=co, issued=issued,
                                       executed_at=NOW + timedelta(minutes=1) + US)

    _, record = asyncio.run(flow())
    [change] = p.store.writes
    assert change.approver.email == CO and [a.email for a in change.co_approvers] == [OWNER]
    assert change.approval_envelope_digest == record.approval_digest and record.co_approver_subjects == ("1001",)
    assert {a["approval_envelope_digest"] for a in p.store.audit} == {record.approval_digest}


def test_a_one_person_change_keeps_its_envelope_digest_and_no_co_approvers():
    p, rec = plane()
    applied = p.governance.approve(rec, OBOIdentity(OWNER, "owner-tok"))
    [change] = p.store.writes
    assert change.co_approvers == () and change.approval_envelope_digest == applied.approval.envelope_digest


def test_the_approval_executor_names_its_state_class():
    assert LakebaseApprovalExecutor.state_class is LakebaseApprovalState
