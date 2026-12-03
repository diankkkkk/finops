"""The broker's UC side: `fraud_ops.routing_proposal` (the ledger the attestor and the dispatcher read, as the app
service principal) and the store the dispatcher writes (FR-11 steps 2 and 3): `fraud.rule_version` as the
approver, on their own OBO token (parent note 7), and `fraud_ops.routing_change_audit` as the app SP.
Parameterized SQL only; the catalog comes from the statement context.

Unverified until Phase B: `table_changes` on `fraud_ops.routing_proposal` needs Change Data Feed on from the
table's first version (P10), and `'superseded'` is not in the gate 1 `rule_version_status` value list.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from fins_coworker import OBOIdentity

from .governance import ProposalRecord, RoutingChange
from ..t7safe import group_long_runs
from .warehouse import Session

_PROPOSAL_SQL = """
SELECT proposal_id, proposal_digest, proposed_by, segment_codes, current_rows, proposed_rows, evidence_refs, replay, run_id
FROM fraud_ops.routing_proposal
WHERE proposal_id = :proposal_id
"""

# P10: the row's insert commit from the change feed, then that commit's author from the Delta log. The feed is read
# from the row's own created_at (less a margin), never from version 0: Delta keeps change-feed files 168 h, so a start
# at version 0 fails once the table is a week old (it did on 2026-11-09, and every attestation failed with it).
_COMMIT_START_SQL = """
SELECT CAST(created_at - INTERVAL 10 MINUTES AS STRING) AS start
FROM fraud_ops.routing_proposal
WHERE proposal_id = :proposal_id
"""

_COMMIT_VERSION_SQL = """
SELECT _commit_version FROM table_changes('fraud_ops.routing_proposal', CAST(:start AS TIMESTAMP))
WHERE proposal_id = :proposal_id AND _change_type = 'insert'
"""

_HISTORY_SQL = "DESCRIBE HISTORY fraud_ops.routing_proposal"

_APPLIED_SQL = """
SELECT rule_version_id, segment_code, version_number, proposal_digest, approver_email
FROM fraud_ops.routing_change_audit
WHERE proposal_digest = :proposal_digest
"""

# One MERGE: insert version N+1 for each segment and supersede that segment's previous active row. A
# retry is a no-op: the new ids already exist and the previous rows are no longer active.
# Every audit column of one change, for reconstruction (V5), read as the app SP like `_APPLIED_SQL`.
_CHANGE_AUDIT_SQL = """
SELECT rule_version_id, segment_code, version_number, proposal_id, proposal_digest, kit_proposal_digest,
       approval_envelope_digest, idempotency_key, proposer_subject, approver_subject, approver_email,
       executed_at, lakebase_committed_at
