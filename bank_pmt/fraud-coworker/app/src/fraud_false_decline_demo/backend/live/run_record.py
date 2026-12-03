"""The record on the branch (ADR 0023 item 3): a run's approval record in schema `run` on its Lakebase branch.

RunBook reads as the app SP, one short connection per read. RunBookWriter writes the quorum lock and issued envelopes on the
approving person's own role, committed at once, so the app SP can never issue an approval. RunApprovalState and
RunApprovalExecutor are the kit transaction on run.*. Imports only the standard library, the kit, approval_state and governance.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

from fins_coworker import ActingPrincipal, ApprovalEnvelope, ApprovalExecutionRecord, Capability, ToolEffect
from fins_coworker.runs import Hat, QuorumLock

from .approval_state import EXECUTION_COLUMNS, LakebaseApprovalExecutor, LakebaseApprovalState
from .governance import APPROVAL_TTL, RoutingChange


def person_of(email: str | None) -> str:
    """A person as a run knows them: the attested email, stripped. Exactly this string is their Postgres role name on the
    run branch (ADR 0023 item 6); it is compared with the run's owner without case, as the kit does."""
    return (email or "").strip()


def condition_logic(r: Mapping[str, Any]) -> str:
    return json.dumps({k: r[k] for k in ("segment_code", "deciding_source", "decline_threshold", "review_threshold",
                                         "static_rules")}, sort_keys=True)


def _z(t: Any) -> Any:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ") if isinstance(t, datetime) else t


APPROVAL_COLUMNS = ("envelope_digest", "kit_proposal_digest", "proposal_id", "approver_subject", "approver_email",
                    "approved_at", "case_id", "case_version", "tool_name", "effect", "required_capability",
                    "registry_digest", "scope_digest", "schema_version")
AUDIT_COLUMNS = ("rule_version_id", "segment_code", "version_number", "proposal_id", "proposal_digest",
                 "kit_proposal_digest", "approval_envelope_digest", "idempotency_key", "proposer_subject",
                 "approver_subject", "approver_email", "executed_at", "co_approver_subjects", "co_approver_emails")
_AUDIT_SELECT = f"SELECT {', '.join(AUDIT_COLUMNS)}, NULL::timestamptz AS lakebase_committed_at FROM run.routing_change_audit"

HAT_SQL = "SELECT hat FROM run.hat_grant WHERE run_name = %(run)s AND person = %(person)s"
CO_APPROVER_SQL = "SELECT count(*) AS count FROM run.hat_grant WHERE run_name = %(run)s AND hat = 'co_approver'"
CO_APPROVER_SINCE_SQL = ("SELECT min(granted_at) AS since FROM run.hat_grant WHERE run_name = %(run)s "
                         "AND hat = 'co_approver'")
MAX_QUORUM_SQL = "SELECT coalesce(max(quorum), 0) AS quorum FROM run.quorum_lock WHERE proposal_id = %(proposal_id)s"
LOCK_SQL = ("SELECT kit_proposal_digest, quorum, proposed_at, locked_at FROM run.quorum_lock WHERE proposal_id = "
            "%(proposal_id)s AND proposed_at > %(since)s AND proposed_at <= %(now)s ORDER BY proposed_at, kit_proposal_digest LIMIT 1")
APPROVALS_SQL = (f"SELECT {', '.join(APPROVAL_COLUMNS)} FROM run.approval WHERE kit_proposal_digest = %(digest)s "
                 "ORDER BY approved_at, approver_subject")
ISSUED_SQL = "SELECT count(*) AS count FROM run.approval WHERE envelope_digest = %(digest)s"
APPROVER_ISSUED_SQL = ("SELECT count(*) AS count FROM run.approval WHERE approver_subject = %(subject)s "
                       "AND approver_email = %(email)s")
