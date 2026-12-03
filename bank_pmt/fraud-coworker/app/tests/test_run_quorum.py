"""ADR 0023 item 7 in the Fraud tile (live/run_quorum.py): a run with a co-approver holding the hat at a change's first
approval needs two people, in either order, on the same exact proposal; the first is kept as pending; a solo run needs one;
the quorum never drops once locked."""
import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from fins_coworker import (
    ActingPrincipal,
    ApprovalDeniedError,
    ApprovalError,
    ApprovalStaleStateError,
    Capability,
    OBOIdentity,
)
from fins_coworker.runs import Hat, QuorumLock

from fraud_false_decline_demo.backend import datasource as D
from fraud_false_decline_demo.backend.live import run_quorum as Q
from fraud_false_decline_demo.backend.live.governance import APPROVAL_TTL
from fraud_false_decline_demo.backend.live.run_record import WindowLock

from .fakes import AGENT_SP, APP_SP, broker_plane, proposal_record

NOW = datetime(2026, 11, 5, 18, 0, tzinfo=UTC)
OWNER, CO, RUN = "spencer.cook@databricks.com", "marc.leprince@databricks.com", "run-1711f4ac"


class Book:
    """RunBook and RunBookWriter in memory. A co-approver's hat was granted at `joined`."""

    def __init__(self, hats=None, joined=NOW - timedelta(hours=1)):
        self.hats, self.locks, self.envelopes, self.joined = dict(hats or {}), [], {}, joined

    def hat_of(self, run_name, person):
        return self.hats.get(person)

    def co_approver_held(self, run_name):
        return Hat.CO_APPROVER in self.hats.values()

    def co_approver_since(self, run_name):
        return self.joined if Hat.CO_APPROVER in self.hats.values() else None

    def lock(self, proposal_id, now):
        valid = [w for w in self.locks if w.proposal_id == proposal_id and now < w.proposed_at + APPROVAL_TTL]
        return min(valid, key=lambda w: w.proposed_at, default=None)

    def max_quorum(self, proposal_id):
        return max((w.lock.quorum for w in self.locks if w.proposal_id == proposal_id), default=0)

    def save_lock(self, proposal_id, lock, proposed_at):
        if not any(w.lock.proposal_digest == lock.proposal_digest for w in self.locks):
            self.locks.append(WindowLock(proposal_id, lock, proposed_at))

    def record_approval(self, proposal_id, env):
        self.envelopes.setdefault((env.exact_proposal_digest, env.approver.subject), env)

    def approvals(self, kit_digest):
        return sorted((e for (d, _), e in self.envelopes.items() if d == kit_digest), key=lambda e: e.approved_at)

    def issued(self, digest):
        return any(e.envelope_digest == digest for e in self.envelopes.values())

    def approver_issued(self, subject, email):
        return any(e.approver.subject == subject and e.approver.email == email for e in self.envelopes.values())


def plane(hats=None, book=None):
    p = broker_plane(now=lambda: NOW)
    rec = proposal_record()
    p.ledger.add(rec)
    p.me.user("owner-tok", "1001", OWNER, groups=())
    p.me.user("co-tok", "1002", CO, groups=())
    book = book or Book(hats)
    gov = replace(p.governance, authorizer_for=lambda a: Q.RunCapabilityAuthorizer(a, AGENT_SP, owner=OWNER, run_name=RUN, book=book))
    return p, gov, rec, book


def approve(gov, rec, book, who, at=NOW):
    token = {OWNER: "owner-tok", CO: "co-tok"}[who]
    return asyncio.run(Q.approve_in_run(gov, rec, OBOIdentity(who, token), book=book, writer=book, run_name=RUN, owner=OWNER,
                                        now=at))


def kit_proposal(gov, rec, at=NOW):
    return asyncio.run(gov.propose(rec, at, proposed_at=at))[2]


def test_a_solo_run_needs_one_approval():
    p, gov, rec, book = plane()
    out = approve(gov, rec, book, OWNER)
    assert out.lock.quorum == 1 and out.applied is not None and out.approvers == (OWNER,)
    assert p.store.writes[0].co_approvers == ()


