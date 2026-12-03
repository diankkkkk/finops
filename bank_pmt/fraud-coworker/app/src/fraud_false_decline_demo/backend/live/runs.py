"""Per-presenter runs (docs/PER-PRESENTER-RUNS-PLAN.md slice 3): the approval of a run's proposal copy.

The same kit broker, attestor, authorizer and dispatcher as the live approval (governance.py), with run-scoped parts:

- `RunRuleVersionStore`: the branch record is written inside the approval transaction (run_record.RunApprovalState), never
  fraud.rule_version, the UC run record table or fraud_ops.routing_change_audit. Reads go through the run's book (app SP).
- `BranchRouting`: the run's routing, read on its Lakebase branch (ttl 2h) as the app SP (inherited read grant).
- the approval transaction on the run branch runs as the approving person's own Postgres role.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable
from typing import Any

from fins_coworker.runs import parse_run_name

from .approval_state import active_transaction
from .governance import Governance
from .lakebase import ROUTING_COLUMNS, ROUTING_SQL, ApproverLakebase, _row
from .run_quorum import RunCapabilityAuthorizer
from .run_record import RunApprovalExecutor, RunBook, person_of

RUN_SQL = """
SELECT run_id, presenter, lakebase_branch, lakebase_host, lakebase_endpoint,
       CAST(expires_at AS STRING) AS expires_at, expires_at <= current_timestamp() AS ended
FROM fraud_ops.demo_run
WHERE run_id = :run_id AND presenter IS NOT NULL
"""


@dataclasses.dataclass(frozen=True)
class Run:
    run_id: str
    presenter: str
    branch: str
    host: str
    endpoint: str
    expires_at: str
    ended: bool


def run_from_row(row: dict[str, Any]) -> Run:
    return Run(run_id=str(row["run_id"]), presenter=str(row["presenter"]), branch=str(row["lakebase_branch"]),
               host=str(row["lakebase_host"]), endpoint=str(row["lakebase_endpoint"]), expires_at=str(row["expires_at"]),
               ended=str(row.get("ended")).lower() == "true")


class BranchRouting:
    """`ActiveRouting` on a run's branch: one short connection per read, as the app SP (no pool per run)."""

    def __init__(self, host: str, database: str, user: str, credential: Callable[[], str],
                 connect: Callable[..., Any] | None = None):
        if connect is None:
            import psycopg

            connect = psycopg.connect
        self._host, self._database, self._user = host, database, user
        self._credential, self._connect = credential, connect

    def rows(self) -> list[dict[str, Any]]:
        with self._connect(host=self._host, dbname=self._database, user=self._user, password=self._credential(),
                           sslmode="require", prepare_threshold=0) as conn:
            return [_row(list(ROUTING_COLUMNS), v) for v in conn.execute(ROUTING_SQL).fetchall()]


def run_name_of(run: Run) -> str:
    """The run's public name (`run-` and 8 hex), from its branch."""
    return parse_run_name(run.branch)


class RunRuleVersionStore:
    """`RuleVersionStore` for one run, on its branch: reads through the run's book (app SP); the write inside the run's
    approval transaction (RunApprovalState.record_change), never Unity Catalog."""

    def __init__(self, book: RunBook):
        self._book = book

    def applied(self, proposal_digest: str) -> list[dict[str, Any]]:
        return self._book.applied(proposal_digest)

    def audit_rows(self, proposal_digest: str) -> list[dict[str, Any]]:
        return self._book.audit_rows(proposal_digest)

    def write(self, change, approver) -> None:
        record = getattr(active_transaction(), "record_change", None)
        if record is None:
            raise RuntimeError("a run's change is recorded only inside its branch's approval transaction")
        record(change)


class _RefuseAll:
    """The authorizer of a run whose branch names no run: nobody may do anything (fail closed, never a raw error)."""

    async def authorize(self, principal: Any, capability: Any) -> bool:
        return False


def run_governance(base: Governance, run: Run, *, book: RunBook, database: str, app_user: str,
                   app_credential: Callable[[str], str]) -> Governance:
    def executor_for(segments, writer):
        role = person_of(writer.email if writer is not None else "")
        approver = ApproverLakebase(run.host, database, role, run.endpoint, base.user_client)
        return RunApprovalExecutor(lambda: approver.connect(writer), segments)

    # The run's name is read once here, so the authorizer factory Governance.broker calls cannot raise (ADR 0023 item 7).
    try:
        name: str | None = run_name_of(run)
    except Exception:  # noqa: BLE001  a branch that names no run: its approvals are refused by the broker
        name = None

    def authorizer_for(attestor):
        if name is None:
            return _RefuseAll()
        return RunCapabilityAuthorizer(attestor, base.agent_sp, owner=run.presenter, run_name=name, book=book)

    return dataclasses.replace(base, store=RunRuleVersionStore(book),
                               routing=BranchRouting(run.host, database, app_user, lambda: app_credential(run.endpoint)),
                               executor_for=executor_for, authorizer_for=authorizer_for)
