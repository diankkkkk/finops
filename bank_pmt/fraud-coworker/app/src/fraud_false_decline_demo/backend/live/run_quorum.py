"""Two-person approval in a run (ADR 0023 item 7): when a co-approver holds the hat at a change's first approval, the change
needs two different people, in either order, on the same exact kit proposal, inside one approval window. The first approval
is kept as pending; the second executes through the kit's `execute_quorum` with the stored quorum lock. A solo run needs one.

The quorum never drops once locked, and a quorum of 1 lets only the run's owner execute alone. A stored quorum-1 lock counts as 2 when a co-approver held the hat at or before it, or
when an earlier window of the same proposal was locked at 2. A stored approval counts only when the workspace says its
subject is the person its email names (`FraudIdentityAttestor.vouch`), never on the row's own word.

Imports only the kit, governance and run_record.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, TypeVar

from fins_coworker import (
    ActingPrincipal,
    ApprovalDeniedError,
    ApprovalEnvelope,
    ApprovalError,
    ApprovalStaleStateError,
    ApprovalUnavailableError,
    Capability,
)
from fins_coworker.runs import Hat, QuorumLock, lock_quorum

from .governance import Applied, FraudIdentityAttestor, Governance, ProposalRecord
from .run_record import WindowLock, person_of

_TICK = timedelta(microseconds=1)
T = TypeVar("T")


def may_approve(email: str, *, owner: str, hat: Hat | None) -> bool:
    """A run's owner, or a person wearing the co-approver hat in it, may approve there. Nobody else."""
    return person_of(email).casefold() == person_of(owner).casefold() or hat is Hat.CO_APPROVER


class RunCapabilityAuthorizer:
    """`CapabilityAuthorizer` for one run. The agent SP investigates. APPROVE goes to the owner or a co-approver who is
    attested on this request, or who made an approval this run's store issued and whom the workspace vouches for
    (execute_quorum re-authorizes an absent co-approver at execute time). The approvers-group roster does not apply in a
    run: the hat does. Building one only keeps its arguments, so `Governance.broker` never raises here; a failing read
    inside `authorize` is mapped by the kit to ApprovalDeniedError."""

    def __init__(self, attestor: Any, agent_sp: str, *, owner: str, run_name: str, book: Any):
        self._attestor, self._agent, self._owner, self._run, self._book = attestor, agent_sp, owner, run_name, book

    async def authorize(self, principal: ActingPrincipal, capability: Capability) -> bool:
        if principal.subject == self._agent:
            return capability is Capability.INVESTIGATE
        if capability is not Capability.APPROVE:
            return False
        here = self._attestor.subject_of(principal.email) == principal.subject
        if not here and (not self._book.approver_issued(principal.subject, principal.email)
                         or self._attestor.vouch(principal.subject, principal.email) != principal):
            return False
        return may_approve(principal.email, owner=self._owner, hat=self._book.hat_of(self._run, person_of(principal.email)))


def _two(lock: QuorumLock) -> QuorumLock:
    return QuorumLock(lock.proposal_digest, 2, lock.locked_at)


def _co_approver_by(book: Any, run_name: str, at: datetime) -> bool:
    since = book.co_approver_since(run_name)
    return since is not None and since <= at


def lock_for(book: Any, run_name: str, kit_digest: str, now: datetime, existing: QuorumLock | None = None) -> QuorumLock:
    """The kit's quorum lock: 2 if anyone holds the co-approver hat in this run now, else 1. An existing lock never changes,
    except that a quorum-1 lock made at or after a co-approver's hat was granted is invalid and counts as 2."""
    lock = lock_quorum(kit_digest, co_approver_held=book.co_approver_held(run_name), existing=existing, now=now)
    return _two(lock) if lock.quorum == 1 and _co_approver_by(book, run_name, lock.locked_at) else lock


def window_lock(book: Any, run_name: str, window: WindowLock) -> QuorumLock:
    """What a stored window's lock requires. Its lock is written by the approving person, so a quorum of 1 counts as 2 when
    a co-approver held the hat at or before it was locked (a lock time before the window's own proposal time counts as that
    time), or when an earlier window of this proposal was locked at 2."""
    lock = window.lock
    if lock.quorum == 1 and (_co_approver_by(book, run_name, max(lock.locked_at, window.proposed_at))
                             or book.max_quorum(window.proposal_id) >= 2):
        return _two(lock)
    return lock


