"""Rebuild one approved routing change from its durable records (lane gov V5).

Three records, written by three different steps, must agree before a change counts as reconstructed:

- the proposal: the `fraud_ops.routing_proposal` row the agent SP drafted (`ProposalRecord`, by `proposal_digest`);
- the approval record: the kit's `ApprovalExecutionRecord`, one row in Lakebase
  `approvals.coworker_approval_executions`, written by the broker in the routing transaction;
- the audit: the `fraud_ops.routing_change_audit` rows, written on the approver's OBO session with the UC write.

From them `reconstruct` returns who proposed, who approved, the exact rows written, and the versions before and
after. Every binding is checked: the execution record is the one claimed on the audit's idempotency key, which
recomputes from the proposal digest and case version; on a first attempt its exact and approval digests equal the
audit's; the result digest recomputes from the exact signed rows; and the proposer and approver are distinct. Any mismatch raises `ReconstructionError`; nothing is inferred.

`fins_coworker.mechanics.reconstruction` (kit 1.2.0) holds only warm-precompute, per-case lock and dedupe
plumbing, with no reconstruction API, so the record this binds to is the kit's own `ApprovalExecutionRecord`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fins_coworker import ApprovalExecutionRecord

from .approval_state import case_version
from ..t7safe import ungroup
from .governance import TOOL, ProposalRecord, idempotency_key, routing_result, signed_rows

# One value per change: every audit row of one write carries the same.
_PER_CHANGE = ("proposal_id", "version_number", "kit_proposal_digest", "approval_envelope_digest", "idempotency_key",
               "proposer_subject", "approver_subject", "approver_email")


class ReconstructionError(Exception):
    """The records of one routing change disagree, or one is missing."""


@dataclass(frozen=True)
class ReconstructedChange:
    proposal_id: str
    proposal_digest: str
    proposer_subject: str
    approver_subject: str
    approver_email: str
    before_version: str
    after_version: str
    before_rows: list[dict[str, Any]]
    after_rows: list[dict[str, Any]]
    kit_proposal_digest: str
    approval_digest: str
    idempotency_key: str
    executed_at: datetime
    recovered: bool


def result_digest(result: Mapping[str, Any]) -> str:
    """The kit's canonical digest of an execution result (`ApprovalExecutionRecord.result_digest`)."""
    encoded = json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def _execution(row: ApprovalExecutionRecord | Mapping[str, Any]) -> ApprovalExecutionRecord:
    return row if isinstance(row, ApprovalExecutionRecord) else ApprovalExecutionRecord(**dict(row))


def reconstruct(proposal_digest: str, proposal: ProposalRecord | None,
                executions: Sequence[ApprovalExecutionRecord | Mapping[str, Any]],
                audit: Sequence[Mapping[str, Any]]) -> ReconstructedChange:
    if proposal is None or proposal.proposal_digest != proposal_digest:
        raise ReconstructionError("no proposal row carries this digest")
    rows = [a for a in audit if a.get("proposal_digest") == proposal_digest]
    if not rows:
        raise ReconstructionError("no audit row carries this proposal digest")
    change = {k: {a.get(k) for a in rows} for k in _PER_CHANGE}
    if any(len(v) != 1 for v in change.values()):
        raise ReconstructionError("the audit rows of one change disagree on " +
                                  ", ".join(k for k, v in change.items() if len(v) != 1))
    one = {k: next(iter(v)) for k, v in change.items()}
    if one["proposal_id"] != proposal.proposal_id:
        raise ReconstructionError("the audit names another proposal")

    after = signed_rows(proposal.proposed_rows)
    before = signed_rows(proposal.current_rows)
    audited = sorted((str(a["segment_code"]), int(a["rule_version_id"])) for a in rows)
    if audited != [(r["segment_code"], r["rule_version_id"]) for r in after] or len(audited) != len(set(audited)):
        raise ReconstructionError("the audited rows are not exactly the proposed rows")
    after_version = str(one["version_number"])
    if any(r["version_number"] != after_version for r in after):
        raise ReconstructionError("the audited version is not the proposed version")

    # The kit claims one execution per idempotency key. A first attempt matches the audit's kit digests; after a
    # Lakebase failure (FR-11 step 5) the committed execution is the retry, a new exact proposal on the same key.
    matched = [e for e in map(_execution, executions) if e.idempotency_key == one["idempotency_key"]]
    if len(matched) != 1:
        raise ReconstructionError(f"expected one kit execution record for this change, found {len(matched)}")
    ex = matched[0]
    first_attempt = ex.exact_proposal_digest == one["kit_proposal_digest"]
    bindings = {
        "proposer": (ex.proposer_subject, one["proposer_subject"]),
        # The audit stores numeric user ids digit-grouped for T7 (backend/t7safe.py); the kit record keeps them raw.
        "approver": (ungroup(ex.approver_subject), ungroup(one["approver_subject"])),
        "case": (ex.case_id, proposal.proposal_id),
        "tool": (ex.tool_name, TOOL),
        "case version": (ex.case_version, case_version(before)),
        "next version": (ex.case_version + 1, int(after_version)),
        "recomputed idempotency key": (ex.idempotency_key, idempotency_key(proposal_digest, ex.case_version)),
        "proposed by": (ex.proposer_subject, proposal.proposed_by),
    }
    if first_attempt:
        bindings["approval digest"] = (ex.approval_digest, one["approval_envelope_digest"])
    broken = [name for name, (left, right) in bindings.items() if left != right]
    if broken:
        raise ReconstructionError("the execution record does not bind the audit: " + ", ".join(broken))
    if ex.approver_subject == ex.proposer_subject:
        raise ReconstructionError("the approver is the proposer")

    # The result digest covers the exact signed rows (`rows_digest`), so a row changed after approval fails here.
    recovered = not first_attempt
    if result_digest(routing_result(proposal_digest, after_version, after, recovered)) != ex.result_digest:
        raise ReconstructionError("the execution result does not match the audited rows")

    return ReconstructedChange(
        proposal_id=proposal.proposal_id, proposal_digest=proposal_digest, proposer_subject=ex.proposer_subject,
        approver_subject=ex.approver_subject, approver_email=str(one["approver_email"]),
        before_version=str(ex.case_version), after_version=after_version, before_rows=before, after_rows=after,
        kit_proposal_digest=ex.exact_proposal_digest, approval_digest=ex.approval_digest,
        idempotency_key=ex.idempotency_key, executed_at=ex.executed_at, recovered=recovered,
    )