FROM fraud_ops.routing_change_audit
WHERE proposal_digest = :proposal_digest
"""

_RULE_VERSION_MERGE_SQL = """
MERGE INTO fraud.rule_version t
USING (
  SELECT inline(from_json(:rows_json, 'ARRAY<STRUCT<rule_version_id: BIGINT, fraud_rule_id: BIGINT,
    condition_logic: STRING, risk_score_threshold: DOUBLE, is_new: BOOLEAN>>'))
) s
ON t.rule_version_id = s.rule_version_id
WHEN MATCHED AND NOT s.is_new AND t.rule_version_status = 'active' THEN UPDATE SET
  t.rule_version_status = 'superseded',
  t.deactivation_timestamp = CAST(:executed_at AS TIMESTAMP),
  t.updated_timestamp = CAST(:executed_at AS TIMESTAMP),
  t.last_modified_by = :approver_email
WHEN NOT MATCHED AND s.is_new THEN INSERT (
  rule_version_id, fraud_rule_id, version_number, condition_logic, risk_score_threshold, threshold_unit,
  rule_version_status, is_fallback_rule, rule_source, activation_timestamp, approved_by, approved_timestamp,
  created_timestamp, updated_timestamp, last_modified_by
) VALUES (
  s.rule_version_id, s.fraud_rule_id, :version_number, s.condition_logic, CAST(s.risk_score_threshold AS DECIMAL(18,2)),
  'points', 'active', false, 'internal', CAST(:executed_at AS TIMESTAMP), :approver_email,
  CAST(:executed_at AS TIMESTAMP), CAST(:executed_at AS TIMESTAMP), CAST(:executed_at AS TIMESTAMP), :approver_email
)
"""

_AUDIT_INSERT_SQL = """
INSERT INTO fraud_ops.routing_change_audit (
  rule_version_id, segment_code, version_number, proposal_id, proposal_digest, kit_proposal_digest,
  approval_envelope_digest, idempotency_key, proposer_subject, approver_subject, approver_email,
  executed_at, lakebase_committed_at, run_id
)
SELECT r.rule_version_id, r.segment_code, :version_number, :proposal_id, :proposal_digest, :kit_proposal_digest,
       :approval_envelope_digest, :idempotency_key, :proposer_subject, :approver_subject, :approver_email,
       CAST(:executed_at AS TIMESTAMP), CAST(NULL AS TIMESTAMP), CAST(NULL AS STRING)  -- run_id: live routing, not a run
FROM (SELECT inline(from_json(:rows_json, 'ARRAY<STRUCT<rule_version_id: BIGINT, segment_code: STRING>>'))) r
"""


def _json(v: Any) -> Any:
    return json.loads(v) if isinstance(v, str) else v


class UcProposalLedger:
    def __init__(self, app: Session):
        self._app = app

    def get(self, proposal_id: str) -> ProposalRecord | None:
        rows = self._app.query("ledger_proposal", _PROPOSAL_SQL, proposal_id=proposal_id)
        if len(rows) != 1:
            return None
        r = rows[0]
        return ProposalRecord(proposal_id=r["proposal_id"], proposal_digest=r["proposal_digest"], proposed_by=r["proposed_by"],
                              segment_codes=tuple(_json(r["segment_codes"])), current_rows=_json(r["current_rows"]),
                              proposed_rows=_json(r["proposed_rows"]), evidence_refs=tuple(_json(r["evidence_refs"])),
                              replay=_json(r["replay"]) if r.get("replay") is not None else None,
                              run_id=r.get("run_id"))

    def commit_author(self, proposal_id: str) -> str | None:
        """None unless exactly one insert commit holds the row and the Delta log names its author. No row, or no
        created_at, means no start for the change feed, so no author (fail closed, never a version-0 read)."""
        starts = self._app.query("ledger_commit_start", _COMMIT_START_SQL, proposal_id=proposal_id)
        if len(starts) != 1 or not starts[0].get("start"):
            return None
        versions = self._app.query("ledger_commit_version", _COMMIT_VERSION_SQL, proposal_id=proposal_id,
                                   start=starts[0]["start"])
        if len(versions) != 1:
            return None
        version = int(versions[0]["_commit_version"])
        authors = [h["userName"] for h in self._app.query("ledger_history", _HISTORY_SQL) if int(h["version"]) == version]
        return authors[0] if len(authors) == 1 else None


class UcRuleVersionStore:
    """`as_user` opens the approver's OBO session (`Warehouse.as_user`); it refuses a missing token."""

    def __init__(self, app: Session, as_user: Callable[[OBOIdentity], Session]):
        self._app, self._as_user = app, as_user

    def applied(self, proposal_digest: str) -> list[dict[str, Any]]:
        return self._app.query("audit_applied", _APPLIED_SQL, proposal_digest=proposal_digest)

    def audit_rows(self, proposal_digest: str) -> list[dict[str, Any]]:
        return self._app.query("audit_change", _CHANGE_AUDIT_SQL, proposal_digest=proposal_digest)

    def write(self, change: RoutingChange, approver: OBOIdentity) -> None:
        new = [{"rule_version_id": r["rule_version_id"], "fraud_rule_id": r["fraud_rule_id"],
                "condition_logic": json.dumps({k: r[k] for k in ("segment_code", "deciding_source", "decline_threshold",
                                                                  "review_threshold", "static_rules")}, sort_keys=True),
                "risk_score_threshold": r["decline_threshold"], "is_new": True} for r in change.rows]
        old = [{"rule_version_id": rid, "fraud_rule_id": None, "condition_logic": None, "risk_score_threshold": None,
                "is_new": False} for rid in change.superseded_rule_version_ids]
        session = self._as_user(approver)
        session.query("rule_version_merge", _RULE_VERSION_MERGE_SQL, rows_json=json.dumps(new + old),
                      version_number=change.version, executed_at=change.executed_at, approver_email=change.approver.email)
        # The audit is written on the same OBO session: the approvers group holds MODIFY on it, the app SP does not.
        session.query(
            "audit_insert", _AUDIT_INSERT_SQL,
            rows_json=json.dumps([{"rule_version_id": r["rule_version_id"], "segment_code": r["segment_code"]} for r in change.rows]),
            version_number=change.version, proposal_id=change.proposal.proposal_id,
            proposal_digest=change.proposal.proposal_digest, kit_proposal_digest=change.kit_proposal_digest,
            approval_envelope_digest=change.approval_envelope_digest, idempotency_key=change.idempotency_key,
            proposer_subject=change.proposer_subject, approver_subject=group_long_runs(change.approver.subject),  # T7: long user ids grouped
            approver_email=change.approver.email, executed_at=change.executed_at,
        )