@pytest.mark.parametrize(("first", "second"), [(OWNER, CO), (CO, OWNER)])
def test_a_co_approver_at_the_first_approval_makes_it_two_people_in_either_order(first, second):
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    pending = approve(gov, rec, book, first)
    assert pending.applied is None and pending.lock.quorum == 2 and pending.approvers == (first,)
    assert p.lakebase.transactions == 0 and p.store.writes == []
    done = approve(gov, rec, book, second, NOW + timedelta(minutes=2))
    [change] = p.store.writes
    assert done.applied is not None and change.approver.email == second and [a.email for a in change.co_approvers] == [first]
    assert change.approval_envelope_digest == done.applied.record.approval_digest


def test_the_same_person_twice_stays_pending():
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    approve(gov, rec, book, OWNER)
    again = approve(gov, rec, book, OWNER, NOW + timedelta(minutes=1))
    assert again.applied is None and p.lakebase.transactions == 0 and len(book.envelopes) == 1


def test_a_locked_quorum_of_two_never_drops_to_one():
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    approve(gov, rec, book, OWNER)
    book.co_approver_held = lambda run_name: False  # the hat store now reads no co-approver
    assert approve(gov, rec, book, OWNER, NOW + timedelta(minutes=1)).applied is None and p.store.writes == []


def test_an_expired_window_starts_a_new_one_that_still_needs_two():
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    approve(gov, rec, book, OWNER)
    late = approve(gov, rec, book, CO, NOW + APPROVAL_TTL + timedelta(minutes=1))
    assert late.applied is None and late.lock.quorum == 2 and len(book.locks) == 2 and p.store.writes == []


def test_a_new_window_still_needs_two_when_the_hat_store_reads_no_co_approver():
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    approve(gov, rec, book, OWNER)
    book.co_approver_held = lambda run_name: False
    book.co_approver_since = lambda run_name: None  # no hat read at all: the earlier window's quorum still holds
    late = approve(gov, rec, book, OWNER, NOW + APPROVAL_TTL + timedelta(minutes=1))
    assert late.applied is None and late.lock.quorum == 2 and [w.lock.quorum for w in book.locks] == [2, 2]
    assert p.store.writes == []


def test_a_viewer_cannot_approve_and_locks_nothing():
    p, gov, rec, book = plane({CO: Hat.VIEWER})
    with pytest.raises(ApprovalDeniedError):
        approve(gov, rec, book, CO)
    assert book.locks == [] and book.envelopes == {}


def test_a_window_for_another_proposal_digest_is_refused_as_changed():
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    book.locks.append(WindowLock(rec.proposal_id, QuorumLock("x" * 64, 1, NOW), NOW))
    with pytest.raises(ApprovalStaleStateError):
        approve(gov, rec, book, OWNER)
    assert book.envelopes == {}


def test_two_first_approvals_racing_leave_one_window():
    class Racing(Book):
        def save_lock(self, proposal_id, lock, proposed_at):
            self.locks.append(WindowLock(proposal_id, QuorumLock("y" * 64, 2, NOW), NOW - timedelta(seconds=1)))
            super().save_lock(proposal_id, lock, proposed_at)

    p, gov, rec, book = plane(book=Racing({CO: Hat.CO_APPROVER}))
    with pytest.raises(ApprovalStaleStateError):
        approve(gov, rec, book, OWNER)
    assert book.envelopes == {}


def test_who_may_approve_and_the_pending_state_shown():
    assert Q.may_approve(" Spencer.Cook@databricks.com ", owner=OWNER, hat=None)
    assert Q.may_approve(CO, owner=OWNER, hat=Hat.CO_APPROVER) and not Q.may_approve(CO, owner=OWNER, hat=Hat.AUDITOR)
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    approve(gov, rec, book, OWNER)
    q = D.quorum_out(book, rec.proposal_id, NOW + timedelta(minutes=1))
    assert q == D.QuorumOut(needed=2, approved_by=[OWNER], expires_at="2026-11-05T18:05:00Z")
    assert D.quorum_out(Book(), rec.proposal_id, NOW) is None


