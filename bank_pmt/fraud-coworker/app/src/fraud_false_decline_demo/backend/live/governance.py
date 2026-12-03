"""Live approval of a routing proposal through the vendored fins-coworker-kit broker (FR-10, FR-11, D13 layer one).

One approval builds one sealed `ExactApprovalBroker` from:

- `REGISTRY`: the single consequential tool, `apply_routing_change`.
- `FraudIdentityAttestor`: the proposer is the agent SP only when the Delta commit that inserted its
  `fraud_ops.routing_proposal` row was made by the agent SP; the approver is whoever the OBO token says on `/Me`.
- `FraudCapabilityAuthorizer`: the agent SP may investigate and nothing else; a person the kit roster places
  on the approver role (built from their own OBO `/Me` groups) may approve; a service principal never
  approves, even one in the group.
- the Lakebase approval transaction (`approval_state.py`), opened as the approver's OBO Lakebase role, and
- `RoutingDispatcher`, the only code that writes routing. It runs inside the broker's transaction.

The `fraud.rule_version` write runs under the approver's own OBO token (parent note 7, 2026-10-21): the
approvers group alone holds MODIFY there, and the app SP is neither a member nor a grantee, so a direct
write by the app SP or the agent SP is refused by UC.

`Governance.approve` runs propose, approve and execute in one request (the Disputes shape).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from fins_coworker import (
    ActingPrincipal,
    ApprovalDeniedError,
    ApprovalEnvelope,
    ApprovalExecutionRecord,
    ApprovalStaleStateError,
    ApprovedAction,
    Capability,
    CapabilityAuthorizer,
    ExactActionProposal,
    ExactApprovalBroker,
    InvalidUserIdentityError,
    MissingUserIdentityError,
    OBOIdentity,
    ToolEffect,
    ToolRegistry,
    ToolSpec,
)
from fins_coworker.mechanics.roster import DictRosterProvider, RosterProvider
from fins_coworker.mechanics.segmentation import Axis, Segmentation
from fins_coworker.state import TransactionExecutor

from . import timing
from .timing import elapsed
from .approval_state import active_transaction, approval_subject, case_version

TOOL = "apply_routing_change"
DOMAIN = "fraud_routing"
APPROVAL_TTL = timedelta(minutes=5)
SUPERSEDED = "superseded"

# What the approver signs per row: everything the write puts in the active routing row except its timestamp.
SIGNED_FIELDS = ("segment_code", "deciding_source", "decline_threshold", "review_threshold", "static_rules",
                 "fraud_rule_id", "rule_version_id", "version_number")

_ROW_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": list(SIGNED_FIELDS),
    "properties": {
        "segment_code": {"type": "string", "pattern": "^[A-Z0-9]{3,12}$"},
        "deciding_source": {"type": "string", "enum": ["issuer_inhouse", "plaid", "ews", "network_di"]},
        "decline_threshold": {"type": "number", "minimum": 0, "maximum": 999},
        "review_threshold": {"type": "number", "minimum": 0, "maximum": 999},
        # Proposed rows decide on one score alone: no static rules (Design, Interfaces).
        "static_rules": {"type": "array", "maxItems": 0,
                         "items": {"type": "object", "additionalProperties": False, "properties": {}}},
        "fraud_rule_id": {"type": "integer", "minimum": 1},
        "rule_version_id": {"type": "integer", "minimum": 1, "exclusiveMaximum": 10**12},
        "version_number": {"type": "string", "pattern": "^[0-9]+$"},
    },
}

APPLY_ROUTING_CHANGE = ToolSpec(
    name=TOOL,
    description="Write an approved routing version for the proposal's segments to fraud.rule_version and Lakebase.",
    effect=ToolEffect.CONSEQUENTIAL,
    input_schema={
        "type": "object", "additionalProperties": False, "required": ["case_id", "proposal_digest", "proposed_rows"],
        "properties": {
            "case_id": {"type": "string", "pattern": "^prop-"},
            "proposal_digest": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            "proposed_rows": {"type": "array", "minItems": 1, "maxItems": 72, "items": _ROW_SCHEMA},
        },
    },
    output_schema={
        "type": "object", "additionalProperties": False,
        "required": ["audit_id", "routing_version", "segment_codes", "rule_version_ids", "rows_digest", "recovered"],
        "properties": {
            "audit_id": {"type": "string", "minLength": 1},
            # The exact signed rows written, so the kit's result digest binds them (V5 reconstruction).
            "rows_digest": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            "routing_version": {"type": "string", "pattern": "^[0-9]+$"},
            "segment_codes": {"type": "array", "items": {"type": "string"}},
            "rule_version_ids": {"type": "array", "items": {"type": "integer"}},
            "recovered": {"type": "boolean"},
        },
    },
    identity_mode="obo",
    idempotent=True,
    required_capability=Capability.APPROVE,
    audit_fields=("audit_id", "routing_version"),
)

REGISTRY = ToolRegistry([APPLY_ROUTING_CHANGE])
# Every kit proposal carries the digest of the registry it was proposed against; the dispatcher runs only those.
REGISTRY_DIGEST = REGISTRY.generate_surfaces().registry_digest


def routing_result(proposal_digest: str, version: str, rows: Sequence[Mapping[str, Any]], recovered: bool) -> dict[str, Any]:
    """What `apply_routing_change` returns; the kit stores its digest on the execution record (`result_digest`)."""
    signed = signed_rows(rows)
    return {"audit_id": f"rca-{proposal_digest[:16]}-v{version}", "routing_version": version,
            "segment_codes": [r["segment_code"] for r in signed], "rule_version_ids": [r["rule_version_id"] for r in signed],
            "rows_digest": _canonical_digest(signed), "recovered": recovered}


def signed_rows(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return sorted(({k: r[k] for k in SIGNED_FIELDS} for r in rows), key=lambda r: r["segment_code"])


def _canonical_digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def idempotency_key(proposal_digest: str, version: int) -> str:
    return _canonical_digest({"proposal_digest": proposal_digest, "case_version": version})


@dataclass(frozen=True)
class ProposalRecord:
    """One `fraud_ops.routing_proposal` row, as the dispatcher and the attestor read it (app SP)."""

    proposal_id: str
    proposal_digest: str
    proposed_by: str
    segment_codes: tuple[str, ...]
    current_rows: list[dict[str, Any]]
    proposed_rows: list[dict[str, Any]]
    evidence_refs: tuple[str, ...]
    replay: Any = None
    run_id: str | None = None  # per-presenter runs: the run this proposal copy belongs to (None: the agent's draft)


def proposal_content_digest(record: ProposalRecord) -> str:
    """The proposal digest recomputed from the stored row's content, with the agent's own canonical form
    (src/agent/run_agent.py `proposal_digest`: sort_keys, compact separators, default=str). The stored
    `proposal_digest` column is only a claim; an approval binds to the content, so a row whose proposed_rows,
    current_rows, replay, segments or evidence were rewritten after drafting no longer matches (review H1)."""
    body = {"proposal_id": record.proposal_id, "segment_codes": list(record.segment_codes),
            "current_rows": record.current_rows, "proposed_rows": record.proposed_rows, "replay": record.replay,
            "evidence_refs": list(record.evidence_refs)}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def content_matches(record: ProposalRecord) -> bool:
    return proposal_content_digest(record) == record.proposal_digest


class ProposalLedger(Protocol):
    """`fraud_ops.routing_proposal`, read as the app SP."""

    def get(self, proposal_id: str) -> ProposalRecord | None: ...

    def commit_author(self, proposal_id: str) -> str | None:
        """`userName` of the Delta commit that inserted the row (`table_changes` version, then `DESCRIBE HISTORY`, P10)."""
        ...


@dataclass(frozen=True)
class RoutingChange:
    """Everything one approved write records in UC: the new rows, the rows they supersede, and the audit."""

    proposal: ProposalRecord
    version: str
    rows: list[dict[str, Any]]
    superseded_rule_version_ids: list[int]
    approver: ActingPrincipal
    proposer_subject: str
    kit_proposal_digest: str
    approval_envelope_digest: str
    idempotency_key: str
    executed_at: str
    co_approvers: tuple[ActingPrincipal, ...] = ()  # the other approvers of a two-person change (ADR 0023 item 7)


class RuleVersionStore(Protocol):
    """`fraud.rule_version` and `fraud_ops.routing_change_audit`, both written as the approver (OBO)."""

    def applied(self, proposal_digest: str) -> list[dict[str, Any]]:
        """Audit rows already written for this proposal digest (the FR-11 step 5 recovery check)."""
        ...

    def audit_rows(self, proposal_digest: str) -> list[dict[str, Any]]:
        """Every audit column of one change, for reconstruction (V5, CS-7)."""
        ...

    def write(self, change: RoutingChange, approver: OBOIdentity) -> None:
        """One MERGE on `fraud.rule_version` as `approver` (insert N+1, supersede the previous active rows),
        then the audit rows, on the same OBO session."""
        ...


class ActiveRouting(Protocol):
    def rows(self) -> list[dict[str, Any]]: ...


# --- identity ---


# The approver role is a kit roster axis read from the person's own OBO groups (lane gov V6). It is an
# attribute axis: the UC MODIFY grant and the Lakebase role enforce it, not a row filter, so it is never
# declared as the kit's platform-enforced isolation axis.
ROLE_AXIS = "routing_role"
APPROVER_ROLE = "approver"
SEGMENTATION = Segmentation(tile="fraud_routing", axes=(Axis(
    name=ROLE_AXIS, kind="attribute", members=(APPROVER_ROLE,), members_source="obo_groups",
    purpose="approval model: a person in the approvers group approves a routing change"),))


def obo_roster(people: Mapping[str, frozenset[str]], approvers_group: str) -> RosterProvider:
    """The kit roster for the people attested on this request: `email -> {routing_role: approver}` for each one
    whose `/Me` groups hold the approvers group. Service principals are never passed in, so never approve."""
    return DictRosterProvider(SEGMENTATION, {email: {ROLE_AXIS: APPROVER_ROLE} for email, groups in people.items()
                                             if approvers_group and approvers_group in groups})


_ME = "/api/2.0/preview/scim/v2/Me"
_USERS = "/api/2.0/preview/scim/v2/Users"
_SP_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:ServicePrincipal"
_USER_ID = re.compile(r"[0-9]{1,24}")


class FraudIdentityAttestor:
    """`AttestedIdentityProvider` for one proposal.

    - No user token: only the agent SP, and only if `fraud_ops.routing_proposal` says the agent proposed this row
      and the Delta log says the agent SP committed it.
    - A user token: `/Me` through the kit's fail-closed `user_client`. The forwarded email must equal the
      attested one. A person's `/Me` groups feed the kit roster (`roster`); a service principal's never do.
    - `vouch(subject, email)`: a person who is not on this request (a run's earlier approver, ADR 0023 item 7), on
      the workspace's word, read with the token of the person attested on this request.
    """

    def __init__(self, user_client: Callable[[str], Any], agent_sp: str, ledger: ProposalLedger, proposal_id: str):
        self._user_client, self._agent, self._ledger, self._proposal_id = user_client, agent_sp, ledger, proposal_id
        self._people: dict[str, tuple[str, frozenset[str]]] = {}  # email -> (subject, /Me groups), people only
        self._reader: Any = None  # the workspace client of the last person attested on this request

    def proposer_identity(self) -> OBOIdentity:
        return OBOIdentity(email=self._agent, token=None)

    def subject_of(self, email: str) -> str | None:
        person = self._people.get(email)
        return person[0] if person else None

    def vouch(self, subject: str, email: str) -> ActingPrincipal | None:
        """The person `email` with the subject the workspace gives them, if that subject is `subject`; else None.

        A person attested on this request answers from that attestation. Anyone else is read from SCIM
        `Users/{subject}` with the token of the person attested on this request, and must be an active user (never a
        service principal, never the agent) whose `id` is `subject` and whose `userName` is `email` (case aside). A
        stored approval row names its subject in free text; only this answer makes it that person's. Any failure is None.
        """
        subject, email = str(subject or ""), str(email or "").strip()
        if not subject or not email or subject == self._agent:
            return None
        here = next((s for e, (s, _) in self._people.items() if e.casefold() == email.casefold()), None)
        if here is not None:
            return ActingPrincipal(here, email) if here == subject else None
        if self._reader is None or not _USER_ID.fullmatch(subject):
            return None
        try:
            user = self._reader.api_client.do("GET", f"{_USERS}/{subject}")
            attested, name = str(user.get("id") or ""), str(user.get("userName") or "").strip()
            is_sp = bool(user.get("applicationId")) or _SP_SCHEMA in (user.get("schemas") or ())
        except Exception:  # noqa: BLE001  not resolvable: the row does not count
            return None
        if is_sp or user.get("active") is False or attested != subject or name.casefold() != email.casefold():
            return None
        return ActingPrincipal(attested, email)

    def roster(self, approvers_group: str) -> RosterProvider:
        return obo_roster({email: groups for email, (_, groups) in self._people.items()}, approvers_group)

    def attest_identity(self, identity: OBOIdentity | None) -> ActingPrincipal:
        if identity is None:
            raise MissingUserIdentityError("no identity on a governed approval")
        if identity.token is None:
            return self._attest_agent(identity)
        return self._attest_user(identity)

    def _attest_agent(self, identity: OBOIdentity) -> ActingPrincipal:
        if not self._agent or identity.email != self._agent:
            raise MissingUserIdentityError("only the agent SP proposes without a user token")
        try:
            record = self._ledger.get(self._proposal_id)
            author = self._ledger.commit_author(self._proposal_id) if record is not None else None
        except Exception as e:
            # The kit wraps any failure here as "proposer identity could not be attested", which hid a change-feed
            # retention error on 2026-11-09. Log the cause (class and message, never a token) before it is wrapped.
            timing.logger.warning("agent attestation failed reading the ledger: %s: %s", type(e).__name__, str(e)[:300])
            raise
        if record is None or record.proposed_by != self._agent:
            raise InvalidUserIdentityError("the proposal row does not name the agent SP as proposer")
        if author != self._agent:
            raise InvalidUserIdentityError("the proposal row was not committed by the agent SP")
        return ActingPrincipal(self._agent, self._agent)

    def _attest_user(self, identity: OBOIdentity) -> ActingPrincipal:
        forwarded = (identity.email or "").strip()
        if not forwarded:
            raise MissingUserIdentityError("no signed-in-user email on a governed approval")
        client = self._user_client(identity.token_value() or "")
        try:
            with elapsed("approve attestor /Me", self._proposal_id):
                me = client.api_client.do("GET", _ME)
        except Exception:
            raise InvalidUserIdentityError("workspace rejected the signed-in-user token") from None
        subject = str(me.get("id") or "").strip()
        is_sp = bool(me.get("applicationId")) or _SP_SCHEMA in (me.get("schemas") or ())
        verified = str((me.get("applicationId") if is_sp else me.get("userName")) or "").strip()
        if not subject or not verified or subject == self._agent:
            raise InvalidUserIdentityError("workspace /Me response did not identify a distinct principal")
        if verified.casefold() != forwarded.casefold():
            raise InvalidUserIdentityError("forwarded email does not match the token-attested principal")
        if not is_sp:
            self._people[verified] = (subject, frozenset(str(g.get("display") or "") for g in me.get("groups") or ()))
            self._reader = client
        return ActingPrincipal(subject, verified)


class FraudCapabilityAuthorizer:
    def __init__(self, attestor: FraudIdentityAttestor, agent_sp: str, approvers_group: str):
        self._attestor, self._agent, self._group = attestor, agent_sp, approvers_group

    async def authorize(self, principal: ActingPrincipal, capability: Capability) -> bool:
        if principal.subject == self._agent:
            return capability is Capability.INVESTIGATE
        if capability is not Capability.APPROVE:
            return False
        # Only a person attested on this request, under the same subject, is on the roster.
        if self._attestor.subject_of(principal.email) != principal.subject:
            return False
        return self._attestor.roster(self._group).axis_value(principal.email, ROLE_AXIS) == APPROVER_ROLE


# --- the one consequential tool ---


def _plain(value: Any) -> Any:
    """The kit freezes payloads into mapping proxies and tuples; compare them as plain JSON values."""
    if isinstance(value, Mapping):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, tuple | list):
        return [_plain(v) for v in value]
    return value


def _iso(t: datetime) -> str:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def approval_digest_of(action: ApprovedAction) -> str:
    """The approval digest the kit's execution record carries: the one envelope's, or for a two-person change the kit's
    combined digest over both envelopes (ExactApprovalBroker.execute_quorum), so the audit binds the record exactly."""
    if not action.co_approvals:
        return action.approval.envelope_digest
    digests = sorted([action.approval.envelope_digest, *(a.envelope_digest for a in action.co_approvals)])
    return hashlib.sha256(json.dumps({"quorum": digests}, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode()).hexdigest()


class RoutingDispatcher:
    """`GovernedToolDispatcher` for `apply_routing_change` (FR-11), bound to the approver's OBO identity. Runs
    inside the broker's Lakebase transaction, after the kit has checked the case version and claimed the approval:

    1. the stored proposal still equals the signed payload, and the locked active rows still equal its
       `current_rows`, else `ApprovalStaleStateError` (409 `proposal_changed`);
    2. UC: one MERGE as the approver writes version N+1 and supersedes the previous rows, then the audit rows,
       unless the audit already has this proposal digest (a retry after step 3 failed: UC is ahead, never behind);
    3. Lakebase: upsert the active rows, committed with the kit's execution record.
    """

    def __init__(self, ledger: ProposalLedger, store: RuleVersionStore, clock: Callable[[], datetime],
                 writer: OBOIdentity | None):
        self._ledger, self._store, self._clock, self._writer = ledger, store, clock, writer

    async def dispatch(self, tool: ToolSpec, action: ApprovedAction) -> Mapping[str, Any]:
        # Only the registry's own declaration, on a proposal bound to this registry, reaches the write. A
        # lookalike ToolSpec or a proposal from another registry (or another broker) stops here.
        try:
            declared = REGISTRY.get(action.proposal.tool_name)
        except KeyError:
            declared = None
        if declared is None or tool is not declared or action.proposal.registry_digest != REGISTRY_DIGEST:
            raise RuntimeError("apply_routing_change runs only as declared in REGISTRY")
        # The write runs on the token of the principal the kit attested as approver, never another one.
        writer = self._writer
        if writer is None or not writer.token_value() \
                or (writer.email or "").strip().casefold() != action.approval.approver.email.casefold():
            raise ApprovalDeniedError("the routing write must run as the attested approver")
        tx = active_transaction()
        payload = _plain(action.proposal.payload)
        record = self._ledger.get(payload["case_id"])
        if record is None or record.proposal_digest != payload["proposal_digest"] \
                or signed_rows(record.proposed_rows) != payload["proposed_rows"] or not content_matches(record):
            raise ApprovalStaleStateError("the stored proposal no longer matches the approved payload")
        active = signed_rows(tx.active_rows())
        if active != signed_rows(record.current_rows):
            raise ApprovalStaleStateError("active routing for these segments changed since the proposal was drafted")
        version = str(case_version(active) + 1)
        if any(r["version_number"] != version for r in record.proposed_rows):
            raise ApprovalStaleStateError(f"the proposed rows are not version {version}")

        stamp = _iso(self._clock())
        rows = [{**r, "updated_at": stamp} for r in signed_rows(record.proposed_rows)]
        applied = self._store.applied(record.proposal_digest)
        if applied:
            if sorted(int(a["rule_version_id"]) for a in applied) != sorted(r["rule_version_id"] for r in rows):
                raise ApprovalStaleStateError("the audit holds a different write for this proposal")
        else:
            with elapsed("approve UC routing write", record.proposal_id):
                self._store.write(RoutingChange(
                    proposal=record, version=version, rows=rows,
                    superseded_rule_version_ids=[r["rule_version_id"] for r in active],
                    approver=action.approval.approver, proposer_subject=action.proposal.proposer.subject,
                    kit_proposal_digest=action.proposal.digest, approval_envelope_digest=approval_digest_of(action),
                    idempotency_key=action.proposal.idempotency_key, executed_at=stamp,
                    co_approvers=tuple(a.approver for a in action.co_approvals),
                ), writer)
        tx.upsert_active(rows)
        return routing_result(record.proposal_digest, version, rows, recovered=bool(applied))


# --- assembly ---


@dataclass(frozen=True)
class Applied:
    result: Mapping[str, Any]
    record: ApprovalExecutionRecord
    approval: ApprovalEnvelope


@dataclass
class Governance:
    """Everything an approval needs, built once at startup. `executor_for(segment_codes, writer)` opens the
    Lakebase approval transaction as `writer`, the approver (`LakebaseApprovalExecutor` on `ApproverLakebase`
    live, an in-memory store in tests). The app SP never opens it."""

    user_client: Callable[[str], Any]
    agent_sp: str
    approvers_group: str
    ledger: ProposalLedger
    store: RuleVersionStore
    routing: ActiveRouting
    executor_for: Callable[[Sequence[str], OBOIdentity | None], TransactionExecutor]
    clock: Callable[[], datetime] = field(default=lambda: datetime.now(UTC))
    authorizer_for: Callable[[FraudIdentityAttestor], CapabilityAuthorizer] | None = None  # a run's own authorizer (live/run_quorum.py); None is the approvers-group roster

    def broker(self, record: ProposalRecord, writer: OBOIdentity | None = None) -> tuple[ExactApprovalBroker, FraudIdentityAttestor]:
        """`writer` is the identity the routing write runs as: the approver who will call `execute`."""
        attestor = FraudIdentityAttestor(self.user_client, self.agent_sp, self.ledger, record.proposal_id)
        authorizer = self.authorizer_for(attestor) if self.authorizer_for is not None \
            else FraudCapabilityAuthorizer(attestor, self.agent_sp, self.approvers_group)
        broker = ExactApprovalBroker(
            REGISTRY, attestor, authorizer,
            self.executor_for(record.segment_codes, writer), RoutingDispatcher(self.ledger, self.store, self.clock, writer),
        )
        return broker, attestor

    def current_version(self, record: ProposalRecord) -> int:
        rows = [r for r in self.routing.rows() if r["segment_code"] in record.segment_codes]
        if len(rows) != len(record.segment_codes):
            raise ApprovalStaleStateError("active routing does not cover the proposal's segments")
        return case_version(rows)

    def approve(self, record: ProposalRecord, identity: OBOIdentity | None) -> Applied:
        return asyncio.run(self._approve(record, identity))

    async def propose(self, record: ProposalRecord, now: datetime, writer: OBOIdentity | None = None,
                      proposed_at: datetime | None = None,
                      ) -> tuple[ExactApprovalBroker, FraudIdentityAttestor, ExactActionProposal]:
        """The kit proposal for this record at the current routing version, proposed by the attested agent SP.
        `proposed_at` rebuilds the same kit proposal a first approval was made on (its digest binds the time)."""
        at = proposed_at if proposed_at is not None else now
        broker, attestor = self.broker(record, writer)
        version = self.current_version(record)
        proposal = await broker.propose(
            case_id=record.proposal_id, case_version=version, tool_name=TOOL,
            scope={"case_id": record.proposal_id, "domain": DOMAIN, "segment_codes": sorted(record.segment_codes)},
            payload={"case_id": record.proposal_id, "proposal_digest": record.proposal_digest,
                     "proposed_rows": signed_rows(record.proposed_rows)},
            evidence_refs=record.evidence_refs, proposed_at=at, expires_at=at + APPROVAL_TTL,
            idempotency_key=idempotency_key(record.proposal_digest, version), identity=attestor.proposer_identity(),
        )
        return broker, attestor, proposal

    async def _approve(self, record: ProposalRecord, identity: OBOIdentity | None) -> Applied:
        now = self.clock()
        with elapsed("approve propose", record.proposal_id):
            broker, _, proposal = await self.propose(record, now, writer=identity)
        with elapsed("approve broker approve", record.proposal_id):
            approval = await broker.approve(proposal, identity=identity, approved_at=now + timedelta(microseconds=1))
        with elapsed("approve broker execute (UC write, then Lakebase)", record.proposal_id), approval_subject(record.proposal_id):
            result, rec = await broker.execute(proposal, approval, identity=identity, executed_at=now + timedelta(microseconds=2))
        return Applied(result=result, record=rec, approval=approval)
