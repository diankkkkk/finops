"""The kit's durable approval transaction on Lakebase `fraud_online`, as the approver (FR-10, FR-11, V1).

One `transact` call is one Postgres transaction, and the broker runs its whole consume step inside it:
`case_head` locks the proposal's active routing rows, `claim_approval` reserves the three replay
identities, the dispatcher upserts the new routing rows, and `complete_approval` records the execution.
They commit together or not at all (the Disputes `case_state_adapter` shape).

`case_version` is the current max `version_number` across the proposal's segments, so an approval
drafted at version N is stale once any of those segments moves.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Generator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any, Protocol, TypeVar

from fins_coworker import ApprovalExecutionRecord
from fins_coworker.state import CaseHead, StateConflictError

from .timing import elapsed

T = TypeVar("T")

ROUTING_COLUMNS = ("segment_code", "deciding_source", "decline_threshold", "review_threshold", "static_rules",
                   "fraud_rule_id", "rule_version_id", "version_number", "updated_at")


class RoutingTransaction(Protocol):
    """What the dispatcher needs from the open approval transaction, beyond the kit's three methods."""

    def active_rows(self) -> list[dict[str, Any]]: ...

    def upsert_active(self, rows: Sequence[dict[str, Any]]) -> None: ...


_ACTIVE: ContextVar[RoutingTransaction | None] = ContextVar("fraud_approval_transaction", default=None)


@contextmanager
def bound(transaction: RoutingTransaction) -> Generator[None, None, None]:
    """Expose the open transaction to the dispatcher for the duration of one consume step."""
    token = _ACTIVE.set(transaction)
    try:
        yield
    finally:
        _ACTIVE.reset(token)


_SUBJECT: ContextVar[str] = ContextVar("fraud_approval_subject", default="")


@contextmanager
def approval_subject(subject: str) -> Generator[None, None, None]:
    """Name the proposal an approval transaction is for, so its timing line carries it. The approve call site sets it around
    the broker call: the kit calls `transact` with the consume step only, so the executor cannot see the proposal itself."""
    token = _SUBJECT.set(subject)
    try:
        yield
    finally:
        _SUBJECT.reset(token)


def active_transaction() -> RoutingTransaction:
    tx = _ACTIVE.get()
    if tx is None:
        raise RuntimeError("routing writes run only inside the broker's approval transaction")
    return tx


def case_version(rows: Sequence[dict[str, Any]]) -> int:
    return max(int(r["version_number"]) for r in rows)


_LOCK_SQL = """
SELECT segment_code, deciding_source, decline_threshold, review_threshold, static_rules,
       fraud_rule_id, rule_version_id, version_number, updated_at
FROM routing.segment_routing_active
WHERE segment_code = ANY(%(segments)s)
ORDER BY segment_code
FOR UPDATE
"""

_CLAIM_SQL = """
INSERT INTO approvals.coworker_approval_claims (claim_kind, claim_digest)
VALUES ('proposal', %(proposal)s), ('approval', %(approval)s), ('idempotency', %(idempotency)s)
ON CONFLICT DO NOTHING
"""

_COMPLETE_SQL = """
INSERT INTO approvals.coworker_approval_executions
  (exact_proposal_digest, approval_digest, case_id, case_version, tool_name, idempotency_key,
   proposer_subject, approver_subject, executed_at, result_digest)
VALUES (%(exact_proposal_digest)s, %(approval_digest)s, %(case_id)s, %(case_version)s, %(tool_name)s,
        %(idempotency_key)s, %(proposer_subject)s, %(approver_subject)s, %(executed_at)s, %(result_digest)s)
"""

# The reconstruction read (V5). It runs on the approvers role: the app SP holds no grant on `approvals`.
EXECUTION_COLUMNS = ("exact_proposal_digest", "approval_digest", "case_id", "case_version", "tool_name",
                     "idempotency_key", "proposer_subject", "approver_subject", "executed_at", "result_digest")
_EXECUTIONS_SQL = f"""
SELECT {", ".join(EXECUTION_COLUMNS)}
FROM approvals.coworker_approval_executions
WHERE exact_proposal_digest = %(exact_proposal_digest)s
"""


_EXECUTIONS_BY_KEY_SQL = f"""
SELECT {", ".join(EXECUTION_COLUMNS)}
FROM approvals.coworker_approval_executions
WHERE idempotency_key = %(idempotency_key)s
"""


def read_executions_by_key(conn: Any, idempotency_key: str) -> list[ApprovalExecutionRecord]:
    """The kit execution record(s) on one idempotency key (the audit's), for reconstruction (CS-7). On a first
    attempt that is the one execution; after a Lakebase recovery it is the committed retry (live/reconstruction)."""
    cur = conn.execute(_EXECUTIONS_BY_KEY_SQL, {"idempotency_key": idempotency_key})
    return [ApprovalExecutionRecord(**dict(zip(EXECUTION_COLUMNS, row, strict=True))) for row in cur.fetchall()]