# --- carried from the Task 2, 5 and 6 reviews ---


@pytest.mark.parametrize(("forger", "victim"), [(CO, "1001"), (OWNER, "1002")])
def test_a_forged_row_under_another_persons_subject_never_counts(forger, victim):
    # run.approval binds approver_email to the writing role, but approver_subject is free text. A row with the other
    # person's subject, the forger's own email and a digest the kit itself would accept is not that person's approval.
    from fins_coworker.approvals import _approval_content, _digest

    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    approve(gov, rec, book, forger)
    [mine] = book.envelopes.values()
    as_victim = ActingPrincipal(victim, forger)
    forged = replace(mine, approver=as_victim,
                     envelope_digest=_digest(_approval_content(kit_proposal(gov, rec), as_victim, mine.approved_at)))
    book.envelopes[(forged.exact_proposal_digest, victim)] = forged
    again = approve(gov, rec, book, forger, NOW + timedelta(minutes=1))
    assert again.applied is None and again.approvers == (forger,)
    assert p.store.writes == [] and p.lakebase.transactions == 0


def test_the_run_authorizer_takes_an_absent_approver_only_on_the_workspaces_word():
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    approve(gov, rec, book, OWNER)
    [owner_env] = book.envelopes.values()
    book.envelopes[(owner_env.exact_proposal_digest, "1001-forged")] = replace(owner_env, approver=ActingPrincipal("1001", CO))
    _, attestor = gov.broker(rec)
    attestor.attest_identity(OBOIdentity(CO, "co-tok"))  # marc is on this request; spencer is not
    auth = Q.RunCapabilityAuthorizer(attestor, AGENT_SP, owner=OWNER, run_name=RUN, book=book)

    def may(subject, email):
        return asyncio.run(auth.authorize(ActingPrincipal(subject, email), Capability.APPROVE))

    assert may("1001", OWNER) and may("1002", CO)  # the absent owner (issued, vouched) and marc on this request
    assert not may("1001", CO)  # an issued row in marc's name under spencer's subject: the workspace says 1001 is spencer
    assert not may("1003", OWNER)  # spencer under a subject nobody issued


def test_an_absent_approver_counts_only_on_the_workspaces_word():
    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    approve(gov, rec, book, OWNER)
    p.me.by_token.pop("owner-tok")  # the workspace no longer knows user 1001
    assert approve(gov, rec, book, CO, NOW + timedelta(minutes=1)).applied is None and p.store.writes == []


@pytest.mark.parametrize(("locked_at", "joined", "executes"), [
    (NOW, NOW - timedelta(minutes=1), False),                      # the co-approver joined before the lock: it needs two
    (NOW - timedelta(minutes=30), NOW - timedelta(minutes=1), False),  # a lock time put before its own window counts as the window
    (NOW, NOW + timedelta(minutes=1), True),                       # joined after the lock: the lock stands (the kit's rule)
])
def test_a_quorum_one_lock_made_after_a_co_approver_joined_counts_as_two(locked_at, joined, executes):
    p, gov, rec, book = plane(book=Book({CO: Hat.CO_APPROVER}, joined=joined))
    book.locks.append(WindowLock(rec.proposal_id, QuorumLock(kit_proposal(gov, rec).digest, 1, locked_at), NOW))
    out = approve(gov, rec, book, OWNER, NOW + timedelta(minutes=2))
    assert (out.applied is not None) is executes and out.lock.quorum == (1 if executes else 2)
    assert len(p.store.writes) == (1 if executes else 0)
    if not executes:
        q = D.quorum_out(book, rec.proposal_id, NOW + timedelta(minutes=3), run_name=RUN)
        assert q is not None and q.needed == 2