@dataclass(frozen=True)
class RunApproval:
    lock: QuorumLock
    mine: ApprovalEnvelope
    approvers: tuple[str, ...]
    applied: Applied | None  # None while the change waits for its second approval


def _branch(call: Callable[..., T], *args: Any) -> T:
    """One read or write of the run's branch record. A failure there is the kit's ApprovalUnavailableError (503)."""
    try:
        return call(*args)
    except ApprovalError:
        raise
    except Exception as e:  # noqa: BLE001  the branch is unreachable or refused the statement
        raise ApprovalUnavailableError("the run's branch record is not reachable; approve again") from e


def _open(window: Any, now: datetime) -> Any:
    """A window proposed later than now is stale (a row written straight onto the branch could hold one open past the
    TTL): no window, so a new one starts."""
    return None if window is not None and window.proposed_at > now else window


def attested(attestor: FraudIdentityAttestor, stored: list[ApprovalEnvelope]) -> list[ApprovalEnvelope]:
    """The stored approvals that are what they say: each one's subject is the one the workspace gives its email. A row
    whose subject is another person's (approver_subject is free text; only approver_email is bound to the writing role)
    never counts."""
    return [e for e in stored if attestor.vouch(e.approver.subject, e.approver.email) == e.approver]


async def approve_in_run(gov: Governance, record: ProposalRecord, identity: Any, *, book: Any, writer: Any,
                         run_name: str, owner: str, now: datetime) -> RunApproval:
    window = _open(_branch(book.lock, record.proposal_id, now), now)
    proposed_at = window.proposed_at if window is not None else now
    try:  # the proposal reads the run's routing on its branch (BranchRouting)
        broker, attestor, proposal = await gov.propose(record, now, writer=identity, proposed_at=proposed_at)
    except ApprovalError:
        raise
    except Exception as e:  # noqa: BLE001  the branch is unreachable: 503, never a raw error
        raise ApprovalUnavailableError("the run's routing is not readable; approve again") from e
    if window is not None and window.lock.proposal_digest != proposal.digest:
        raise ApprovalStaleStateError("the proposal or its routing changed since its first approval")
    mine = await broker.approve(proposal, identity=identity, approved_at=now + _TICK)
    # Only the owner ever opens a legitimate quorum-1 window (a co-approver's hat makes a fresh lock 2). So a quorum of 1
    # never lets anyone else execute alone: a window kept from the owner's failed solo execute, or a quorum-1 lock row a
    # co-approver wrote, needs the owner's approval too.
    owner_here = person_of(mine.approver.email).casefold() == person_of(owner).casefold()
    if window is None:  # this is the first approval: lock the quorum now, and only one window may win
        fresh = _branch(lock_for, book, run_name, proposal.digest, now)
        if fresh.quorum == 1 and (not owner_here or _branch(book.max_quorum, record.proposal_id) >= 2):
            fresh = _two(fresh)  # not the owner, or an earlier window of this proposal needed two: two here too
        _branch(writer.save_lock, record.proposal_id, fresh, proposed_at)
        window = _open(_branch(book.lock, record.proposal_id, now), now)
        if window is None or window.lock.proposal_digest != proposal.digest:
            raise ApprovalStaleStateError("another approval of this proposal started first; approve again")
    lock = _branch(window_lock, book, run_name, window)
    if lock.quorum == 1 and not owner_here:
        lock = _two(lock)
    _branch(writer.record_approval, record.proposal_id, mine)
    stored = attested(attestor, _branch(book.approvals, proposal.digest))
    kept = next((e for e in stored if e.approver == mine.approver), None)
    if kept is None:  # my insert did nothing (another row holds my slot): never a pending approval that was not stored
        raise ApprovalDeniedError("this approval was not stored in the run's record")
    mine = kept
    others = [e for e in stored if e.approver.subject != mine.approver.subject]
    if lock.quorum == 2 and not others:
        return RunApproval(lock, mine, (mine.approver.email,), None)
    counted = [mine] if lock.quorum == 1 else [others[0], mine]

    async def issued(digest: str) -> bool:
        return book.issued(digest)

    result, rec = await broker.execute_quorum(proposal, counted, quorum=lock.quorum, identity=identity, issued=issued,
                                              executed_at=now + 2 * _TICK, lock=lock)
    return RunApproval(lock, mine, tuple(e.approver.email for e in counted), Applied(result=result, record=rec, approval=mine))