AUDIT_SQL = _AUDIT_SELECT + " ORDER BY executed_at, segment_code"
AUDIT_BY_DIGEST_SQL = _AUDIT_SELECT + " WHERE proposal_digest = %(digest)s ORDER BY segment_code"
AUDIT_FOR_SQL = ("SELECT proposal_id, max(version_number) AS version_number, max(approver_email) AS approver_email, "
                 "max(executed_at) AS executed_at, max(approval_envelope_digest) AS approval_envelope_digest "
                 "FROM run.routing_change_audit WHERE proposal_id = ANY(%(ids)s) GROUP BY proposal_id")
RULE_VERSIONS_SQL = "SELECT rule_version_id FROM run.rule_version WHERE rule_version_id = ANY(%(ids)s)"
EXECUTIONS_BY_KEY_SQL = (f"SELECT {', '.join(EXECUTION_COLUMNS)}, co_approver_subjects FROM run.approval_executions "
                         "WHERE idempotency_key = %(key)s")
LOCK_INSERT_SQL = ("INSERT INTO run.quorum_lock (kit_proposal_digest, proposal_id, quorum, proposed_at, locked_at) VALUES "
                   "(%(kit_proposal_digest)s, %(proposal_id)s, %(quorum)s, %(proposed_at)s, %(locked_at)s) ON CONFLICT DO NOTHING")
APPROVAL_INSERT_SQL = (f"INSERT INTO run.approval ({', '.join(APPROVAL_COLUMNS)}) VALUES "
                       f"({', '.join(f'%({c})s' for c in APPROVAL_COLUMNS)}) ON CONFLICT DO NOTHING")
CLAIM_SQL = ("INSERT INTO run.approval_claims (claim_kind, claim_digest) VALUES ('proposal', %(proposal)s), "
             "('approval', %(approval)s), ('idempotency', %(idempotency)s) ON CONFLICT DO NOTHING")
COMPLETE_SQL = (f"INSERT INTO run.approval_executions ({', '.join(EXECUTION_COLUMNS)}, co_approver_subjects) VALUES "
                f"({', '.join(f'%({c})s' for c in EXECUTION_COLUMNS)}, %(co_approver_subjects)s)")
RULE_VERSION_INSERT_SQL = ("INSERT INTO run.rule_version (rule_version_id, fraud_rule_id, segment_code, version_number, "
                           "condition_logic, proposal_id, approver_email, executed_at) VALUES (%(rule_version_id)s, "
                           "%(fraud_rule_id)s, %(segment_code)s, %(version_number)s, %(condition_logic)s::jsonb, "
                           "%(proposal_id)s, %(approver_email)s, %(executed_at)s)")
AUDIT_INSERT_SQL = (f"INSERT INTO run.routing_change_audit ({', '.join(AUDIT_COLUMNS)}) VALUES "
                    f"({', '.join(f'%({c})s' for c in AUDIT_COLUMNS)})")


@dataclass(frozen=True)
class WindowLock:
    """A proposal's quorum lock and the time of its kit proposal (the second approver rebuilds the same proposal)."""
    proposal_id: str
    lock: QuorumLock
    proposed_at: datetime


def envelope_row(proposal_id: str, env: ApprovalEnvelope) -> dict[str, Any]:
    return {"envelope_digest": env.envelope_digest, "kit_proposal_digest": env.exact_proposal_digest,
            "proposal_id": proposal_id, "approver_subject": env.approver.subject, "approver_email": env.approver.email,
            "approved_at": env.approved_at, "case_id": env.case_id, "case_version": env.case_version,
            "tool_name": env.tool_name, "effect": env.effect.value, "required_capability": env.required_capability.value,
            "registry_digest": env.registry_digest, "scope_digest": env.scope_digest, "schema_version": env.schema_version}


def envelope_from_row(r: Mapping[str, Any]) -> ApprovalEnvelope:
    return ApprovalEnvelope(
        exact_proposal_digest=str(r["kit_proposal_digest"]),
        approver=ActingPrincipal(str(r["approver_subject"]), str(r["approver_email"])), approved_at=r["approved_at"],
        case_id=str(r["case_id"]), case_version=int(r["case_version"]), tool_name=str(r["tool_name"]),
        effect=ToolEffect(r["effect"]), required_capability=Capability(r["required_capability"]),
        registry_digest=str(r["registry_digest"]), scope_digest=str(r["scope_digest"]),
        envelope_digest=str(r["envelope_digest"]), schema_version=str(r["schema_version"]))