def test_the_run_authorizer_factory_cannot_raise_and_a_failing_branch_is_an_approval_error():
    class Down(Book):
        def hat_of(self, run_name, person):
            raise ConnectionError("run branch unreachable")

    class Gone(Book):
        def lock(self, proposal_id, now):
            raise ConnectionError("run branch unreachable")

    Q.RunCapabilityAuthorizer(None, AGENT_SP, owner=OWNER, run_name=RUN, book=None)  # it only keeps its arguments
    p, gov, rec, book = plane(book=Down())
    with pytest.raises(ApprovalDeniedError):
        approve(gov, rec, book, OWNER)
    p, gov, rec, book = plane(book=Gone())
    with pytest.raises(ApprovalError) as e:
        approve(gov, rec, book, OWNER)
    assert type(e.value).__name__ == "ApprovalUnavailableError" and book.envelopes == {}


def test_a_run_governance_authorizer_never_raises_even_for_a_branch_that_names_no_run():
    from fraud_false_decline_demo.backend.live import runs as R

    p, _, rec, book = plane({CO: Hat.CO_APPROVER})
    for branch, refused in (("projects/p/branches/run-1711f4ac", False), ("projects/p/branches/not-a-run", True)):
        run = R.Run("r1", OWNER, branch, "ep-run.host", "e", "x", False)
        gov = replace(R.run_governance(p.governance, run, book=book, database="fraud_online", app_user=APP_SP,
                                       app_credential=lambda endpoint: "tok"), routing=p.lakebase, store=p.store)
        gov.broker(rec)  # builds its authorizer: never raises
        if refused:
            with pytest.raises(ApprovalDeniedError):  # the broker refuses, as an ApprovalError the routes map
                approve(gov, rec, book, OWNER)
        else:
            assert approve(gov, rec, book, OWNER).applied is None  # the co-approver's hat makes it two


def test_the_run_writer_opens_the_approving_persons_own_role(monkeypatch):
    import psycopg

    from fraud_false_decline_demo.backend.live import warehouse as warehouse_mod
    from fraud_false_decline_demo.backend.live.runs import Run

    from .test_datasource import StartupPlane

    startup_plane, tokens, seen = StartupPlane(), [], []
    startup_plane.install(monkeypatch)
    factory = startup_plane.user_client_factory

    def user_client_factory(*, host, token, auth_type):
        tokens.append(token)
        return factory(host=host, token=token, auth_type=auth_type)

    monkeypatch.setattr(warehouse_mod, "_workspace_client", user_client_factory)

    class Conn:
        def execute(self, sql, params):
            seen.append(("sql", sql))

        def commit(self):
            seen.append(("commit",))

        def rollback(self):
            pass

        def close(self):
            pass

    def connect(**kw):
        seen.append(("connect", kw))
        return Conn()

    monkeypatch.setattr(psycopg, "connect", connect)
    ds = D.LiveDataSource.from_env()
    run = Run("r1", OWNER, "projects/p/branches/run-1711f4ac", "ep-run.host", "projects/p/branches/run-1711f4ac/endpoints/e", "x", False)
    writer_for = ds._run_writer_for
    assert writer_for is not None
    writer_for(run, OBOIdentity(f" {CO} ", "co-tok")).save_lock("prop-1", QuorumLock("k" * 64, 2, NOW), NOW)
    [(_, kw)] = [s for s in seen if s[0] == "connect"]
    assert kw["user"] == CO and kw["user"] != APP_SP and kw["host"] == "ep-run.host" and tokens[-1] == "co-tok"
    assert any("run.quorum_lock" in s[1] for s in seen if s[0] == "sql") and ("commit",) in seen
    seen.clear()
    with pytest.raises(ApprovalDeniedError):  # no person, no connection: never the app SP
        writer_for(run, None).save_lock("prop-1", QuorumLock("k" * 64, 2, NOW), NOW)
    assert seen == []
    bound = ds.bind(OBOIdentity(OWNER, "owner-tok"))
    assert bound._run_writer_for is ds._run_writer_for


# --- fix round 1 (Task 8 review) ---