def read_executions(conn: Any, exact_proposal_digest: str) -> list[ApprovalExecutionRecord]:
    """The kit execution records for one exact proposal digest, on an open psycopg connection."""
    cur = conn.execute(_EXECUTIONS_SQL, {"exact_proposal_digest": exact_proposal_digest})
    return [ApprovalExecutionRecord(**dict(zip(EXECUTION_COLUMNS, row, strict=True))) for row in cur.fetchall()]


_UPSERT_SQL = """
INSERT INTO routing.segment_routing_active
  (segment_code, deciding_source, decline_threshold, review_threshold, static_rules,
   fraud_rule_id, rule_version_id, version_number, updated_at)
VALUES (%(segment_code)s, %(deciding_source)s, %(decline_threshold)s, %(review_threshold)s, %(static_rules)s::jsonb,
        %(fraud_rule_id)s, %(rule_version_id)s, %(version_number)s, %(updated_at)s)
ON CONFLICT (segment_code) DO UPDATE SET
  deciding_source = EXCLUDED.deciding_source, decline_threshold = EXCLUDED.decline_threshold,
  review_threshold = EXCLUDED.review_threshold, static_rules = EXCLUDED.static_rules,
  fraud_rule_id = EXCLUDED.fraud_rule_id, rule_version_id = EXCLUDED.rule_version_id,
  version_number = EXCLUDED.version_number, updated_at = EXCLUDED.updated_at
"""


class LakebaseApprovalState:
    """`ApprovalStateTransaction` plus `RoutingTransaction` over one open psycopg 3 connection.

    Unverified until Phase B: runs against Lakebase only there; AC-14 drives the broker on a fake.
    """

    def __init__(self, connection: Any, segment_codes: Sequence[str]):
        self._conn, self._segments = connection, list(segment_codes)
        self._rows: list[dict[str, Any]] | None = None

    async def case_head(self, case_id: str) -> CaseHead:
        cur = self._conn.execute(_LOCK_SQL, {"segments": self._segments})
        names = [d.name for d in cur.description]
        rows = [dict(zip(names, r)) for r in cur.fetchall()]
        if sorted(r["segment_code"] for r in rows) != sorted(self._segments):
            raise StateConflictError(f"{case_id}: active routing rows do not cover the proposal's segments")
        for r in rows:
            r["updated_at"] = r["updated_at"].isoformat() if r["updated_at"] is not None else None
        self._rows = rows
        return CaseHead(case_version=case_version(rows))

    async def claim_approval(self, exact_proposal_digest: str, approval_digest: str, idempotency_key: str) -> bool:
        cur = self._conn.execute(_CLAIM_SQL, {"proposal": exact_proposal_digest, "approval": approval_digest,
                                              "idempotency": idempotency_key})
        return cur.rowcount == 3

    async def complete_approval(self, record: ApprovalExecutionRecord) -> None:
        self._conn.execute(_COMPLETE_SQL, {
            "exact_proposal_digest": record.exact_proposal_digest, "approval_digest": record.approval_digest,
            "case_id": record.case_id, "case_version": record.case_version, "tool_name": record.tool_name,
            "idempotency_key": record.idempotency_key, "proposer_subject": record.proposer_subject,
            "approver_subject": record.approver_subject, "executed_at": record.executed_at,
            "result_digest": record.result_digest,
        })

    def active_rows(self) -> list[dict[str, Any]]:
        if self._rows is None:
            raise RuntimeError("case_head must lock the active rows before dispatch")
        return [dict(r) for r in self._rows]

    def upsert_active(self, rows: Sequence[dict[str, Any]]) -> None:
        for r in rows:
            self._conn.execute(_UPSERT_SQL, {**{k: r[k] for k in ROUTING_COLUMNS}, "static_rules": json.dumps(r["static_rules"])})


class LakebaseApprovalExecutor:
    """`TransactionExecutor`: a fresh connection per approval, committed only if the broker's consume step
    returns. `connect` opens it as the approver (`ApproverLakebase.connect`, bound to the approver's identity),
    and only when the broker reaches its consume step: a refused call never opens a connection (P11)."""

    state_class = LakebaseApprovalState  # a run's executor swaps in its own state (live/run_record.py)

    def __init__(self, connect: Callable[[], Any], segment_codes: Sequence[str]):
        self._connect, self._segments = connect, list(segment_codes)

    async def transact(self, operation: Callable[[Any], Awaitable[T]]) -> T:
        # Named for what it times: the kit runs every approval transaction through here (approve, run approve, run join).
        with elapsed("Lakebase approval transaction", _SUBJECT.get()):
            conn = self._connect()
            try:
                state = self.state_class(conn, self._segments)
                with bound(state):
                    try:
                        result = await operation(state)
                    except BaseException:
                        conn.rollback()
                        raise
                conn.commit()
                return result
            finally:
                conn.close()
