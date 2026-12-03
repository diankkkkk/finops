"""ADR 0023 item 3: a run's record on its branch (live/run_record.py). Reads go as the app SP; the two writes outside the
approval transaction go on the approving person's own role; the approval transaction writes the run schema only."""
import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fins_coworker import ActingPrincipal, ApprovalExecutionRecord, OBOIdentity
from fins_coworker.runs import Hat, QuorumLock

from fraud_false_decline_demo.backend.live import run_record as RR
from fraud_false_decline_demo.backend.live import runs as R
from fraud_false_decline_demo.backend.live.approval_state import bound
from fraud_false_decline_demo.backend.live.governance import APPROVAL_TTL

from .fakes import broker_plane, proposal_record

NOW = datetime(2026, 11, 5, 18, 0, tzinfo=UTC)
OWNER = "spencer.cook@databricks.com"


class Cursor:
    def __init__(self, names, rows, rowcount=0):
        self.description = [SimpleNamespace(name=n) for n in names]
        self._rows, self.rowcount = list(rows), rowcount

    def fetchall(self):
        return list(self._rows)


class Conn:
    """A psycopg connection: each statement with its parameters, and canned answers keyed by the exact SQL."""

    def __init__(self, answers=None, rowcount=3):
        self.calls, self.answers, self.rowcount, self.committed, self.closed = [], answers or {}, rowcount, 0, False

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.calls.append((sql, params))
        names, rows = self.answers.get(sql, ([], []))
        return Cursor(names, rows, self.rowcount)

    def commit(self):
        self.committed += 1

    def rollback(self):
        pass

    def close(self):
        self.closed = True


def book(answers=None):
    conn, seen = Conn(answers), {}

    def connect(**kw):
        seen.update(kw)
        return conn

    return RR.RunBook("ep-run.host", "fraud_online", "app-sp", lambda: "app-token", connect=connect), conn, seen


def change():
    rows = [{"rule_version_id": 101002, "fraud_rule_id": 101, "segment_code": "T3MXTRV", "deciding_source": "issuer_inhouse",
             "decline_threshold": 700, "review_threshold": 650, "static_rules": [], "version_number": "2"}]
    return SimpleNamespace(rows=rows, version="2", proposal=SimpleNamespace(proposal_id="prop-1-rabc", proposal_digest="d" * 64),
                           approver=ActingPrincipal("1002", "marc.leprince@databricks.com"),
                           executed_at="2026-11-05T18:00:00.000000Z", kit_proposal_digest="k" * 64,
                           approval_envelope_digest="e" * 64, idempotency_key="i" * 64, proposer_subject="agent-sp",
                           co_approvers=(ActingPrincipal("1001", OWNER),))


def test_the_book_reads_hats_and_locks_on_the_branch_as_the_app_sp():
    b, conn, seen = book({RR.HAT_SQL: (["hat"], [("co_approver",)]), RR.CO_APPROVER_SQL: (["count"], [(1,)]),
                          RR.LOCK_SQL: (["kit_proposal_digest", "quorum", "proposed_at", "locked_at"], [("k" * 64, 2, NOW, NOW)])})
    assert b.hat_of("run-1711f4ac", "marc@x") is Hat.CO_APPROVER and b.co_approver_held("run-1711f4ac")
    later = NOW + timedelta(minutes=1)
    assert b.lock("prop-1", later) == RR.WindowLock("prop-1", QuorumLock("k" * 64, 2, NOW), NOW)
    assert conn.calls[-1][1] == {"proposal_id": "prop-1", "since": later - APPROVAL_TTL, "now": later}
    assert (seen["user"], seen["password"], seen["host"]) == ("app-sp", "app-token", "ep-run.host")


def test_an_issued_envelope_round_trips_through_its_row_exactly():
    p = broker_plane(now=lambda: NOW)
    rec = proposal_record()
    p.ledger.add(rec)
    p.me.user("owner-tok", "1001", OWNER)
    owner = OBOIdentity(OWNER, "owner-tok")

    async def issue():
        broker, _, proposal = await p.governance.propose(rec, NOW, writer=owner)
        return await broker.approve(proposal, identity=owner, approved_at=NOW + timedelta(microseconds=1))

    env = asyncio.run(issue())
    row = RR.envelope_row("prop-1", env)
    assert row["kit_proposal_digest"] == env.exact_proposal_digest and row["effect"] == "consequential"
    assert RR.envelope_from_row(row) == env
    b, _, _ = book({RR.APPROVALS_SQL: (list(RR.APPROVAL_COLUMNS), [tuple(row[c] for c in RR.APPROVAL_COLUMNS)])})
    assert b.approvals(env.exact_proposal_digest) == [env]