def test_a_quorum_one_window_from_a_failed_solo_execute_needs_the_owner_too():
    # The owner's solo approval locks 1 and its execute fails (503): the window and the owner's row stay. A co-approver who
    # joins inside the window and approves executes only with the owner counted, never alone.
    p, gov, rec, book = plane()

    def down(digest):
        raise ConnectionError("run branch unreachable")

    book.issued = down  # the execute fails before anything is written
    with pytest.raises(ApprovalError):
        approve(gov, rec, book, OWNER)
    del book.issued
    assert [w.lock.quorum for w in book.locks] == [1] and len(book.envelopes) == 1 and p.store.writes == []
    book.hats[CO], book.joined = Hat.CO_APPROVER, NOW + timedelta(minutes=1)
    done = approve(gov, rec, book, CO, NOW + timedelta(minutes=2))
    [change] = p.store.writes
    assert done.applied is not None and done.lock.quorum == 2 and done.approvers == (OWNER, CO)
    assert change.approver.email == CO and [a.email for a in change.co_approvers] == [OWNER]


@pytest.mark.parametrize("proposed_before_grant", [timedelta(minutes=1), timedelta(seconds=1)])
def test_a_forged_quorum_one_lock_never_lets_a_co_approver_execute_alone(proposed_before_grant):
    # A co-approver inserts a quorum-1 run.quorum_lock row with proposed_at just before their own grant.
    grant = NOW + proposed_before_grant
    p, gov, rec, book = plane(book=Book({CO: Hat.CO_APPROVER}, joined=grant))
    book.locks.append(WindowLock(rec.proposal_id, QuorumLock(kit_proposal(gov, rec).digest, 1, NOW), NOW))
    for minutes in (2, 3):
        out = approve(gov, rec, book, CO, NOW + timedelta(minutes=minutes))
        assert out.applied is None and out.lock.quorum == 2 and out.approvers == (CO,)
    assert p.store.writes == [] and p.lakebase.transactions == 0


def test_my_approval_held_out_by_a_forged_row_is_refused_not_pending():
    # A forged row holds my (proposal, subject) slot, so my insert does nothing: refused, never a pending approval whose
    # approval_id was never stored.
    from fins_coworker.approvals import _approval_content, _digest

    p, gov, rec, book = plane({CO: Hat.CO_APPROVER})
    proposal = kit_proposal(gov, rec)
    book.locks.append(WindowLock(rec.proposal_id, QuorumLock(proposal.digest, 2, NOW), NOW))  # marc's own window row
    as_owner = ActingPrincipal("1001", CO)  # marc's row under spencer's subject, with a digest the kit would accept
    approve(gov, rec, book, CO)
    [co_env] = book.envelopes.values()
    book.envelopes = {(proposal.digest, "1001"): replace(
        co_env, approver=as_owner, envelope_digest=_digest(_approval_content(proposal, as_owner, co_env.approved_at)))}
    with pytest.raises(ApprovalDeniedError):
        approve(gov, rec, book, OWNER, NOW + timedelta(minutes=1))
    assert p.store.writes == [] and list(book.envelopes) == [(proposal.digest, "1001")]


def test_an_unreachable_run_routing_is_unavailable_not_a_raw_error():
    class Down:
        def rows(self):
            raise ConnectionError("run branch unreachable")

    p, gov, rec, book = plane()
    with pytest.raises(ApprovalError) as e:
        approve(replace(gov, routing=Down()), rec, book, OWNER)
    assert type(e.value).__name__ == "ApprovalUnavailableError" and book.envelopes == {} and book.locks == []


def test_a_window_proposed_after_now_is_stale_and_a_new_one_starts():
    # A row written straight onto the branch with proposed_at in the future held the window (every approval then failed
    # as predating its proposal) and would keep it open past the TTL. It is stale: a new window starts at now.
    p, gov, rec, book = plane()
    later = NOW + timedelta(hours=1)
    book.locks.append(WindowLock(rec.proposal_id, QuorumLock(kit_proposal(gov, rec, later).digest, 1, later), later))
    out = approve(gov, rec, book, OWNER)
    assert out.applied is not None and out.lock.quorum == 1 and out.approvers == (OWNER,)
    assert sorted(w.proposed_at for w in book.locks) == [NOW, later]