def _audit(r: Mapping[str, Any]) -> dict[str, Any]:
    return {**r, "executed_at": _z(r["executed_at"]), "co_approver_subjects": list(r["co_approver_subjects"] or []),
            "co_approver_emails": list(r["co_approver_emails"] or [])}


class RunBook:
    """Reads of one run's branch record as the app SP: one short connection per read."""

    def __init__(self, host: str, database: str, user: str, credential: Callable[[], str],
                 connect: Callable[..., Any] | None = None):
        if connect is None:
            import psycopg

            connect = psycopg.connect
        self._host, self._database, self._user = host, database, user
        self._credential, self._connect = credential, connect

    def _rows(self, sql: str, params: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
        with self._connect(host=self._host, dbname=self._database, user=self._user, password=self._credential(),
                           sslmode="require", prepare_threshold=0) as conn:
            cur = cast(Any, conn).execute(sql, dict(params or {}))
            names = [d.name for d in cur.description]
            return [dict(zip(names, r)) for r in cur.fetchall()]

    def _count(self, sql: str, params: Mapping[str, Any]) -> int:
        rows = self._rows(sql, params)
        return int(next(iter(rows[0].values()))) if rows else 0

    def hat_of(self, run_name: str, person: str) -> Hat | None:
        rows = self._rows(HAT_SQL, {"run": run_name, "person": person})
        return Hat(rows[0]["hat"]) if rows else None

    def co_approver_held(self, run_name: str) -> bool:
        return self._count(CO_APPROVER_SQL, {"run": run_name}) > 0

    def co_approver_since(self, run_name: str) -> datetime | None:
        """When the run's first co-approver hat was granted (the join job's `granted_at`), or None."""
        rows = self._rows(CO_APPROVER_SINCE_SQL, {"run": run_name})
        return rows[0]["since"] if rows else None

    def max_quorum(self, proposal_id: str) -> int:
        """The highest quorum any window of this proposal was locked at, expired ones too (0: never locked)."""
        return self._count(MAX_QUORUM_SQL, {"proposal_id": proposal_id})

    def lock(self, proposal_id: str, now: datetime) -> WindowLock | None:
        """The proposal's open window: proposed within the TTL and not after now. A window proposed later than now (a
        row written straight onto the branch) is stale: the caller starts a new one."""
        rows = self._rows(LOCK_SQL, {"proposal_id": proposal_id, "since": now - APPROVAL_TTL, "now": now})
        if not rows or rows[0]["proposed_at"] > now:
            return None
        r = rows[0]
        return WindowLock(proposal_id, QuorumLock(str(r["kit_proposal_digest"]), int(r["quorum"]), r["locked_at"]),
                          r["proposed_at"])

    def approvals(self, kit_digest: str) -> list[ApprovalEnvelope]:
        return [envelope_from_row(r) for r in self._rows(APPROVALS_SQL, {"digest": kit_digest})]

    def issued(self, envelope_digest: str) -> bool:
        return self._count(ISSUED_SQL, {"digest": envelope_digest}) > 0

    def approver_issued(self, subject: str, email: str) -> bool:
        return self._count(APPROVER_ISSUED_SQL, {"subject": subject, "email": email}) > 0

    def audit_rows(self, proposal_digest: str) -> list[dict[str, Any]]:
        return [_audit(r) for r in self._rows(AUDIT_BY_DIGEST_SQL, {"digest": proposal_digest})]

    def all_audit(self) -> list[dict[str, Any]]:
        return [_audit(r) for r in self._rows(AUDIT_SQL)]

    def applied(self, proposal_digest: str) -> list[dict[str, Any]]:
        keys = ("rule_version_id", "segment_code", "version_number", "proposal_digest", "approver_email")
        return [{k: r[k] for k in keys} for r in self.audit_rows(proposal_digest)]

    def audit_for(self, proposal_ids: Sequence[str]) -> dict[str, dict[str, Any]]:
        if not proposal_ids:
            return {}
        rows = self._rows(AUDIT_FOR_SQL, {"ids": list(proposal_ids)})
        return {str(r["proposal_id"]): {**r, "executed_at": _z(r["executed_at"])} for r in rows}

    def rule_version_ids(self, ids: Sequence[int]) -> set[int]:
        if not ids:
            return set()
        return {int(r["rule_version_id"]) for r in self._rows(RULE_VERSIONS_SQL, {"ids": list(ids)})}

    def executions_by_key(self, key: str) -> list[ApprovalExecutionRecord]:
        return [ApprovalExecutionRecord(**{c: r[c] for c in EXECUTION_COLUMNS},
                                        co_approver_subjects=tuple(r["co_approver_subjects"] or ()))
                for r in self._rows(EXECUTIONS_BY_KEY_SQL, {"key": key})]


class RunBookWriter:
    """The two writes outside the approval transaction, on the approving person's own role, each committed at once."""

    def __init__(self, connect: Callable[[], Any]):
        self._connect = connect

    def _write(self, sql: str, params: Mapping[str, Any]) -> None:
        conn = self._connect()
        try:
            conn.execute(sql, dict(params))
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    def save_lock(self, proposal_id: str, lock: QuorumLock, proposed_at: datetime) -> None:
        self._write(LOCK_INSERT_SQL, {"kit_proposal_digest": lock.proposal_digest, "proposal_id": proposal_id,
                                      "quorum": lock.quorum, "proposed_at": proposed_at, "locked_at": lock.locked_at})

    def record_approval(self, proposal_id: str, env: ApprovalEnvelope) -> None:
        self._write(APPROVAL_INSERT_SQL, envelope_row(proposal_id, env))


class RunApprovalState(LakebaseApprovalState):
    """The kit transaction on the run schema: claims, execution record, rule versions and audit."""

    async def claim_approval(self, exact_proposal_digest: str, approval_digest: str, idempotency_key: str) -> bool:
        cur = self._conn.execute(CLAIM_SQL, {"proposal": exact_proposal_digest, "approval": approval_digest,
                                             "idempotency": idempotency_key})
        return cur.rowcount == 3

    async def complete_approval(self, record: ApprovalExecutionRecord) -> None:
        self._conn.execute(COMPLETE_SQL, {**{c: getattr(record, c) for c in EXECUTION_COLUMNS},
                                          "co_approver_subjects": list(record.co_approver_subjects)})

    def record_change(self, change: RoutingChange) -> None:
        for r in change.rows:
            self._conn.execute(RULE_VERSION_INSERT_SQL, {
                "rule_version_id": r["rule_version_id"], "fraud_rule_id": r["fraud_rule_id"],
                "segment_code": r["segment_code"], "version_number": change.version,
                "condition_logic": condition_logic(r), "proposal_id": change.proposal.proposal_id,
                "approver_email": change.approver.email, "executed_at": change.executed_at})
        for r in change.rows:
            self._conn.execute(AUDIT_INSERT_SQL, {
                "rule_version_id": r["rule_version_id"], "segment_code": r["segment_code"],
                "version_number": change.version, "proposal_id": change.proposal.proposal_id,
                "proposal_digest": change.proposal.proposal_digest, "kit_proposal_digest": change.kit_proposal_digest,
                "approval_envelope_digest": change.approval_envelope_digest, "idempotency_key": change.idempotency_key,
                "proposer_subject": change.proposer_subject, "approver_subject": change.approver.subject,
                "approver_email": change.approver.email, "executed_at": change.executed_at,
                "co_approver_subjects": [a.subject for a in change.co_approvers],
                "co_approver_emails": [a.email for a in change.co_approvers]})


class RunApprovalExecutor(LakebaseApprovalExecutor):
    state_class = RunApprovalState