def test_the_writer_commits_each_write_on_the_persons_own_connection():
    conn = Conn()
    RR.RunBookWriter(lambda: conn).save_lock("prop-1", QuorumLock("k" * 64, 2, NOW), NOW)
    assert conn.calls == [(RR.LOCK_INSERT_SQL, {"kit_proposal_digest": "k" * 64, "proposal_id": "prop-1", "quorum": 2,
                                                "proposed_at": NOW, "locked_at": NOW})]
    assert conn.committed == 1 and conn.closed
    assert RR.LOCK_INSERT_SQL.endswith("ON CONFLICT DO NOTHING") and RR.APPROVAL_INSERT_SQL.endswith("ON CONFLICT DO NOTHING")


def test_the_run_transaction_writes_the_run_schema_and_nothing_else():
    conn = Conn(rowcount=3)
    state = RR.RunApprovalState(conn, ["T3MXTRV"])
    assert asyncio.run(state.claim_approval("p", "a", "i")) is True
    rec = ApprovalExecutionRecord(exact_proposal_digest="k" * 64, approval_digest="c" * 64, case_id="prop-1",
                                  case_version=1, tool_name="apply_routing_change", idempotency_key="i" * 64,
                                  proposer_subject="agent", approver_subject="1002", executed_at=NOW,
                                  result_digest="r" * 64, co_approver_subjects=("1001",))
    asyncio.run(state.complete_approval(rec))
    state.record_change(change())
    sqls = [s for s, _ in conn.calls]
    assert sqls == [RR.CLAIM_SQL, RR.COMPLETE_SQL, RR.RULE_VERSION_INSERT_SQL, RR.AUDIT_INSERT_SQL]
    assert conn.calls[1][1]["co_approver_subjects"] == ["1001"]
    assert conn.calls[3][1]["co_approver_subjects"] == ["1001"] and conn.calls[3][1]["approver_subject"] == "1002"
    assert conn.calls[3][1]["co_approver_emails"] == [OWNER] and conn.calls[3][1]["approval_envelope_digest"] == "e" * 64
    assert not [s for s in sqls if "approvals." in s or "fraud." in s or "idm_ext." in s]


def test_the_run_store_writes_only_inside_the_branch_transaction_and_reads_the_book():
    b, _, _ = book()
    store = R.RunRuleVersionStore(b)
    with pytest.raises(RuntimeError):
        store.write(change(), None)
    seen = []
    tx = SimpleNamespace(record_change=seen.append)
    c = change()
    with bound(cast(Any, tx)):
        store.write(c, None)
    assert seen == [c] and store.applied("d" * 64) == []


def test_run_governance_points_the_store_and_the_executor_at_the_branch():
    p = broker_plane(now=lambda: NOW)
    run = R.run_from_row({"run_id": "r1", "presenter": OWNER, "lakebase_branch": "projects/p/branches/run-1711f4ac",
                          "lakebase_host": "h", "lakebase_endpoint": "e", "expires_at": "2026-11-05 20:00:00", "ended": "false"})
    b, _, _ = book()
    gov = R.run_governance(p.governance, run, book=b, database="fraud_online", app_user="app-sp", app_credential=lambda e: "t")
    assert isinstance(gov.store, R.RunRuleVersionStore) and R.run_name_of(run) == "run-1711f4ac"
    assert cast(Any, gov.executor_for(["T3MXTRV"], OBOIdentity(OWNER, "tok"))).state_class is RR.RunApprovalState


def test_the_book_reads_a_window_proposed_after_now_as_no_window():
    later = NOW + timedelta(hours=1)
    b, conn, _ = book({RR.LOCK_SQL: (["kit_proposal_digest", "quorum", "proposed_at", "locked_at"], [("k" * 64, 2, later, NOW)])})
    assert b.lock("prop-1", NOW) is None
    assert "proposed_at <= %(now)s" in RR.LOCK_SQL and conn.calls[-1][1] == {"proposal_id": "prop-1",
                                                                             "since": NOW - APPROVAL_TTL, "now": NOW}
