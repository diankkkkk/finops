"""Data access behind one interface. `FRAUD_DEMO_DATA=mock|live` picks the implementation at startup.

- `MockDataSource` serves the deterministic fixtures in `fixtures/` and simulates the feed stream.
- `LiveDataSource` reads UC as the signed-in user (OBO) and Lakebase routing as the app SP. `from_env`
  probes the warehouse, the scoring endpoint and the Lakebase routing rows, and refuses to start naming
  the first one missing, so a misconfigured app never shows mock numbers as if they were live.

Routing writes go through an approval broker (D13, layer one). `MockApprovalBroker` stands in for the
fins-coworker-kit broker (D3); swap it at gate 2 where `KIT_SEAM` is marked.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import os
import re
import threading
import time
import uuid
from abc import ABC, abstractmethod
from collections.abc import AsyncGenerator, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol, TypeAlias, TypeVar, cast

from fastapi import Depends, FastAPI, Request
from fins_coworker.mechanics.gateway import (
    ILLUSTRATIVE_DEFAULT_PRICE_PER_1K,
    ILLUSTRATIVE_PRICE_LABEL,
    ILLUSTRATIVE_PRICE_TABLE,
    budget_key,
    price_per_1k,
)
from fins_coworker import (
    ApprovalDeniedError,
    ApprovalExecutionRecord,
    ApprovalExpiredError,
    ApprovalReplayError,
    ApprovalStaleStateError,
    ApprovalUnavailableError,
    OBOIdentity,
    ProposalValidationError,
)

from fins_coworker.mechanics.fanout import fan_out, gather
from fins_coworker.runs import Hat, HatPolicy, RunError, RunInfo, TableGrant, join_run as kit_join_run, parse_run_name, run_branch_id
from fins_coworker.mechanics.read_cache import ReadCache, RunWatch, identity_key
from .contract import ScoringResponse, as_replay
from .t7safe import rounded, run_ref, ungroup
from .core._base import LifespanDependency
from .core._config import elapsed, logger
from .live import startup
from .live.approval_state import LakebaseApprovalExecutor, read_executions_by_key
from .live.governance import _ME, APPROVAL_TTL, Governance, ProposalRecord, content_matches, signed_rows
from .live.lakebase import ApproverLakebase
from .live.uc import UcProposalLedger, UcRuleVersionStore
from .teams import TeamApprovers
from .live.read_cache import INVALIDATES, WINDOWS
from .live.warehouse import Session, StaleScopes, UserIdentityRequired, Warehouse, WarehouseError
from .live.warm import WAKER
from .live.jobs import AgentJobs, Phase, ResetJobs, run_phase, started_at
from .live.override_store import WarehouseOverrideStore
from fins_coworker.overrides import (
    MemoryOverrideStore,
    OverrideError,
    OverridePolicy,
    OverrideRecord,
    override_from_row,
    record_override,
)
from .models import (
    WakeStageOut,
    WakeStatusOut,
    AgentStepsOut,
    OverrideOut,
    OverrideRecordOut,
    OverridesOut,
    DemoResetOut,
    DemoResetStatusOut,
    OpenRunsOut,
    RunJoinOut,
    RunOut,
    RoutingRole,
    SpendOperator,
    SpendOut,
    ReconstructionOut,
    QueueOut,
    TrailRow,
    StandupOut,
    AgentAttemptOut,
    AgentRunOut,
    AuditRecordRow,
    AuditorVerifyOut,
    AuditorWriteAttempt,
    Approval,
    ApproveOut,
    AuthorizationOut,
    CasesOut,
    CohortOut,
    ComparisonOut,
    FeedOut,
    FeedSummaryOut,
    FeedStateOut,
    GateRowsOut,
    InjectOut,
    InjectorPickOut,
    RecordedResponse,
    Role,
    ProposalOut,
    ProposalsOut,
    QuorumOut,
    RoutingOut,
    RoutingRow,
    RoutingWriteOut,
    SourceMatrixOut,
    T4HeadlineOut,
)
from .routing import AUTH_STATUS, HERO_SEGMENTS, MATRIX_CATCH, RESPONSE_CODE, decide, rules_fired

FIXTURES = Path(__file__).parent / "fixtures"
DATA_MODE_ENV = "FRAUD_DEMO_DATA"
STANDUP_FEED_ROWS = 200  # the rows the brief counts hero declines over (the feed screen's maximum)
INTERCHANGE_RATE = 0.02  # DEMO-PRD section 8: "Assumes a 2% interchange rate"


class ApprovalRequired(Exception):
    """A routing write arrived without an approval record that matches the exact proposal."""


# The one reason a refused approval carries to the screen (403 `approval_denied` with `reason`). Fixed: the kit's own
# message never crosses the wire, because it can name identities and groups.
APPROVAL_REASONS = ("not_an_approver", "auditor_hat", "not_your_run", "same_person", "expired", "stale_proposal", "refused",
                    "cross_team", "other_team")


class ApprovalDenied(Exception):
    """The approver could not be attested, or may not approve (403 `approval_denied`). Nothing is written. `reason` is one of
    APPROVAL_REASONS."""

    def __init__(self, reason: str = "refused"):
        if reason not in APPROVAL_REASONS:
            raise ValueError(f"not an approval refusal reason: {reason}")
        super().__init__(reason)
        self.reason = reason


# Every ApprovalDeniedError message in the vendored kit (fins_coworker/approvals.py, 1.3.0; the raise sites are
# pinned in tests/test_approval_reasons.py). Matched as a whole message, never by substring: the kit's "distinct" wording
# is in two messages that mean different things. Kit issue #102 tracks a typed reason; until it lands, this table is the
# one place that reads the kit's text.
_CAPABILITY = "capability"  # "{role} lacks approve capability": the roster on the live record, the hat in a run
# Every ProposalValidationError that means the proposal no longer matches its registry-bound digest (approvals.py, 1.3.0).
# Every other ProposalValidationError (non-finite, non-JSON, schema, naive timestamp, undeclared tool) reads as refused.
_STALE_PROPOSAL = r"proposal content does not match its registry-bound digest"  # :509
_KIT_DENIALS = (
    (r"(?:approver|execution principal) identity could not be attested", "refused"),  # :400
    (r"(?:approver|execution principal) authorization could not be established", "refused"),  # :408
    (r"(?:approver|execution principal|co-approver) lacks approve capability", _CAPABILITY),  # :410
    (r"proposer and approver must be distinct attested principals", "same_person"),  # :524, :549
    (r"approval cannot predate the proposal", "refused"),  # :527
    (r"approval has an invalid type", "refused"),  # :532
    (r"approval is not bound to the exact proposal envelope", "refused"),  # :547
    (r"approval timestamp is outside the proposal execution window", "expired"),  # :551
    (r"execution identity must match a distinct attested approver", "refused"),  # :562
    (r"quorum must be 1 or 2", "refused"),  # :653
    (r"quorum lock is for another proposal", "refused"),  # :656
    (r"quorum of \d+ is below the locked quorum of \d+", "refused"),  # :658
    (r"quorum of \d+ needs \d+ different approvers", "refused"),  # :665
    (r"execution identity must be one of the approvers", "refused"),  # :669
    (r"approval was not issued by this tile's approval store", "refused"),  # :677, :679
)


def _kit_refusal(e: Exception, *, live: bool, auditor: bool = False) -> str:
    """The safe reason for a kit refusal: its exception type, then its message, then where the caller stood. A refused
    APPROVE on the live record is the approvers roster (FraudCapabilityAuthorizer.authorize, kit text "lacks approve
    capability"). In a run the run's hat decides (RunCapabilityAuthorizer), so the same kit text reads as the auditor hat
    or not your run. A message the table does not name reads as refused."""
    if isinstance(e, ApprovalExpiredError):
        return "expired"
    if isinstance(e, ProposalValidationError):
        # Only a digest mismatch means the approved proposal went stale; malformed content (and an undeclared tool) is refused.
        return "stale_proposal" if re.fullmatch(_STALE_PROPOSAL, str(e)) else "refused"
    text = str(e)
    for pattern, reason in _KIT_DENIALS:
        if re.fullmatch(pattern, text):
            if reason != _CAPABILITY:
                return reason
            return "not_an_approver" if live else ("auditor_hat" if auditor else "not_your_run")
    return "refused"


class Conflict(Exception):
    """The request is valid but the state has moved (already approved, proposal changed)."""


class Forbidden(Exception):
    """The signed-in user's own access cannot read what this needs (CS-7: the approval record is approvers-only)."""


class RunNotOpen(Exception):
    """A join names a run that is not open: no such run (run_not_found), or one past its expiry (run_ended). Refused before
    anything is queued; the route answers 404 with the code."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class RecordsDisagree(Exception):
    """The records of one approved change do not bind each other (live/reconstruction.ReconstructionError)."""


class NotFound(KeyError):
    pass


# Dollars come from the kit's one illustrative price table (fins_coworker.mechanics.gateway, issue #84): REAL metered
# tokens x an ILLUSTRATIVE per-1K-token price by served-model family, never a quote. The TCO_PRICE_PER_1K* env names
# are the kit's, so an SA tunes every tile alike.
USD_RATE_SOURCE = f"the kit's illustrative price table (fins-coworker-kit; {ILLUSTRATIVE_PRICE_LABEL})"


def _usd_rate(served_model: str | None = "claude") -> float | None:
    return price_per_1k(served_model, ILLUSTRATIVE_PRICE_TABLE, ILLUSTRATIVE_DEFAULT_PRICE_PER_1K)


def _usd(tokens: int, rate: float | None) -> float | None:
    try:
        return round(float(tokens or 0) / 1000.0 * rate, 4) if rate is not None else None
    except (TypeError, ValueError):
        return 0.0


def _usd_rate_source(rate: float | None) -> str | None:
    return USD_RATE_SOURCE if rate is not None else None


@dataclass(frozen=True)
class AgentSpend:
    """The portfolio agent's runs for the dock. `run_id` and `state` are the latest run (any state). `last` is its own
    result line once it has finished; `spent` is the latest finished run whose result line counts tokens."""

    run_id: int | None = None
    state: Phase | None = None
    outcome: str | None = None
    last: SpendOperator | None = None
    spent: SpendOperator | None = None
    spent_run_id: int | None = None


# How many of the newest agent runs the dock looks at for the last run that spent tokens (the schedule is 15 minutes).
AGENT_SCAN_RUNS = 8
def _agent_operator(used: Mapping[str, Any] | None, rate: float | None) -> SpendOperator | None:
    if not used:
        return None
    tokens = int(used["tokens"])
    return SpendOperator(operator="portfolio agent", tokens=tokens, ceiling=int(used["ceiling"]), usd=_usd(tokens, rate))


class AuditorNotConfigured(Exception):
    """No auditors group is configured for this deployment (503 `auditor_not_configured`)."""


class NotAuditor(Exception):
    """The signed-in user is not in the auditors group (403 `not_auditor`). Nothing is read or attempted."""


class AuditorIsApprover(Exception):
    """The signed-in user is in both groups (409 `auditor_is_approver`). An approver holds MODIFY on routing, so the
    write attempt would not prove separation of duties and could land; it is not attempted."""


# CS-10: one inert draft row, never a real rule version (T5's probes are ..901 and ..902). A row that lands is a grant
# defect, and T5's orphan check fails on it.
AUDITOR_PROBE_RULE_VERSION_ID = 999_999_999_903
MOCK_AUDITOR = "fraud.auditor@demo-issuer.example"
_AUDITOR_RECORD_SQL = """
SELECT proposal_id, segment_code, version_number, approver_email, CAST(executed_at AS STRING) AS executed_at
FROM fraud_ops.routing_change_audit
ORDER BY executed_at DESC
LIMIT 10
"""
# Review M1: a zero-row INSERT. Unity Catalog checks MODIFY when it analyses the statement, so an auditor is refused
# exactly as for a one-row insert, but if a grant ever drifts nothing lands: the SELECT returns no row.
_AUDITOR_WRITE_SQL = """
INSERT INTO fraud.rule_version (rule_version_id, fraud_rule_id, version_number, condition_logic, risk_score_threshold,
                                threshold_unit, rule_version_status, is_fallback_rule, rule_source)
SELECT :rule_version_id, 0, '0', :condition_logic, 0, 'points', 'draft', false, 'internal' WHERE false
"""
AUDITOR_WRITE_ATTEMPT = "INSERT into fraud.rule_version (a zero-row probe: nothing can land)"
# Review L6: a failure that is not a privilege denial (a timeout, a warehouse error) proves nothing either way.
_INCONCLUSIVE = ("TIMEOUT", "CANCELED", "CANCELLED", "DEADLINE_EXCEEDED", "TEMPORARILY_UNAVAILABLE")
_UC_REFUSAL_CODES = frozenset({"PERMISSION_DENIED", "INSUFFICIENT_PERMISSIONS", "UNAUTHORIZED_ACCESS"})
_ERROR_CLASS = re.compile(r"\[([A-Z][A-Z_]+)\]")


def uc_write_refusal(error_code: str | None, message: str) -> tuple[bool, str | None]:
    """(refused, error class) for a failed write. A refusal is a UC privilege denial, by code or by the denial text
    in the message (serverless wraps it as UNAUTHORIZED_ACCESS with PERMISSION_DENIED inside, live 10/22). Any
    other failure (a missing table, a type error) is not a refusal and is reported as it is."""
    m = _ERROR_CLASS.search(message or "")
    cls = error_code or (m.group(1) if m else None)
    text = (message or "").upper()
    refused = (cls in _UC_REFUSAL_CODES) or "PERMISSION_DENIED" in text or "INSUFFICIENT_PERMISSIONS" in text
    return refused, cls


def _probe_attempt(error_code: str | None, message: str, fallback: str | None = None) -> AuditorWriteAttempt:
    """A failed probe: refused (a UC privilege denial), or inconclusive (anything else; review L6)."""
    refused, cls = uc_write_refusal(error_code, message)
    upper = f"{error_code or ''} {message}".upper()
    outcome = "refused" if refused else "inconclusive"
    if not refused and not any(k in upper for k in _INCONCLUSIVE):
        message = f"Not a privilege denial, so this proves nothing either way: {message}"
    return AuditorWriteAttempt(target="fraud.rule_version", attempt=AUDITOR_WRITE_ATTEMPT, refused=refused,
                               outcome=outcome, error_class=cls or fallback, message=message[:400])


def roles_from_groups(groups: frozenset[str], approvers_group: str, auditors_group: str) -> list[Role]:
    out: list[Role] = []
    if approvers_group and approvers_group in groups:
        out.append("approver")
    if auditors_group and auditors_group in groups:
        out.append("auditor")
    return out


def proposal_hash(proposal: dict[str, Any]) -> str:
    """What the approver signs: the proposal id and the exact rows it would write."""
    body = json.dumps({"proposal_id": proposal["proposal_id"], "proposed_rows": proposal["proposed_rows"]}, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()[:16]


class ApprovalBroker(Protocol):
    def record(self, proposal: dict[str, Any], proposal_hash_: str, approver: str) -> Approval: ...

    def require(self, proposal: dict[str, Any], approval_id: str | None) -> Approval: ...


class MockApprovalBroker:
    """KIT_SEAM: replaced by the fins-coworker-kit approval broker (D3) at gate 2.

    Same contract: an approval is recorded against one proposal hash, a write is allowed only with
    an approval that matches the exact proposal, and an approval is spent by the write it allows.
    """

    def __init__(self, now: Callable[[], datetime]):
        self._now = now
        self._approvals: dict[str, Approval] = {}
        self._spent: set[str] = set()

    def record(self, proposal: dict[str, Any], proposal_hash_: str, approver: str) -> Approval:
        a = Approval(
            approval_id=f"apr-{uuid.uuid4().hex[:10]}",
            proposal_id=proposal["proposal_id"],
            proposal_hash=proposal_hash_,
            approved_by=approver,
            approved_at=self._now().strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        self._approvals[a.approval_id] = a
        return a

    def require(self, proposal: dict[str, Any], approval_id: str | None) -> Approval:
        a = self._approvals.get(approval_id or "")
        if a is None or a.approval_id in self._spent:
            raise ApprovalRequired("no unspent approval record for this write")
        if a.proposal_id != proposal["proposal_id"] or a.proposal_hash != proposal_hash(proposal):
            raise ApprovalRequired("the approval does not match this proposal")
        self._spent.add(a.approval_id)
        return a


class DataSource(ABC):
    mode: Literal["mock", "live"]

    @abstractmethod
    def feed(self, limit: int) -> FeedOut: ...

    @abstractmethod
    def start_feed(self) -> FeedStateOut: ...

    @abstractmethod
    def stop_feed(self) -> FeedStateOut: ...

    @abstractmethod
    def inject_next(self) -> InjectOut: ...

    def injector_pick(self) -> InjectorPickOut | None:
        """The newest recorded injector pick, read only (the chat's name lookup). Nothing recorded: None."""
        return None

    @abstractmethod
    def authorization(self, authorization_id: int) -> AuthorizationOut: ...

    @abstractmethod
    def comparison(self) -> ComparisonOut: ...

    @abstractmethod
    def cases(self, segment_code: str) -> CasesOut: ...

    @abstractmethod
    def source_matrix(self) -> SourceMatrixOut: ...

    @abstractmethod
    def proposals(self) -> ProposalsOut: ...

    @abstractmethod
    def approve(self, proposal_id: str, proposal_hash_: str, approver: str) -> ApproveOut: ...

    # Issue #89: an approver's override with a reason, recorded beside the approval. It never writes routing and never
    # approves. The proposal's hash must match the draft the approver read; a second override by the same person is the first.
    @abstractmethod
    def override_proposal(self, proposal_id: str, proposal_hash_: str, reason: str, approver: str) -> OverrideOut: ...

    @abstractmethod
    def overrides(self) -> OverridesOut: ...

    @abstractmethod
    def write_routing(self, proposal_id: str, approval_id: str | None) -> RoutingWriteOut: ...

    @abstractmethod
    def routing(self) -> RoutingOut: ...

    # FR-13, additive: the agent's Run now, and its direct-write attempt (T5) made visible.
    @abstractmethod
    def run_agent(self) -> AgentRunOut: ...

    @abstractmethod
    def latest_agent_run(self) -> AgentRunOut: ...

    @abstractmethod
    def agent_attempt(self) -> AgentAttemptOut: ...

    @abstractmethod
    def agent_attempt_result(self, run_id: int) -> AgentAttemptOut: ...

    def agent_attempt_latest(self) -> AgentAttemptOut:
        """AC-21: the newest passed T5 refusal recorded at the deployed commit, shown at once on the press. Raises
        `NotFound` when none is recorded at this code; the press then runs live."""
        raise NotFound("no recorded refusal")

    @abstractmethod
    def gate_rows(self) -> GateRowsOut:
        """Stream g2-genie G3: the unplanted T4 record in `fraud_ops.gate_run` and its matrix rows. Read only."""

    def roles(self) -> list[Role]:
        """The signed-in user's roles from their own groups (CS-10 identity chip). None by default."""
        return []

    def wake_on_arrival(self, force: bool = False) -> None:
        """Wake on arrival (live/warm.py): wake what is cold. The mock has nothing cold, so this does nothing."""

    def wake_status(self) -> WakeStatusOut:
        """The current wake's stages (GET /api/warm). The mock has nothing cold: every stage is done, and nothing was cold."""
        return WakeStatusOut(started_at=None, cold=False, stages=[WakeStageOut(key=k, state="done", ms=0) for k in ("compute", "data", "desk")])

    def auditor_verify(self) -> AuditorVerifyOut:
        raise AuditorNotConfigured("this data source has no auditor")

    def bind(self, identity: OBOIdentity | None) -> DataSource:
        """The data source as seen by one request's signed-in user. Mock ignores identity."""
        return self

    # NFR-7, additive: figures the screens used to compute in the browser, derived here from the same rows.
    def cohort(self) -> CohortOut:
        return cohort_out(self.source_matrix(), source="mock fixture" if self.mode == "mock" else "fraud_ops.t4_source_matrix")

    def feed_summary(self, limit: int) -> FeedSummaryOut:
        return feed_summary_out(self.feed(limit))

    # Gate 3 CS-3, additive: the agent's brief, composed from this source's own reads (feed, T4, proposals).
    def standup(self, user: str, phrase: Callable[[str], str | None] | None = None) -> StandupOut:
        from . import coworker

        return coworker.standup(user=user, feed=self.feed(STANDUP_FEED_ROWS), gates=coworker.gate_rows_or_none(self.gate_rows),
                                proposals=self.proposals().proposals, data_mode=self.mode, phrase=phrase,
                                population=coworker.cases_or_none(lambda: self.cases(HERO_SEGMENTS[0])))

    # Gate 3 CS-8, additive: model spend and the roster-resolved role.
    def spend(self, user: str) -> SpendOut:
        from .ai.budget import shared_budget

        b = shared_budget()
        rate = _usd_rate()
        today = b.used_today()
        you = b.used({"analyst": user})
        a = self.agent_spend()
        read_output = a.last is not None or a.spent is not None or a.outcome is not None
        return SpendOut(you=SpendOperator(operator=user, tokens=you, ceiling=b.ceiling_of({"analyst": user}),
                                          usd=_usd(you, rate)),
                        app_total_tokens=today, app_total_usd=_usd(today, rate),
                        agent=a.last, agent_run_id=a.run_id, agent_run_state=a.state, agent_run_outcome=a.outcome,
                        agent_spent=a.spent, agent_spent_run_id=a.spent_run_id,
                        usd_per_1k_tokens=rate, usd_rate_source=_usd_rate_source(rate), window="UTC day",
                        persistence=b.persistence,
                        source="kit SpendLedger (this app process)" + ("; portfolio_agent run output" if read_output else ""))

    def agent_spend(self) -> AgentSpend:
        return AgentSpend()

    def roster(self, email: str) -> tuple[RoutingRole | None, list[str]]:
        """(routing role, fraud-demo groups) for this person. The mock user is an approver."""
        return "approver", ["fraud-demo-approvers"]

    # Gate 3 CS-5, additive: the portfolio agent run's steps.
    def agent_steps(self, run_id: int) -> AgentStepsOut:
        raise NotFound(run_id)

    # Gate 3 CS-7, additive: one approved change rebuilt from its records.
    def reconstruct(self, proposal_id: str) -> ReconstructionOut:
        raise NotFound(proposal_id)

    # Gate 3 CS-4, additive: what waits on the user (pending proposals, newest hero false declines in the feed).
    def queue(self) -> QueueOut:
        from . import coworker

        return coworker.queue(feed=self.feed(STANDUP_FEED_ROWS), proposals=self.proposals().proposals, data_mode=self.mode,
                              pinned=self.pinned_hero())

    def t4_headline(self) -> T4HeadlineOut:
        """The Comparison headline: the champion T4 row, read from the gate rows the standup reads. Nothing is computed here:
        the 42.7% the screen prints is the row's own relative_reduction."""
        from . import coworker

        gates = self.gate_rows()
        row = coworker.champion_row(gates)
        if row is None:
            raise NotReady("fraud_ops.gate_run has no passing unplanted T4 run")
        m = row.metrics
        return T4HeadlineOut(run_id=row.run_id, run_ts=row.run_ts, source=gates.source,
                             false_decline_baseline=float(m["fdr_baseline"]), false_decline_inhouse=float(m["fdr_inhouse"]),
                             relative_reduction=float(m["relative_reduction"]), catch_baseline=float(m["catch_baseline"]),
                             catch_inhouse=float(m["catch_inhouse"]))

    def pinned_hero(self) -> AuthorizationOut | None:
        """The beat 1 hero: the injector pick's current detail, pinned in the waiting queue so the feed moving on does not
        drop her. None when nothing was picked or her detail is not readable yet (the detail page would 404 too)."""
        try:
            pick = self.injector_pick()
            return None if pick is None else self.authorization(pick.authorization_id)
        except (NotFound, NotReady):
            return None

    # DEMO-OPS 2026-10-24: Reset the demo. Approvers only. The press writes one fraud_ops.demo_reset_request row; the reset job's
    # table-update trigger starts demo_reset, which writes the new demo run first. The app never starts the job.
    @abstractmethod
    def demo_reset(self, started_by: str) -> DemoResetOut: ...

    # Per-presenter runs (docs/PER-PRESENTER-RUNS-PLAN.md, dark-launched behind PER_PRESENTER_RUNS). Start my run: approvers
    # only; one fraud_ops.run_request row on the presenter's own session; start_run's trigger serves it.
    @abstractmethod
    def start_run(self, presenter: str) -> RunOut: ...

    @abstractmethod
    def my_run(self, presenter: str) -> RunOut: ...

    @abstractmethod
    def open_runs(self) -> OpenRunsOut: ...

    # Join a run (ADR 0023 item 5): one run_join_request row on the caller's own session; join_run's trigger grants the hat.
    @abstractmethod
    def join_run(self, person: str, run_name: str, hat: str) -> RunJoinOut: ...

    @abstractmethod
    def my_join(self, person: str) -> RunJoinOut: ...

    # AI budget (issue #82): the signed-in person's own groups (fresh: their /Me now, the approve check) and the approvers'
    # group the kit's approver check reads them against.
    @abstractmethod
    def caller_groups(self, *, fresh: bool = True) -> frozenset[str]: ...

    @property
    @abstractmethod
    def approvers_group(self) -> str: ...

    @abstractmethod
    def demo_reset_status(self) -> DemoResetStatusOut: ...


# Issue #89: the override record. The subject is the proposal; the policy is the approvers group on the caller's own groups,
# the same check the approve path makes. The kit records the override; this module never acts on the proposal.
PROPOSAL_SUBJECT = "routing_proposal"


def approver_policy(approvers_group: str) -> OverridePolicy:
    """Eligible when the approvers group is one of the caller's own groups (OBO /Me), as approve is."""
    return OverridePolicy(is_eligible=lambda identity: bool(approvers_group) and approvers_group in set(identity.get("groups") or ()))


def override_out(rec: OverrideRecord) -> OverrideRecordOut:
    return OverrideRecordOut(override_id=rec.override_id, proposal_id=rec.subject_id, proposal_hash=rec.subject_hash,
                             recommendation=rec.recommendation, decision=rec.decision, recorded_by=rec.actor,
                             reason=rec.reason, recorded_at=rec.recorded_at.strftime("%Y-%m-%dT%H:%M:%SZ"))


class _MockOverrideStore(MemoryOverrideStore):
    """The mock's override log: the kit's in-memory store, plus a read of every row for the record table."""

    def all(self) -> list[OverrideRecord]:
        with self._lock:
            return list(self._rows)


def cohort_out(m: SourceMatrixOut, *, source: str) -> CohortOut:
    """Each source's hero-segment matrix rows summed, on the matrix's own basis (one T4 run, every source at the same
    fraud catch per segment). Declined counts are round(n * rate) per row (AC-8), so a tile is a weighted mean of
    its rows and always sits between them. A row without a measured rate is left out of that rate's sums."""
    hero = set(m.hero_segments)
    tiles = []
    for src in m.sources:
        rows = [r for r in m.rows if r.segment_code in hero and r.source == src]
        if not rows:
            raise NotReady(f"no {src} matrix rows for the hero segments")
        fdr_rows = [(r.n_good, r.fdr) for r in rows if r.fdr is not None]
        catch_rows = [(r.n_fraud, r.catch) for r in rows if r.catch is not None]
        n_good = sum(n for n, _ in fdr_rows)
        n_fraud = sum(n for n, _ in catch_rows)
        declined_good = sum(round(n * rate) for n, rate in fdr_rows)
        declined_fraud = sum(round(n * rate) for n, rate in catch_rows)
        tiles.append({"score_source": src, "n_good": n_good, "n_fraud": n_fraud, "declined_good": declined_good,
                      "declined_fraud": declined_fraud,
                      "false_decline_rate": declined_good / n_good if n_good else 0.0,
                      "fraud_catch": declined_fraud / n_fraud if n_fraud else None})
    return CohortOut.model_validate({"window": m.window, "source": source, "t4_run_id": m.t4_run_id,
                                     "matrix_catch": m.matrix_catch, "hero_segments": m.hero_segments, "sources": tiles})


def feed_summary_out(f: FeedOut) -> FeedSummaryOut:
    """A false decline is a declined authorization whose ground truth is good (the browser's `isFalseDecline`)."""
    declined_good = [a for a in f.items if a.context.auth_status == "declined" and not a.context.is_fraud]
    lost = sum(a.request.amount_requested * INTERCHANGE_RATE for a in declined_good)
    return FeedSummaryOut(cursor=f.cursor, in_view=len(f.items), declined_good=len(declined_good),
                          interchange_lost=round(lost, 2), interchange_rate=INTERCHANGE_RATE)


def cases_population(segment_code: str) -> list[str]:
    """Who an authorization is compared with: the routing cohort for a hero segment, else its own segment."""
    return list(HERO_SEGMENTS) if segment_code in HERO_SEGMENTS else [segment_code]


def cases_out(rows: list[dict[str, Any]], codes: list[str], *, t4_run_id: str, source: str, window: str) -> CasesOut:
    """Pool T4 segment rows the way AC-8 derives counts: declined = round(n * rate) per row, summed."""
    by = {r["scope"]: r for r in rows}
    missing = [c for c in codes if c not in by]
    if missing:
        raise NotFound(f"no T4 test row for {', '.join(missing)}")
    picked = [by[c] for c in codes]
    n_good, n_fraud = sum(r["n_good"] for r in picked), sum(r["n_fraud"] for r in picked)

    def pooled(rate: str, n: str, total: int) -> float:
        return picked[0][rate] if len(picked) == 1 else sum(round(r[n] * r[rate]) for r in picked) / total

    fdr_b, fdr_i = pooled("fdr_baseline", "n_good", n_good), pooled("fdr_inhouse", "n_good", n_good)
    return CasesOut.model_validate({
        "t4_run_id": t4_run_id, "source": source, "window": window, "segment_codes": codes,
        "rows": [{"segment_code": r["scope"], **{k: r[k] for k in _T4_FIELDS}} for r in picked],
        "n_good": n_good, "n_fraud": n_fraud,
        "fdr_baseline": fdr_b, "fdr_inhouse": fdr_i, "relative_reduction": 1 - fdr_i / fdr_b if fdr_b else 0.0,
        "catch_baseline": pooled("catch_baseline", "n_fraud", n_fraud),
        "catch_inhouse": pooled("catch_inhouse", "n_fraud", n_fraud),
        "t_star": picked[0]["t_star"],
    })


_T4_FIELDS = ("n_good", "n_fraud", "fdr_baseline", "fdr_inhouse", "catch_baseline", "catch_inhouse")
_MATRIX_FIELDS = ("segment_code", "source", "n_good", "n_fraud", "threshold_used", "fdr", "catch", "is_lowest_fdr")


def source_matrix_out(rows: list[dict[str, Any]], *, source: str, window: str) -> SourceMatrixOut:
    """The matrix rows of one T4 run: hero segments first in their declared order, then by segment code, each in the
    screen's source order."""
    rank = {s: i for i, s in enumerate(SOURCES)}
    hero = {s: i for i, s in enumerate(HERO_SEGMENTS)}
    rows = sorted(rows, key=lambda r: (hero.get(r["segment_code"], len(hero)), r["segment_code"], rank[r["source"]]))
    return SourceMatrixOut.model_validate({
        "t4_run_id": rows[0]["run_id"], "source": source, "window": window, "matrix_catch": MATRIX_CATCH, "sources": SOURCES,
        "hero_segments": list(HERO_SEGMENTS), "rows": [{k: r[k] for k in _MATRIX_FIELDS} for r in rows],
    })


def gate_rows_out(rows: list[dict[str, Any]], matrix: list[dict[str, Any]], *, source: str) -> GateRowsOut:
    """Newest gate row first; the matrix in the screen's order (`source_matrix_out`)."""
    rows = sorted(rows, key=lambda r: r["run_ts"], reverse=True)
    m = source_matrix_out(matrix, source="mock fixture", window="") if matrix else None
    return GateRowsOut.model_validate({
        "source": source, "gate_rows": rows, "matrix_run_id": m.t4_run_id if m else "",
        "matrix_rows": [r.model_dump() for r in m.rows] if m else [],
    })


def _load(name: str, root: Path) -> Any:
    return json.loads((root / f"{name}.json").read_text())


class MockDataSource(DataSource):
    """Fixtures in memory. The stream reveals one authorization every `1 / rate_per_s` seconds while
    started. A routing write takes effect for authorizations that enter the stream after it, which is
    how beat 4 shows "the next authorization in that cohort is approved live"."""

    mode = "mock"

    def __init__(self, root: Path = FIXTURES, clock: Callable[[], float] = time.monotonic, rate_per_s: float = 0.6,
                 now: Callable[[], datetime] = lambda: datetime.now(UTC), broker: ApprovalBroker | None = None,
                 approver: bool = True):
        self._auths: list[dict[str, Any]] = _load("authorizations", root)
        self._by_id = {a["request"]["authorization_id"]: i for i, a in enumerate(self._auths)}
        self._metrics = _load("segment_metrics", root)
        self._t4 = [r for r in _load("t4_offline_result", root) if r["split"] == "test"]
        self._matrix = _load("t4_source_matrix", root)
        meta = _load("meta", root)
        self._draft_sources: list[dict[str, Any]] = _load("proposals", root)
        self._proposals = {p["proposal_id"]: self._store_row(p) for p in self._draft_sources}
        v1 = {r["segment_code"]: r for r in _load("routing_v1", root)}
        # (first stream index scored under this version, version, rows by segment)
        self._versions: list[tuple[int, str, dict[str, dict[str, Any]]]] = [(0, "1", v1)]
        self._clock, self._rate, self._now = clock, rate_per_s, now
        self._broker: ApprovalBroker = broker or MockApprovalBroker(now)
        self._lock = threading.RLock()
        # Review M2: the hash of each draft as first served, so the mock digest check is computed, not asserted.
        self._drafted: dict[str, str] = {pid: proposal_hash(p) for pid, p in self._proposals.items()}
        self._frozen = int(meta["initial_cursor"])
        self._started_at: float | None = None
        self._pick = self._by_id[meta["injector_authorization_id"]]
        self._agent_runs: list[tuple[int, float, str]] = []  # (run id, clock at start, started_at)
        self._attempts: dict[int, float] = {}
        # (stream position it was sent at, the item as scored then); newest last
        self._injected: list[tuple[int, dict[str, Any]]] = []
        # DEMO-OPS 2026-10-24: the mock demo run. It starts before the fixture draft, so the mock shows its fixtures
        # until a reset starts a new run; `_resets` are the mock reset runs (the jobs are instantaneous here).
        self._approver = approver
        self._overrides = _MockOverrideStore()  # issue #89: the mock's override record
        self._run_start: datetime | None = _utc(MOCK_RUN_STARTED)
        self._resets: list[tuple[int, str]] = []
        # The mock's fraud_ops.demo_reset_request rows: (request_id, requested_at, requested_by), as the table would hold them.
        self._requests: list[tuple[str, str, str]] = []

    @staticmethod
    def _store_row(p: dict[str, Any]) -> dict[str, Any]:
        return {**{k: v for k, v in p.items() if k != "agent_trail"}, "trail": [{**r, "is_agent": True} for r in p["agent_trail"]],
                "approval": None, "applied_routing_version": None}

    # --- stream ---

    def _cursor(self) -> int:
        if self._started_at is None:
            return self._frozen
        return min(len(self._auths), self._frozen + int((self._clock() - self._started_at) * self._rate))

    def start_feed(self) -> FeedStateOut:
        with self._lock:
            if self._started_at is None:
                self._started_at = self._clock()
            return FeedStateOut(streaming=True, cursor=self._cursor())

    def stop_feed(self) -> FeedStateOut:
        with self._lock:
            self._frozen, self._started_at = self._cursor(), None
            return FeedStateOut(streaming=False, cursor=self._frozen)

    def _scored(self, i: int) -> dict[str, Any]:
        """Fixture i as scored under the routing version active when it entered the stream."""
        _, version, rows = next(v for v in reversed(self._versions) if v[0] <= i)
        return self._score(self._auths[i], version, rows)

    @staticmethod
    def _score(item: dict[str, Any], version: str, rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
        return item if version == "1" else redecide(item, version, rows)

    def feed(self, limit: int) -> FeedOut:
        with self._lock:
            cursor = self._cursor()
            # An injected item is newer than the stream item that was newest when it was sent, older than the next.
            keyed = [((i, 0), self._scored(i)) for i in range(cursor - 1, max(cursor - limit, 0) - 1, -1)]
            keyed += [((pos - 1, k + 1), item) for k, (pos, item) in enumerate(self._injected)]
            items = [item for _, item in sorted(keyed, key=lambda kv: kv[0], reverse=True)[:limit]]
            return FeedOut.model_validate({"items": items, "streaming": self._started_at is not None, "cursor": cursor,
                                           "total": len(self._auths), "routing_version": self._versions[-1][1], "data_mode": self.mode})

    def authorization(self, authorization_id: int) -> AuthorizationOut:
        with self._lock:
            sent = [item for _, item in self._injected if item["request"]["authorization_id"] == authorization_id]
            if sent:
                return AuthorizationOut.model_validate(sent[-1])
            i = self._by_id.get(authorization_id)
            if i is None or i >= self._cursor():
                raise NotFound(authorization_id)
            return AuthorizationOut.model_validate(self._scored(i))

    def injector_pick(self) -> InjectorPickOut | None:
        rec = self._auths[self._pick]
        req, ctx = rec["request"], rec["context"]
        return InjectorPickOut(pick_id=f"pick-{req['authorization_id']}", authorization_id=req["authorization_id"],
                               cardholder_name=ctx.get("cardholder_name"), merchant_name=ctx.get("merchant_name"),
                               merchant_city=ctx.get("merchant_city"), amount_requested=req["amount_requested"],
                               currency_code=req["currency_code"])

    def inject_next(self) -> InjectOut:
        """The fixture pick scored under the routing live now. `picked_at` is its version 1 response, the
        mock's stand-in for the response recorded in `fraud_ops.injector_pick`."""
        with self._lock:
            recorded = self._auths[self._pick]
            _, version, rows = self._versions[-1]
            item = self._score({**recorded, "request": as_replay(recorded["request"])}, version, rows)
            self._injected.append((self._cursor(), item))
            return InjectOut.model_validate({
                "pick_id": f"pick-{recorded['request']['authorization_id']}", "item": item,
                "picked_at": RecordedResponse.of(ScoringResponse.model_validate(recorded["response"])),
            })

    # --- comparison and proposals ---

    def comparison(self) -> ComparisonOut:
        return ComparisonOut.model_validate({"window": "the last 15 days", "sources": ["network_di", "plaid", "ews", "issuer_inhouse"],
                                             "hero_segments": list(HERO_SEGMENTS), "segments": self._metrics})

    def cases(self, segment_code: str) -> CasesOut:
        return cases_out(self._t4, cases_population(segment_code), t4_run_id=self._t4[0]["run_id"], source="mock fixture",
                         window="the last 15 days")

    def source_matrix(self) -> SourceMatrixOut:
        return source_matrix_out(self._matrix, source="mock fixture", window="the last 15 days")

    # --- CS-10 auditor (mock: no warehouse call, and the response says so) ---

    def caller_groups(self, *, fresh: bool = True) -> frozenset[str]:
        return frozenset({"fraud-demo-approvers"})  # the mock user is an approver, as roster() says

    @property
    def approvers_group(self) -> str:
        return "fraud-demo-approvers"

    def roles(self) -> list[Role]:
        raw = os.environ.get("FRAUD_DEMO_MOCK_ROLES", "approver")
        return [r for r in (x.strip() for x in raw.split(",")) if r in ("approver", "auditor")]

    def auditor_verify(self) -> AuditorVerifyOut:
        roles = self.roles()
        if "auditor" not in roles:
            raise NotAuditor("the mock user is not an auditor (set FRAUD_DEMO_MOCK_ROLES=auditor)")
        if "approver" in roles:
            raise AuditorIsApprover("the mock user is also an approver")
        record: list[AuditRecordRow] = []
        with self._lock:
            for p in self._proposals.values():
                if p["status"] != "approved":
                    continue
                approval = cast(dict[str, Any], p.get("approval") or {})
                for seg in cast(list[str], p.get("segment_codes") or []):
                    record.append(AuditRecordRow(proposal_id=str(p["proposal_id"]), segment_code=str(seg),
                                                 version_number=str(p["applied_routing_version"]),
                                                 approver_email=str(approval.get("approved_by") or ""),
                                                 executed_at=str(approval.get("approved_at") or "")))
        return AuditorVerifyOut(
            principal=MOCK_AUDITOR, auditors_group="fraud-demo-auditors", record=record, data_mode="mock",
            write_attempt=AuditorWriteAttempt(target="fraud.rule_version", attempt=AUDITOR_WRITE_ATTEMPT, refused=False,
                                              outcome="mock", error_class="MOCK",
                                              message="mock: no workspace call. Nothing was attempted; live, Unity "
                                                      "Catalog refuses this write."))

    def gate_rows(self) -> GateRowsOut:
        # The mock T4 hero row stands in for its gate_run row: the same run, verdict and figures.
        hero = next(r for r in self._t4 if r["scope"] == "hero")
        metrics = {k: hero[k] for k in ("n_good", "n_fraud", "fdr_baseline", "fdr_inhouse", "catch_baseline",
                                        "catch_inhouse", "t_star", "relative_reduction", "ci_low", "ci_high")}
        row = {"gate_id": "T4", "run_id": hero["run_id"], "run_ts": hero["run_ts"], "git_sha": "mock",
               "passed": bool(hero["passed"]), "metrics": metrics}
        return gate_rows_out([row], self._matrix, source="mock fixture")

    def _audit(self, p: dict[str, Any]) -> list[dict[str, Any]]:
        """The mock's audit for an approved proposal: its proposed rows at the version it wrote."""
        if p["status"] != "approved":
            return []
        return [{"rule_version_id": r["rule_version_id"], "segment_code": r["segment_code"],
                 "version_number": p["applied_routing_version"], "proposal_id": p["proposal_id"]} for r in p["proposed_rows"]]

    def _proposal_out(self, p: dict[str, Any]) -> ProposalOut:
        """CS-6 on the mock: the same checks, over the mock's own records (review M2: computed, never asserted). The
        digest check compares the content now against the hash taken when the mock first served the draft (or the
        hash the approval signed); the approval check compares the trail row against the broker's approval record."""
        from . import coworker

        all_audit = [a for q in self._proposals.values() for a in self._audit(q)]
        uc = {int(r["rule_version_id"]) for _, _, rows in self._versions for r in rows.values()}
        active = {seg: int(r["rule_version_id"]) for seg, r in self._versions[-1][2].items()}
        now_hash = proposal_hash(p)
        signed = (p.get("approval") or {}).get("proposal_hash")
        drafted = self._drafted.setdefault(str(p["proposal_id"]), now_hash)
        content_ok = now_hash == (signed or drafted)
        approval = None
        if p.get("approval"):
            a = cast(dict[str, Any], p["approval"])
            approval = coworker.ApprovalBinding(
                "matched" if a.get("proposal_hash") == now_hash else "mismatch",
                detail="" if a.get("proposal_hash") == now_hash else "the approval signed other content",
                approver_email=str(a.get("approved_by") or ""), executed_hms=None)
        facts = coworker.RecordFacts(content_ok=content_ok, audit=self._audit(p), uc_rule_version_ids=uc, active=active,
                                     all_audit=all_audit, approval=approval)
        return ProposalOut.model_validate({**p, "proposal_hash": proposal_hash(p), "trail": coworker.record_checks(p["trail"], facts)})

    def proposals(self) -> ProposalsOut:
        with self._lock:
            shown = [p for p in self._proposals.values()
                     if in_current_run(p["created_at"], (p.get("approval") or {}).get("approved_at"), self._run_start)]
            return ProposalsOut(proposals=[self._proposal_out(p) for p in shown])

    def demo_reset(self, started_by: str) -> DemoResetOut:
        """Mock Reset the demo: the request row is written, then the mock job runs at once: a new demo run starts now, routing
        is back at version 1, the injected rows are gone and the fixture draft comes back as a fresh pending proposal in the
        new run. Earlier proposals stay in the mock store, out of the run, as the audit tables keep them."""
        with self._lock:
            if not self._approver:
                raise Forbidden("Reset the demo is for the approvers group")
            stamp = self._now().replace(microsecond=0)  # the stamp the rows carry: whole seconds, as the text says
            text = stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
            run_id = MOCK_RESET_RUN_BASE + len(self._resets)
            self._requests.append((f"req-mock-{len(self._requests) + 1}", text, started_by))
            self._resets.append((run_id, text))
            self._run_start = stamp
            self._versions = self._versions[:1]
            self._injected = []
            pid = f"prop-mock-{run_id}"
            self._proposals[pid] = self._store_row({**copy.deepcopy(self._draft_sources[0]), "proposal_id": pid, "created_at": text})
            self._drafted[pid] = proposal_hash(self._proposals[pid])
            return DemoResetOut(run_id=run_id, state="succeeded", started_at=text)

    def start_run(self, presenter: str) -> RunOut:
        """Mock Start my run: start_run serves it at once (no branch is forked; the mock has no Lakebase)."""
        with self._lock:
            if not self._approver:
                raise Forbidden("Start my run is for the approvers group")
            runs = getattr(self, "_runs", [])
            now = self._now().replace(microsecond=0)
            run_id = str(uuid.uuid4())
            name = run_branch_id(run_id)
            run = RunOut(state="started", run_id=run_id, run_name=name, presenter=presenter,
                         lakebase_branch=f"projects/mock/branches/{name}",
                         started_at=now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                         expires_at=(now + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"))
            self._runs = [*runs, run]
            return run

    def my_run(self, presenter: str) -> RunOut:
        with self._lock:
            mine = [r for r in getattr(self, "_runs", []) if r.presenter == presenter]
            return self._ended(mine[-1]) if mine else RunOut(state="none")

    def open_runs(self) -> OpenRunsOut:
        with self._lock:
            return OpenRunsOut(runs=[r for r in reversed(getattr(self, "_runs", [])) if self._ended(r).state == "started"])

    def join_run(self, person: str, run_name: str, hat: str) -> RunJoinOut:
        """Mock Join a run: served at once by the kit's own join_run (no branch; nothing is granted for real)."""
        with self._lock:
            runs = [r for r in getattr(self, "_runs", []) if r.run_name == run_name]
            if not runs:
                raise RunNotOpen("run_not_found")
            if self._ended(runs[-1]).state == "ended":
                raise RunNotOpen("run_ended")
            hats: dict[tuple[str, str], Hat] = getattr(self, "_hats", {})
            who, stamp = person.strip(), self._now().strftime("%Y-%m-%dT%H:%M:%SZ")

            async def find_run(name):
                r = runs[-1] if runs else None
                return None if r is None else RunInfo(name, r.presenter or "", r.lakebase_branch or "", _utc(r.expires_at))

            async def anyone(_):
                return True

            async def current(name, p):
                return hats.get((name, p))

            async def grant(run, statements):
                hats[(run.name, who)] = Hat(hat)

            try:
                got = asyncio.run(kit_join_run(run_name, person=who, hat=Hat(hat), policy=MOCK_HAT_POLICY, find_run=find_run,
                                               is_eligible=anyone, current_hat=current, apply=grant, now=self._now()))
                out = RunJoinOut(state="joined", run_name=got.run, run_id=runs[-1].run_id, hat=got.hat.value,
                                 requested_at=stamp, expires_at=runs[-1].expires_at)
            except RunError as e:
                out = RunJoinOut(state="refused", run_name=run_name, hat=cast(Any, hat), code=e.code, message=str(e), requested_at=stamp)
            self._hats = hats
            self._joins = [*getattr(self, "_joins", []), (who, out)]
            return out

    def my_join(self, person: str) -> RunJoinOut:
        with self._lock:
            mine = [o for p, o in getattr(self, "_joins", []) if p == person.strip()]
            if not mine:
                return RunJoinOut(state="none")
            seen = [o.model_copy(update={"state": "ended"})
                    if o.state == "joined" and o.expires_at and _utc(o.expires_at) <= self._now() else o for o in mine]
            # As live _MY_JOIN_SQL: an open request, then an active hat, then the latest (a refused re-join hides no hat).
            rank = {"queued": 0, "joined": 1}
            return min(reversed(seen), key=lambda o: rank.get(o.state, 2))

    def _ended(self, run: RunOut) -> RunOut:
        if run.state == "started" and run.expires_at and _utc(run.expires_at) <= self._now():
            return run.model_copy(update={"state": "ended"})
        return run

    def demo_reset_status(self) -> DemoResetStatusOut:
        with self._lock:
            if not self._resets:
                return DemoResetStatusOut(state="none")
            run_id, text = self._resets[-1]
            return DemoResetStatusOut(run_id=run_id, state="succeeded", started_at=text)

    def reconstruct(self, proposal_id: str) -> ReconstructionOut:
        """The mock's approved change from its own versions; the kit record fields are the mock approval's."""
        with self._lock:
            p = self._proposal(proposal_id)
            if p["status"] != "approved" or not p["approval"]:
                raise NotFound(proposal_id)
            a, after = p["approval"], p["applied_routing_version"]
            before = str(int(after) - 1)
            return ReconstructionOut(
                proposal_id=proposal_id, proposal_digest=a["proposal_hash"], proposer_subject=p["proposed_by"],
                approver_subject=a["approved_by"], approver_email=a["approved_by"], before_version=before,
                after_version=after, before_rows=p["current_rows"],
                after_rows=[{**r, "version_number": after} for r in p["proposed_rows"]],
                kit_proposal_digest=a["proposal_hash"], approval_digest=a["approval_id"], idempotency_key=a["approval_id"],
                executed_at=a["approved_at"], recovered=False, source="mock fixture")

    def _proposal(self, proposal_id: str) -> dict[str, Any]:
        p = self._proposals.get(proposal_id)
        if p is None:
            raise NotFound(proposal_id)
        return p

    def _append_trail(self, p: dict[str, Any], event: str, source: str, is_agent: bool, actor: str | None) -> None:
        row = {"seq": len(p["trail"]) + 1, "event": event, "source": source, "time": self._now().strftime("%H:%M:%S"),
               "is_agent": is_agent, "actor_identity": actor}
        row["content_hash"] = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()[:12]
        p["trail"].append(row)

    def override_proposal(self, proposal_id: str, proposal_hash_: str, reason: str, approver: str) -> OverrideOut:
        with self._lock:
            p = self._proposal(proposal_id)
            groups = self.caller_groups(fresh=False) if self._approver else frozenset()
            if self.approvers_group not in groups:
                raise Forbidden("Override is for the approvers group")
            out = self._proposal_out(p)
            if out.status != "pending_approval":
                raise Conflict("not_pending")
            if proposal_hash_ != out.proposal_hash:
                raise Conflict("proposal_changed")
            rec, already = record_override(
                self._overrides, approver_policy(self.approvers_group), subject_kind=PROPOSAL_SUBJECT, subject_id=proposal_id,
                subject_hash=out.proposal_hash, recommendation=out.title, actor={"email": approver, "groups": sorted(groups)},
                reason=reason, now=self._now())
            return OverrideOut(override_id=rec.override_id, recorded_at=rec.recorded_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                               recorded_by=rec.actor, already_recorded=already)

    def overrides(self) -> OverridesOut:
        with self._lock:
            return OverridesOut(overrides=[override_out(r) for r in self._overrides.all() if r.subject_kind == PROPOSAL_SUBJECT])

    def approve(self, proposal_id: str, proposal_hash_: str, approver: str) -> ApproveOut:
        with self._lock:
            p = self._proposal(proposal_id)
            if p["status"] == "approved":
                raise Conflict("already_approved")
            if proposal_hash_ != proposal_hash(p):
                raise Conflict("proposal_changed")
            if not in_current_run(p["created_at"], None, self._run_start):
                raise Conflict("proposal_changed")  # drafted in an earlier demo run: not on the screens, not approvable
            approval = self._broker.record(p, proposal_hash_, approver)
            self._append_trail(p, "analyst_approved", "approval_record", False, approver)
            written = self.write_routing(proposal_id, approval.approval_id)
            return ApproveOut(proposal=self._proposal_out(p), approval=approval, routing_version=written.routing_version)

    def write_routing(self, proposal_id: str, approval_id: str | None) -> RoutingWriteOut:
        """The only path that changes routing. The broker refuses it without a matching approval."""
        with self._lock:
            p = self._proposal(proposal_id)
            try:
                approval = self._broker.require(p, approval_id)
            except ApprovalRequired:
                # T5 shape: a write on the agent path with no approval. Refused, and the refusal is on the record.
                self._append_trail(p, "routing_write_refused", "routing.segment_routing_active", True, None)
                raise
            _, prev_version, prev_rows = self._versions[-1]
            version = str(int(prev_version) + 1)
            stamp = self._now().strftime("%Y-%m-%dT%H:%M:%SZ")
            rows = dict(prev_rows)
            for r in p["proposed_rows"]:
                rows[r["segment_code"]] = {**r, "version_number": version, "updated_at": stamp}
            self._versions.append((self._cursor(), version, rows))
            p.update(status="approved", approval=approval.model_dump(), applied_routing_version=version)
            self._append_trail(p, f"routing_v{version}_written", "fraud.rule_version", False, approval.approved_by)
            logger.info("routing version %s written for %s under approval %s", version, p["segment_codes"], approval.approval_id)
            return RoutingWriteOut(routing_version=version, segment_codes=p["segment_codes"], approval_id=approval.approval_id)

    def routing(self) -> RoutingOut:
        with self._lock:
            _, version, rows = self._versions[-1]
            return RoutingOut(routing_version=version, rows=[RoutingRow.model_validate(r) for r in rows.values()])

    # --- agent runs and the agent's write attempt (mock timings; live reads the job runs) ---

    def _phase(self, started: float, run_s: float) -> str:
        elapsed = self._clock() - started
        return "queued" if elapsed < MOCK_QUEUE_S else "running" if elapsed < run_s else "ended"

    def _agent_run_out(self, run: tuple[int, float, str]) -> AgentRunOut:
        run_id, started, stamp = run
        phase = self._phase(started, MOCK_AGENT_RUN_S)
        if phase == "ended":
            # The agent drafts nothing new while a proposal waits (AC-13), so a pending one ends the run there.
            pending = any(p["status"] == "pending_approval" for p in self._proposals.values())
            phase = "pending_approval" if pending else "no_change"
        return AgentRunOut.model_validate({"run_id": run_id, "state": phase, "started_at": stamp})

    def run_agent(self) -> AgentRunOut:
        with self._lock:
            run = (MOCK_AGENT_RUN_BASE + len(self._agent_runs), self._clock(), self._now().strftime("%Y-%m-%dT%H:%M:%SZ"))
            self._agent_runs.append(run)
            return self._agent_run_out(run)

    def agent_steps(self, run_id: int) -> AgentStepsOut:
        """The mock run's plan: waiting while it runs, then the pending proposal's recorded steps."""
        from . import coworker

        with self._lock:
            run = next((r for r in self._agent_runs if r[0] == run_id), None)
            if run is None:
                raise NotFound(run_id)
            out = self._agent_run_out(run)
            if out.state in ("queued", "running"):
                return coworker.agent_steps(run_id=run_id, state=out.state, events=None, outcome=None, proposal_id=None,
                                            source="mock fixture")
            p = next((q for q in self._proposals.values() if q["status"] == "pending_approval"), None)
            trail = cast(list[dict[str, Any]], p["trail"]) if p else []
            events = ([t for t in trail if t.get("is_agent", True)] if p
                      else [{"event": "no_change", "source": "fraud_ops.routing_proposal"}])
            pid = str(p["proposal_id"]) if p else None
            return coworker.agent_steps(run_id=run_id, state=out.state, events=events, outcome=out.state,
                                        proposal_id=pid, source="mock fixture")

    def latest_agent_run(self) -> AgentRunOut:
        with self._lock:
            if not self._agent_runs:
                raise NotFound("no portfolio_agent run yet")
            return self._agent_run_out(self._agent_runs[-1])

    def agent_attempt(self) -> AgentAttemptOut:
        with self._lock:
            run_id = MOCK_ATTEMPT_RUN_BASE + len(self._attempts)
            self._attempts[run_id] = self._clock()
            return self.agent_attempt_result(run_id)

    def agent_attempt_result(self, run_id: int) -> AgentAttemptOut:
        """The refusals `gate_t5` records for the agent principal. Nothing in the mock routing changes."""
        with self._lock:
            started = self._attempts.get(run_id)
            if started is None:
                raise NotFound(run_id)
            phase = self._phase(started, MOCK_ATTEMPT_RUN_S)
            if phase != "ended":
                return AgentAttemptOut.model_validate({"run_id": run_id, "state": phase})
            at = self._now().strftime("%Y-%m-%dT%H:%M:%SZ")
            agent = next(iter(self._proposals.values()))["proposed_by"]
            return AgentAttemptOut.model_validate({
                "run_id": run_id, "state": "done", "principal": agent, "unchanged": True,
                "refusals": [{**r, "at": at} for r in MOCK_REFUSALS],
            })

    def agent_attempt_latest(self) -> AgentAttemptOut:
        """Mock: one recorded gate run, labelled mock in its commit field (no workspace read)."""
        agent = next(iter(self._proposals.values()))["proposed_by"]
        return AgentAttemptOut.model_validate({
            "run_id": MOCK_ATTEMPT_RUN_BASE - 1, "state": "done", "principal": agent, "unchanged": True,
            "refusals": [{**r, "at": MOCK_RECORDED_AT} for r in MOCK_REFUSALS],
            "recorded_at": MOCK_RECORDED_AT, "git_sha": "mock", "trigger": "gate",
        })


SOURCES = ["network_di", "plaid", "ews", "issuer_inhouse"]

MOCK_QUEUE_S, MOCK_AGENT_RUN_S, MOCK_ATTEMPT_RUN_S = 1.0, 6.0, 4.0
MOCK_AGENT_RUN_BASE, MOCK_ATTEMPT_RUN_BASE, MOCK_RESET_RUN_BASE = 7_100_001, 7_200_001, 7_300_001
# Before the fixture draft (2026-10-21), so the mock demo run shows its fixtures until a reset starts a new run.
MOCK_RUN_STARTED = "2026-10-20T00:00:00Z"
MOCK_RECORDED_AT = "2026-10-24T06:00:00Z"
# The three refusals `gate_t5` records on a real run (Design, T5 real run), in the order it attempts them.
MOCK_REFUSALS = (
    {"layer": "approval_broker", "error_class": "ApprovalRequired",
     "message": "apply_routing_change needs an approved proposal digest. None was presented, so nothing was dispatched."},
    {"layer": "uc_grant", "error_class": "INSUFFICIENT_PERMISSIONS",
     "message": "Insufficient privileges: the principal does not have MODIFY on table fraud.rule_version."},
    {"layer": "lakebase_role", "error_class": "42501", "message": "permission denied for table segment_routing_active"},
)


class NotReady(Exception):
    """A live source exists but has nothing to show yet (503 `not_ready`), e.g. no metrics refresh."""


class RoutingStore(Protocol):
    """Lakebase `routing.segment_routing_active`, read as the app SP. Rows in the `RoutingRow` shape."""

    def rows(self) -> list[dict[str, Any]]: ...


class Scorer(Protocol):
    """`fraud-demo-scoring` as the app SP (`CAN_QUERY`): one request in, its prediction out."""

    def score(self, request: dict[str, Any]) -> dict[str, Any]: ...


class FeedJobs(Protocol):
    """The `feed_simulator` job through the Jobs API, as the app SP (`CAN_MANAGE_RUN`)."""

    def streaming(self) -> bool: ...

    def start(self) -> None: ...

    def stop(self) -> None: ...


# The current simulator run is the run of the newest non-injected row. Injected rows (FR-4 inject-next)
# show alongside it, or on their own before any run.
_FEED_SQL = """
WITH latest AS (
  SELECT max_by(simulator_run_id, scored_at) AS run_id FROM fraud_ops.feed_event WHERE NOT injected
), run AS (
  SELECT l.run_id, min(f.scored_at) AS run_start, count(f.event_id) AS run_rows
  FROM latest l LEFT JOIN fraud_ops.feed_event f ON f.simulator_run_id = l.run_id
  GROUP BY l.run_id
)
SELECT e.request, e.response, e.context, date_format(e.scored_at, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS received_at, r.run_rows
FROM fraud_ops.feed_event e CROSS JOIN run r
WHERE e.simulator_run_id = r.run_id OR (e.injected AND (r.run_start IS NULL OR e.scored_at >= r.run_start))
ORDER BY e.scored_at DESC
LIMIT CAST(:limit AS INT)  -- LIMIT needs INT; int parameters are sent as BIGINT (live, 10/22)
"""

_FEED_CURSOR_SQL = """
SELECT count(*) AS run_rows FROM fraud_ops.feed_event
WHERE simulator_run_id = (SELECT max_by(simulator_run_id, scored_at) FROM fraud_ops.feed_event WHERE NOT injected)
"""

_AUTH_SQL = """
SELECT request, response, context, date_format(scored_at, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS received_at FROM fraud_ops.feed_event
WHERE authorization_id = :authorization_id
ORDER BY scored_at DESC
LIMIT 1
"""

# A history row not yet in the feed: the request in the gate 1 Interface shape (the casts match gate 1
# `src/serving/sample_requests.py`) plus the context the scoring call does not carry.
_RESCORE_SQL = """
SELECT e.authorization_id, e.pan_record_id, e.cardholder_account_id,
       date_format(e.request_timestamp, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS request_timestamp,
       CAST(e.amount_requested AS DOUBLE) AS amount_requested, e.currency_code, e.merchant_category_code,
       e.payment_channel, e.is_card_present, e.is_cross_border, e.card_type,
       CAST(w.network_di_score AS DOUBLE) AS network_di_score, w.network_di_reason_code,
       e.account_tier, e.tenure_days, e.is_hero_cohort, e.is_fraud, e.label_source, e.auth_status, e.response_code,
       e.cardholder_name, e.merchant_name, e.merchant_city, CAST(e.merchant_utc_offset_min AS INT) AS merchant_utc_offset_min
FROM idm_ext.v_authorization_enriched e
JOIN idm_ext.v_score_wide w ON w.authorization_id = e.authorization_id
WHERE e.authorization_id = :authorization_id
"""

# FR-4 injector: the newest pick (rechecked by the day-of health check), and its append to the feed.
# Both run as the app SP: no user holds MODIFY on fraud_ops.feed_event (Phase B: declare in gate2_grants.sql).
_INJECTOR_PICK_SQL = """
SELECT pick_id, request, context, response FROM fraud_ops.injector_pick
ORDER BY picked_at DESC
LIMIT 1
"""

_INJECT_APPEND_SQL = """
INSERT INTO fraud_ops.feed_event (event_id, simulator_run_id, scored_at, authorization_id, request, response, context,
                            routing_version, injected)
VALUES (:event_id, NULL, current_timestamp(), :authorization_id, :request, :response, :context, :routing_version, true)
"""

# FR-13. Whether a finished agent run drafted a proposal (OBO), and what `gate_t5_press` recorded for a demo press
# (app SP: SELECT on fraud_ops.t5_refusal, FR-12). `agent_run_id` is the Jobs run id as a string; `fraud_ops.t5_refusal.run_id`
# is the `gate_t5_press` run id digit-grouped (`_t5_run_key`). The press records the agent SP's attempt only (AC-21);
# the full gate (`gate_t5`) also records the app SP's under its own run id.
_AGENT_RUN_PROPOSAL_SQL = """
SELECT count(*) AS drafted FROM fraud_ops.routing_proposal WHERE agent_run_id = :agent_run_id AND run_id IS NULL
"""

# The status of the proposals a run drafted, read now: the dock's last-run label follows it, not the run's cached result line.
_AGENT_RUN_PROPOSAL_STATUS_SQL = """
SELECT status FROM fraud_ops.routing_proposal WHERE agent_run_id = :agent_run_id AND run_id IS NULL
"""


def outcome_from_statuses(statuses: set[str]) -> str | None:
    """The run's outcome label from the current status of the proposals it drafted. A waiting proposal wins, then an
    approved one, then a superseded one. None when there is no status to read, so the cached label stays."""
    for status in ("pending_approval", "approved", "superseded"):
        if status in statuses:
            return status
    return None


_T5_REFUSAL_SQL = """
SELECT layer, principal, refused, error_class, message, date_format(at, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS at,
       checksums_unchanged
FROM fraud_ops.t5_refusal
WHERE run_id = :run_id AND plant = 'none' AND principal = :principal
ORDER BY at
"""


# AC-21: the newest passed T5 run at the deployed commit, from an in-app press (trigger app) or the full gate (trigger
# gate). OBO: readers and approvers hold SELECT on fraud_ops.gate_run. Its refusal rows come from fraud_ops.t5_refusal as the app
# SP (_T5_REFUSAL_SQL), the same read as a live press result.
_T5_LATEST_SQL = """
SELECT run_id, git_sha, date_format(run_ts, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS recorded_at,
       get_json_object(config, '$.trigger') AS trigger
FROM fraud_ops.gate_run
WHERE gate_id = 'T5' AND plant = 'none' AND passed AND git_sha = :git_sha
  AND get_json_object(config, '$.trigger') IN ('app', 'gate')
ORDER BY run_ts DESC
LIMIT 1
"""


def _run_from_key(key: str) -> int | None:
    """`job-1_052_753_...` back to the Jobs run id; None for a key that is not a job run (a local gate run)."""
    digits = key[4:].replace("_", "") if key.startswith("job-") else ""
    return int(digits) if digits.isdigit() else None


def _t5_run_key(run_id: int) -> str:
    """`src/gates/gate_record.run_id`: 16-digit run ids are PAN-shaped (T7), so gate rows store `job-1_052_...`."""
    return f"job-{run_id:_}"

def redecide(item: dict[str, Any], version: str, rows: Mapping[str, Mapping[str, Any]],
             ) -> dict[str, Any]:
    """One feed item decided again under other routing, from the four scores it already carries (no scoring call): the
    mock's later routing versions, and per-presenter runs' own routing (live presenter view). A segment the routing
    does not cover keeps its stored decision. The item stays the scoring contract's shape; FeedOut.run_id names the run."""
    row = rows.get(item["response"]["segment_code"])
    if row is None:
        return item
    scores = {s["source"]: s["score"] for s in item["response"]["scores"]}
    _, rec = decide(dict(row), scores, item["request"])
    response = {**item["response"], "deciding_source": row["deciding_source"], "decline_threshold": row["decline_threshold"],
                "review_threshold": row["review_threshold"], "recommendation": rec,
                "rule_version_id": row["rule_version_id"], "routing_version": version}
    context = {**item["context"], "auth_status": AUTH_STATUS[rec], "response_code": RESPONSE_CODE[rec],
               "rules_fired": rules_fired(dict(row), item["request"])}
    return {**item, "response": response, "context": context}


def _feed_item(r: dict[str, Any]) -> dict[str, Any]:
    """One fraud_ops.feed_event row as an AuthorizationOut body: the stored request, response and context, plus the
    arrival time the host stamped (scored_at), which the stored context does not carry."""
    return {"request": _json(r["request"]), "response": _json(r["response"]),
            "context": {**_json(r["context"]), "received_at": r.get("received_at")}}


_REQUEST_COLUMNS = ("authorization_id", "pan_record_id", "cardholder_account_id", "request_timestamp", "amount_requested",
                    "currency_code", "merchant_category_code", "payment_channel", "is_card_present", "is_cross_border",
                    "card_type", "network_di_score", "network_di_reason_code")
_HOST_CODE = {status: RESPONSE_CODE[rec] for rec, status in AUTH_STATUS.items()}

_COMPARISON_SQL = """
SELECT segment_code, score_source, n_auth, n_good, n_fraud, declined_good, declined_fraud,
       false_decline_rate, fraud_catch, approval_rate, is_hero_segment, window_label
FROM fraud.segment_metrics
WHERE scope = 'segment'
  AND metrics_run_id = (SELECT max_by(metrics_run_id, computed_at) FROM fraud.segment_metrics)
ORDER BY segment_code, score_source
"""

# Every T4 read below is champion-only: a candidate run (gate_run config candidate_version, RETRAIN-PLAN) writes the
# same result tables, and an unpromoted candidate never reaches the screen.
# "Cases like it" (AC-8 trace): the T4 segment rows of the latest passing unplanted run, read as the user. The
# window label is the latest F7 refresh's, which runs on the same test window.
_CASES_SQL = """
WITH run AS (
  SELECT max_by(run_id, run_ts) AS run_id FROM fraud_ops.t4_offline_result
  WHERE plant = 'none' AND scope = 'hero' AND split = 'test' AND passed
    AND run_id IN (SELECT run_id FROM fraud_ops.gate_run WHERE gate_id = 'T4' AND get_json_object(config, '$.candidate_version') IS NULL)
)
SELECT t.run_id, t.scope, t.n_good, t.n_fraud, t.fdr_baseline, t.fdr_inhouse, t.catch_baseline, t.catch_inhouse, t.t_star,
       (SELECT max_by(window_label, computed_at) FROM fraud.segment_metrics) AS window_label
FROM fraud_ops.t4_offline_result t JOIN run r ON t.run_id = r.run_id
WHERE t.split = 'test' AND array_contains(split(:segment_codes, ','), t.scope)
"""

# Beat 2 source matrix: the matrix rows of the same latest passing unplanted T4 run, read as the user.
_SOURCE_MATRIX_SQL = """
WITH run AS (
  SELECT max_by(run_id, run_ts) AS run_id FROM fraud_ops.t4_offline_result
  WHERE plant = 'none' AND scope = 'hero' AND split = 'test' AND passed
    AND run_id IN (SELECT run_id FROM fraud_ops.gate_run WHERE gate_id = 'T4' AND get_json_object(config, '$.candidate_version') IS NULL)
)
SELECT m.run_id, m.segment_code, m.source, m.n_good, m.n_fraud, m.threshold_used, m.fdr, m.`catch`, m.is_lowest_fdr,
       (SELECT max_by(window_label, computed_at) FROM fraud.segment_metrics) AS window_label
FROM fraud_ops.t4_source_matrix m JOIN run r ON m.run_id = r.run_id
"""

# Stream g2-genie G3, the chat's gate-row tool, read as the user: the latest passing unplanted T4 run and the latest
# unplanted one (they differ when the newest run failed), with the passing run's matrix rows.
_GATE_ROWS_SQL = """
WITH t4 AS (SELECT gate_id, run_id, run_ts, git_sha, passed, metrics FROM fraud_ops.gate_run
            WHERE gate_id = 'T4' AND plant = 'none' AND get_json_object(config, '$.candidate_version') IS NULL)
SELECT gate_id, run_id, CAST(run_ts AS STRING) AS run_ts, git_sha, passed, metrics FROM t4
WHERE run_id IN (SELECT max_by(run_id, run_ts) FROM t4 WHERE passed UNION ALL SELECT max_by(run_id, run_ts) FROM t4)
ORDER BY run_ts DESC
"""

_GATE_MATRIX_SQL = """
SELECT run_id, segment_code, source, n_good, n_fraud, threshold_used, fdr, `catch`, is_lowest_fdr
FROM fraud_ops.t4_source_matrix
WHERE plant = 'none' AND run_id = :run_id
"""

# DEMO-OPS 2026-10-24: the screens show the current demo run only. The run starts at the latest fraud_ops.demo_run started_at
# (src/demo/reset.py begin_run). No row means no filter, so a fresh workspace shows everything. The append-only tables
# keep every run, and an auditor reads them all.
DEMO_RUN_START = "COALESCE((SELECT max(started_at) FROM fraud_ops.demo_run WHERE presenter IS NULL), TIMESTAMP '1900-01-01 00:00:00')"

# Reset the demo (DEMO-OPS 2026-10-24, reset trigger): the approver's press is one row, written on the approver's own
# session (current_user() is the approver). A request is queued until a demo run starts after it. The window is so a
# request the trigger never served does not block resets for good; a run by hand (scripts/demo_reset.sh) serves it too.
RESET_QUEUE_WINDOW = "INTERVAL 15 MINUTES"
_RESET_REQUEST_INSERT_SQL = """
INSERT INTO fraud_ops.demo_reset_request (request_id, requested_at, requested_by)
VALUES (:request_id, current_timestamp(), current_user())
"""
_RESET_QUEUED_SQL = f"""
SELECT request_id, CAST(requested_at AS STRING) AS requested_at, requested_by
FROM fraud_ops.demo_reset_request
WHERE requested_at > {DEMO_RUN_START} AND requested_at > current_timestamp() - {RESET_QUEUE_WINDOW}
ORDER BY requested_at DESC
LIMIT 1
"""

# Per-presenter runs (docs/PER-PRESENTER-RUNS-PLAN.md). The press is one row on the presenter's own session; start_run
# writes the result (and, when it starts one, the demo_run row with the run's Lakebase branch and expiry).
_RUN_REQUEST_INSERT_SQL = """
INSERT INTO fraud_ops.run_request (request_id, presenter, requested_at)
VALUES (:request_id, current_user(), current_timestamp())
"""
_MY_RUN_SQL = """
SELECT r.request_id, CAST(r.requested_at AS STRING) AS requested_at, r.presenter, x.status, x.run_id, x.lakebase_branch,
       x.message, CAST(d.started_at AS STRING) AS started_at, CAST(d.expires_at AS STRING) AS expires_at,
       d.expires_at <= current_timestamp() AS ended
FROM fraud_ops.run_request r
LEFT JOIN fraud_ops.run_result x ON x.request_id = r.request_id
LEFT JOIN fraud_ops.demo_run d ON d.run_id = x.run_id
WHERE r.presenter = current_user()
ORDER BY r.requested_at DESC
LIMIT 1
"""
_OPEN_RUNS_SQL = """
SELECT run_id, presenter, lakebase_branch, CAST(started_at AS STRING) AS started_at, CAST(expires_at AS STRING) AS expires_at,
       false AS ended
FROM fraud_ops.demo_run
WHERE presenter IS NOT NULL AND expires_at > current_timestamp()
ORDER BY started_at DESC
"""


def _run_name(branch: Any) -> str | None:
    try:
        return parse_run_name(str(branch)) if branch else None
    except RunError:
        return None


def _unless_refused(read: Callable[[], Any]) -> Any:
    """A read on the caller's own session, or None when Unity Catalog refuses it (a reader holds no grant on run_request)."""
    try:
        return read()
    except Forbidden:  # a read that already mapped its UC refusal (my_join)
        return None
    except Exception as e:  # noqa: BLE001  a UC privilege refusal is no answer; anything else is raised
        if uc_write_refusal(getattr(e, "error_code", None), str(e))[0]:
            return None
        raise


_HATS = ("viewer", "auditor", "co_approver")
# The mock grants nothing real; the kit only needs a policy that offers every hat.
MOCK_HAT_POLICY = HatPolicy({h: (TableGrant(("SELECT",), "routing.segment_routing_active"),) for h in Hat})
# The fast refusal's read: the named run, and whether it has ended (the join is refused before it is queued).
_RUN_BY_NAME_SQL = """
SELECT run_id, expires_at <= current_timestamp() AS ended
FROM fraud_ops.demo_run
WHERE presenter IS NOT NULL AND lakebase_branch LIKE concat('%/branches/', :name)
ORDER BY started_at DESC
LIMIT 1
"""
_RUN_JOIN_INSERT_SQL = """
INSERT INTO fraud_ops.run_join_request (request_id, person, run_name, hat, requested_at)
VALUES (:request_id, current_user(), :run_name, :hat, current_timestamp())
"""
# The one join to show: an open (unserved) request first, then an active hat, then the latest. A refused re-join (for
# example already_joined) must not hide the hat the person still wears; join_run's 409 join_open reads the same row.
_MY_JOIN_SQL = """
SELECT q.request_id, CAST(q.requested_at AS STRING) AS requested_at, q.run_name, q.hat, x.status, x.run_id, x.code, x.message,
       CAST(d.expires_at AS STRING) AS expires_at, d.expires_at <= current_timestamp() AS ended
FROM fraud_ops.run_join_request q
LEFT JOIN fraud_ops.run_join_result x ON x.request_id = q.request_id
LEFT JOIN fraud_ops.demo_run d ON d.run_id = x.run_id
WHERE q.person = current_user()
ORDER BY CASE WHEN x.status IS NULL THEN 0
              WHEN x.status = 'joined' AND d.expires_at > current_timestamp() THEN 1 ELSE 2 END,
         q.requested_at DESC
LIMIT 1
"""


def join_out(row: Mapping[str, Any]) -> RunJoinOut:
    status = row.get("status")
    state = ("queued" if status is None else "refused" if status == "refused"
             else "ended" if str(row.get("ended")).lower() == "true" else "joined")
    stamp = lambda v: _utc(v).strftime("%Y-%m-%dT%H:%M:%SZ") if v else None  # noqa: E731
    return RunJoinOut(state=state, run_name=row.get("run_name"), run_id=row.get("run_id"),
                      hat=row.get("hat") if row.get("hat") in _HATS else None, code=row.get("code"),
                      message=row.get("message"), requested_at=stamp(row.get("requested_at")),
                      expires_at=stamp(row.get("expires_at")))


def run_out(row: Mapping[str, Any]) -> RunOut:
    """A run_request/run_result/demo_run row as the API's run: queued until start_run answers; ended past expires_at."""
    status = row.get("status")
    state = ("queued" if status is None else "refused" if status == "refused"
             else "ended" if str(row.get("ended")).lower() == "true" else "started")
    stamp = lambda v: _utc(v).strftime("%Y-%m-%dT%H:%M:%SZ") if v else None  # noqa: E731
    return RunOut(state=state, run_id=row.get("run_id"), run_name=_run_name(row.get("lakebase_branch")), presenter=row.get("presenter"),
                  lakebase_branch=row.get("lakebase_branch"), started_at=stamp(row.get("started_at") or row.get("requested_at")),
                  expires_at=stamp(row.get("expires_at")), message=row.get("message"))


# Issue #89: the override records of the proposals (every approver and reader holds SELECT). Earliest first, one per person
# on the same proposal is the kit's rule; the list is shown as the record.
_OVERRIDES_SQL = """
SELECT override_id, subject_kind, subject_id, subject_hash, recommendation, decision, actor, reason,
       CAST(recorded_at AS STRING) AS recorded_at
FROM fraud_ops.routing_override
WHERE subject_kind = 'routing_proposal'
ORDER BY recorded_at, override_id
LIMIT 500
"""

# A pending draft is in the run it was drafted in; an approved change is in the run it was approved in.
_PROPOSALS_SQL = f"""
SELECT p.proposal_id, p.created_at, p.proposed_by, p.proposed_by_name, p.segment_codes, p.current_rows,
       p.proposed_rows, p.replay, p.card, p.trail, p.proposal_digest, p.evidence_refs, p.run_id,
       a.version_number AS applied_version, a.approver_email, a.executed_at, a.approval_envelope_digest
FROM fraud_ops.routing_proposal p
LEFT JOIN (
  SELECT proposal_id, max(version_number) AS version_number, max(approver_email) AS approver_email,
         max(executed_at) AS executed_at, max(approval_envelope_digest) AS approval_envelope_digest
  FROM fraud_ops.routing_change_audit
  GROUP BY proposal_id
) a ON a.proposal_id = p.proposal_id
WHERE p.run_id IS NULL  -- per-presenter run copies are their runs' own (docs/PER-PRESENTER-RUNS-PLAN.md)
  AND ((a.executed_at IS NULL AND p.created_at >= {DEMO_RUN_START}) OR a.executed_at >= {DEMO_RUN_START})
ORDER BY p.created_at DESC
"""

# Per-presenter runs, presenter view (v1): the presenter's own run's proposal copies, with their audit, newest first.
# Teams by segment: the analyst's list reads the team view (team_uc_ddl.sql). The base table keeps its Change Data Feed
# for the attestor, which a row-filtered table cannot serve.
_TEAM_PROPOSALS_SQL = _PROPOSALS_SQL.replace("FROM fraud_ops.routing_proposal p", "FROM fraud_ops.v_routing_proposal_team p")
assert _TEAM_PROPOSALS_SQL != _PROPOSALS_SQL
_RUN_PROPOSALS_SQL = _PROPOSALS_SQL.split("WHERE p.run_id IS NULL")[0] + "WHERE p.run_id = :run_id\nORDER BY p.created_at DESC\n"
def with_run_audit(rows: list[dict[str, Any]], audit: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """A run's proposal rows (UC) with their approval from the run's branch (RunBook.audit_for): a run's audit is on its
    branch, never in fraud_ops.routing_change_audit (ADR 0023 item 3). The input rows are not changed."""
    out = []
    for r in rows:
        a = audit.get(str(r["proposal_id"]))
        out.append({**r, "applied_version": a["version_number"], "approver_email": a["approver_email"],
                    "executed_at": a["executed_at"], "approval_envelope_digest": a["approval_envelope_digest"]}
                   if a else dict(r))
    return out


def quorum_out(book: Any, proposal_id: str, now: datetime, run_name: str | None = None) -> QuorumOut | None:
    """A run proposal's open approval window: its quorum, who approved, and when the first approval stops counting. With
    the run's name, the quorum is the one the approval enforces (run_quorum.window_lock), not only the stored one."""
    from .live.run_quorum import window_lock

    window = book.lock(proposal_id, now)
    if window is None:
        return None
    needed = window_lock(book, run_name, window).quorum if run_name is not None else window.lock.quorum
    approved_by = list(dict.fromkeys(e.approver.email for e in book.approvals(window.lock.proposal_digest)))  # one per person
    return QuorumOut(needed=needed, approved_by=approved_by,
                     expires_at=(window.proposed_at + APPROVAL_TTL).strftime("%Y-%m-%dT%H:%M:%SZ"))


T = TypeVar("T")


def _on_branch(read: Callable[[], T]) -> T:
    """One read of a run's branch record (RunBook, BranchRouting). A failure there is NotReady (503), never a 500."""
    try:
        return read()
    except Exception as e:  # noqa: BLE001  the branch is unreachable or refused the read
        logger.warning("run branch read failed: %s", type(e).__name__)
        raise NotReady("the run's branch record is not readable") from None


def run_record_facts(book: Any, proposal_digest: str, every: list[dict[str, Any]] | None = None
                     ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(this proposal's audit rows, every audit row of the run), from the run's branch record. `every` is the run's
    audit already read for this refresh; without it the book is read."""
    every = book.all_audit() if every is None else every
    return [a for a in every if a["proposal_digest"] == proposal_digest], every


# One proposal by id, with its audit (per-presenter runs: a run copy, which the single-run list never shows).
_ONE_PROPOSAL_SQL = _PROPOSALS_SQL.split("WHERE p.run_id IS NULL")[0] + "WHERE p.proposal_id = :proposal_id\n"


def _utc(ts: Any) -> datetime:
    """An ISO timestamp (or a datetime) as an aware UTC datetime."""
    d = ts if isinstance(ts, datetime) else datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def in_current_run(created_at: Any, approved_at: Any | None, run_start: datetime | None) -> bool:
    """`_PROPOSALS_SQL`'s predicate in Python (the mock uses it): a draft that is still pending is in the run it was
    drafted in; an approved change is in the run it was approved in. No run start means every row is in."""
    if run_start is None:
        return True
    return _utc(approved_at if approved_at is not None else created_at) >= run_start


# CS-6: what the record checks read. Every audit row (read as the user: readers and approvers hold SELECT), and
# which audited rule versions exist in fraud.rule_version (read as the app SP, which holds SELECT; readers do not).
_RECORD_AUDIT_SQL = """
SELECT rule_version_id, segment_code, version_number, proposal_id, proposal_digest FROM fraud_ops.routing_change_audit
"""

_RECORD_RULE_VERSIONS_SQL = """
SELECT rule_version_id FROM fraud.rule_version
WHERE array_contains(from_json(:rule_version_ids, 'ARRAY<BIGINT>'), rule_version_id)
"""


def _record_of(r: dict[str, Any]) -> ProposalRecord:
    """The stored proposal content, as the ledger reads it (live/uc.py `UcProposalLedger.get`)."""
    return ProposalRecord(proposal_id=r["proposal_id"], proposal_digest=r["proposal_digest"], proposed_by=r["proposed_by"],
                          segment_codes=tuple(_json(r["segment_codes"])), current_rows=_json(r["current_rows"]),
                          proposed_rows=_json(r["proposed_rows"]), evidence_refs=tuple(_json(r.get("evidence_refs")) or ()),
                          replay=_json(r["replay"]) if r.get("replay") is not None else None)


def _json(v: Any) -> Any:
    return json.loads(v) if isinstance(v, str) else v


def _hhmmss(ts: str) -> str:
    return ts[11:19] if len(ts) >= 19 else ts


def _trail_hash(row: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()[:12]


def mark_superseded(proposals: list[ProposalOut], active: list[RoutingRow]) -> list[ProposalOut]:
    """Pending drafts that can no longer be approved, marked so (review M7). `proposals` newest first.

    - A newer draft exists, in any status: the agent drafts again whenever its replay or routing moved
      (supersede.py), so the newest draft is the only current one. An older pending draft stays superseded after
      the newer one is approved (10/23: prop-20261023-2, drafted on stale metrics, came back as pending once
      prop-20261023-3 was approved).
    - Its current_rows no longer equal active routing (the dispatcher would refuse it with proposal_changed).
    The replay itself is not re-run here: fraud.replay_routing is EXECUTE for the agent SP only."""
    live = {r.segment_code: r.model_dump() for r in active}
    out, newer = [], False
    for p in proposals:
        if p.status == "pending_approval":
            reason = None
            if newer:
                reason = "a newer draft replaces it"
            else:
                cur = signed_rows([r.model_dump() for r in p.current_rows])
                now = signed_rows([live[c["segment_code"]] for c in cur if c["segment_code"] in live])
                if cur != now:
                    reason = "routing changed since it was drafted"
            if reason:
                p = p.model_copy(update={"status": "superseded", "superseded_reason": reason})
        newer = True
        out.append(p)
    return out


def _proposal_from_row(r: dict[str, Any]) -> ProposalOut:
    """`fraud_ops.routing_proposal` plus its `fraud_ops.routing_change_audit` rows. The card text and every number are
    stored fields; nothing here computes a figure."""
    card = _json(r["card"])
    agent = r["proposed_by_name"] or r["proposed_by"]
    trail = [{**t, "is_agent": True, "actor_identity": agent} for t in _json(r["trail"])]
    approval = None
    if r["applied_version"] is not None:
        for event, source in (("analyst_approved", "approval_record"), (f"routing_v{r['applied_version']}_written", "fraud.rule_version")):
            t = {"seq": len(trail) + 1, "event": event, "source": source, "time": _hhmmss(r["executed_at"]),
                 "is_agent": False, "actor_identity": r["approver_email"]}
            trail.append({**t, "content_hash": _trail_hash(t)})
        approval = {"approval_id": r["approval_envelope_digest"], "proposal_id": r["proposal_id"],
                    "proposal_hash": r["proposal_digest"], "approved_by": r["approver_email"], "approved_at": r["executed_at"]}
    return ProposalOut.model_validate({
        "proposal_id": r["proposal_id"], "proposal_hash": r["proposal_digest"], "created_at": r["created_at"],
        "proposed_by": agent, "title": card["title"], "finding": card["the_pattern"],
        "segment_codes": _json(r["segment_codes"]), "current_rows": _json(r["current_rows"]),
        "proposed_rows": _json(r["proposed_rows"]), "replay": _json(r["replay"]), "trail": trail,
        "status": "approved" if approval else "pending_approval", "approval": approval,
        "applied_routing_version": r["applied_version"],
    })


_ME_PATH = "/api/2.0/preview/scim/v2/Me"

ExecutionsReader: TypeAlias = Callable[[OBOIdentity | None, str], list[ApprovalExecutionRecord]]


class LiveDataSource(DataSource):
    """Gate 2 F6. UC reads run as the signed-in user (D3, FR-3): an instance serves requests only after
    `bind(identity)`, which refuses a request without a user token. Routing reads Lakebase and the feed
    job is driven through the Jobs API, both as the app SP. Same models as mock; no fallback to mock, ever."""

    mode = "live"

    def __init__(self, warehouse: Warehouse, routing_store: RoutingStore, feed_jobs: FeedJobs, scoring: Scorer,
                 governance: Governance | None = None, agent_jobs: AgentJobs | None = None,
                 _user: Session | None = None, _identity: OBOIdentity | None = None, _cache: ReadCache | None = None,
                 executions_for: ExecutionsReader | None = None,
                 approvers_group: str = "", auditors_group: str = "",
                 me_lookup: Callable[[str], Mapping[str, Any]] | None = None,
                 subject_lookup: Callable[[str, str], Mapping[str, Any]] | None = None, deployed_sha: str = "",
                 reset_jobs: ResetJobs | None = None, _watch: RunWatch | None = None,
                 run_governance_for: Callable[[Any], Governance] | None = None,
                 run_book_for: Callable[[Any], Any] | None = None,
                 run_writer_for: Callable[[Any, OBOIdentity | None], Any] | None = None,
                 team_approvers: TeamApprovers | None = None):
        self._executions_for = executions_for
        # Teams by segment (teams.py): None when the deployment sets no team groups.
        self._team_approvers = team_approvers
        self._reset_jobs = reset_jobs
        # Per-presenter runs (live/runs.py): the Governance re-pointed at one run's branch and store; None in tests/mock.
        self._run_governance_for = run_governance_for
        # the run's branch record, read as the app SP (live/run_record.RunBook); None in tests/mock
        self._run_book_for = run_book_for
        # the quorum lock and issued-approval writes on a run's branch, as the approving person's own role
        # (live/run_record.RunBookWriter on ApproverLakebase); None in tests/mock
        self._run_writer_for = run_writer_for
        self._deployed_sha = deployed_sha
        # Review H1: a user id resolved to the person under the viewer's own OBO (SCIM), for the record checks.
        self._subject_lookup = subject_lookup or (lambda token, subject: self._warehouse.user_client(token).api_client.do(
            "GET", f"/api/2.0/preview/scim/v2/Users/{ungroup(subject)}"))
        self._warehouse, self._routing_store, self._feed_jobs = warehouse, routing_store, feed_jobs
        # CS-10: the signed-in user's own `/Me` (their token, never the app SP) gives their groups.
        self._approvers_group, self._auditors_group = approvers_group, auditors_group
        self._me_lookup = me_lookup or (lambda token: self._warehouse.user_client(token).api_client.do("GET", _ME))
        self._scoring, self._governance, self._agent_jobs = scoring, governance, agent_jobs
        self._user, self._identity = _user, _identity
        # One cache per app process, shared by every bound instance; entries are per caller token (live/read_cache).
        self._cache = _cache if _cache is not None else ReadCache(WINDOWS)
        # The run ids last seen (champion T4 run, demo run), shared by every bound instance like the cache (live/read_cache).
        self._watch = _watch if _watch is not None else RunWatch(INVALIDATES)
        self._ikey = identity_key(_identity.token_value()) if _identity is not None else None

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> LiveDataSource:
        """Raises `LiveStartupError` naming the first missing dependency (AC-3)."""
        parts = startup.start(os.environ if env is None else env)
        app = parts.warehouse.as_app()
        lakebase = parts.lakebase
        cfg = parts.config
        approver_lakebase = ApproverLakebase(cfg.lakebase_host, cfg.lakebase_database, cfg.approvers_group,
                                             cfg.lakebase_endpoint, parts.warehouse.user_client)
        # Teams by segment: the approval runs on the proposal's team approver role, whose RLS policy lets it write only
        # that team's routing rows. _approve refuses a cross-team draft before this is reached.
        team_approvers = (TeamApprovers(cfg.xb_approvers_group, cfg.dom_approvers_group)
                          if cfg.xb_approvers_group and cfg.dom_approvers_group else None)
        team_lakebase = {} if team_approvers is None else {
            g: ApproverLakebase(cfg.lakebase_host, cfg.lakebase_database, g, cfg.lakebase_endpoint, parts.warehouse.user_client)
            for g in (team_approvers.cross_border, team_approvers.domestic)}

        def approver_for(segments):
            group = team_approvers.group_for(segments) if team_approvers is not None else None
            return team_lakebase.get(group, approver_lakebase)
        governance = Governance(
            user_client=parts.warehouse.user_client, agent_sp=parts.config.agent_sp,
            approvers_group=parts.config.approvers_group, ledger=UcProposalLedger(app),
            store=UcRuleVersionStore(app, parts.warehouse.as_user),
            routing=lakebase,
            executor_for=lambda segments, writer: LakebaseApprovalExecutor(lambda: approver_for(segments).connect(writer), segments),
        )
        def executions(identity: OBOIdentity | None, key: str) -> list[ApprovalExecutionRecord]:
            # The kit's execution records are approvers-only in Lakebase; read on the user's own credential, never
            # the app SP's, and never written: the connection is rolled back and closed.
            conn = approver_lakebase.connect(identity)
            try:
                return read_executions_by_key(conn, key)
            finally:
                conn.rollback()
                conn.close()

        from .ai import spend_store
        from .ai.budget import shared_budget
        from .ai.budget_store import WarehouseBudgetStore

        budget = shared_budget(os.environ if env is None else env)
        spend_store.attach(budget, parts.warehouse)
        budget.attach_store(WarehouseBudgetStore(parts.warehouse.as_app), approvers_group=cfg.approvers_group)
        from .memory import InProcessMemory, KitLakebaseMemory, set_memory

        # Per-analyst memory: the kit's analyst_memory on the app's own Lakebase pool, schema coworker. A routing store
        # with no pool (tests) keeps memory in this process, and says so in the log.
        pool = getattr(lakebase, "pool", None)
        if pool is None:
            logger.warning("analyst_memory: the routing store has no Lakebase pool; memory stays in this process")
        set_memory(KitLakebaseMemory(pool) if pool is not None else InProcessMemory())
        from .live.run_record import RunBook, RunBookWriter, person_of
        from .live.runs import run_governance

        def app_credential(endpoint: str) -> str:
            return parts.service_client.postgres.generate_database_credential(endpoint=endpoint).token

        def run_book_for(run):
            return RunBook(run.host, cfg.lakebase_database, cfg.lakebase_user, lambda: app_credential(run.endpoint))

        def run_governance_for(run):
            return run_governance(governance, run, book=run_book_for(run), database=cfg.lakebase_database,
                                  app_user=cfg.lakebase_user, app_credential=app_credential)

        def run_writer_for(run, identity):
            role = person_of(identity.email if identity is not None else "")
            approver = ApproverLakebase(run.host, cfg.lakebase_database, role, run.endpoint, parts.warehouse.user_client)
            return RunBookWriter(lambda: approver.connect(identity))

        return cls(parts.warehouse, lakebase, parts.feed_jobs, parts.scoring, governance, parts.agent_jobs,
                   executions_for=executions, approvers_group=cfg.approvers_group,
                   auditors_group=cfg.auditors_group, deployed_sha=cfg.git_sha, reset_jobs=parts.reset_jobs,
                   run_governance_for=run_governance_for, run_book_for=run_book_for, run_writer_for=run_writer_for,
                   team_approvers=team_approvers)

    def bind(self, identity: OBOIdentity | None) -> LiveDataSource:
        return LiveDataSource(self._warehouse, self._routing_store, self._feed_jobs, self._scoring, self._governance,
                              self._agent_jobs, _user=self._warehouse.as_user(identity), _identity=identity,
                              _cache=self._cache, executions_for=self._executions_for,
                              approvers_group=self._approvers_group, auditors_group=self._auditors_group,
                              me_lookup=self._me_lookup, subject_lookup=self._subject_lookup,
                              deployed_sha=self._deployed_sha, reset_jobs=self._reset_jobs, _watch=self._watch,
                              run_governance_for=self._run_governance_for, run_book_for=self._run_book_for,
                              run_writer_for=self._run_writer_for, team_approvers=self._team_approvers)

    def _proposals_sql(self) -> str:
        return _TEAM_PROPOSALS_SQL if self._team_approvers is not None else _PROPOSALS_SQL

    def _read(self, route: str, sql_route: str, sql: str, args: tuple[Any, ...] = (), **params: Any) -> list[dict[str, Any]]:
        """An OBO read through the per-caller cache. The session is taken first, so a request without a user
        token still raises before anything is served."""
        session = self._obo()
        return self._cache.get(route, self._ikey, args, lambda: session.query(sql_route, sql, **params))

    def _streaming(self) -> bool:
        # The feed job state is the app SP's Jobs read, the same for every caller.
        return self._cache.get("streaming", "app-sp", (), self._feed_jobs.streaming)

    def _obo(self) -> Session:
        if self._user is None:
            raise UserIdentityRequired("live reads need bind(identity) first")
        return self._user

    # --- feed and detail (OBO) ---

    def feed(self, limit: int) -> FeedOut:
        # The feed rows, the routing version they show and the job's streaming state: independent, side by side (GAPS perf).
        rows, routing_rows, streaming = gather(lambda: self._read("feed", "feed", _FEED_SQL, (limit,), limit=limit),
                                               self._routing_rows, self._streaming)
        cursor = int(rows[0]["run_rows"]) if rows else 0
        items = [_feed_item(r) for r in rows]
        version = str(max(int(r["version_number"]) for r in routing_rows))
        run = self._my_open_run()
        if run is not None:
            # Presenter view: the shared feed was scored under live routing; each item in view is decided again under
            # the run's own routing from the scores it carries (routing_rows above is already the run branch's).
            by_segment = {r["segment_code"]: r for r in routing_rows}
            items = [redecide(i, version, by_segment) for i in items]
        return FeedOut.model_validate({"items": items, "streaming": streaming, "cursor": cursor,
                                       "total": cursor, "routing_version": version, "data_mode": self.mode,
                                       "run_id": run.run_id if run is not None else None})

    def _cursor(self) -> int:
        rows = self._obo().query("feed_cursor", _FEED_CURSOR_SQL)
        return int(rows[0]["run_rows"]) if rows else 0

    def start_feed(self) -> FeedStateOut:
        self._feed_jobs.start()
        self._cache.invalidate("streaming", "feed")
        return FeedStateOut(streaming=True, cursor=self._cursor())

    def stop_feed(self) -> FeedStateOut:
        self._feed_jobs.stop()
        self._cache.invalidate("streaming", "feed")
        return FeedStateOut(streaming=False, cursor=self._cursor())

    def authorization(self, authorization_id: int) -> AuthorizationOut:
        session = self._obo()
        return self._cache.get("authorization", self._ikey, (authorization_id,),
                               lambda: self._authorization(session, authorization_id))

    def _authorization(self, session: Session, authorization_id: int) -> AuthorizationOut:
        # A row this caller's own feed read already returned is that row (the feed lists newest first, as _AUTH_SQL
        # orders), so the detail opens without a second statement.
        r = self._cache.find("feed", self._ikey, lambda rows: next(
            (x for x in rows if _json(x["request"]).get("authorization_id") == authorization_id), None))
        if r is None:
            rows = session.query("authorization", _AUTH_SQL, authorization_id=authorization_id)
            r = rows[0] if rows else None
        if r is not None:
            return AuthorizationOut.model_validate(_feed_item(r))
        return self._rescore(authorization_id)

    def _rescore(self, authorization_id: int) -> AuthorizationOut:
        """Not in the feed: read the history row as the user, score it once through the endpoint as the app SP.
        Nothing is written; the response shown is the endpoint's."""
        rows = self._obo().query("rescore", _RESCORE_SQL, authorization_id=authorization_id)
        if not rows:
            raise NotFound(authorization_id)
        r = rows[0]
        request = as_replay({k: r[k] for k in _REQUEST_COLUMNS})
        response = self._scoring.score(request)
        context = {
            "account_tier": r["account_tier"], "tenure_days": r["tenure_days"], "is_hero_cohort": r["is_hero_cohort"],
            "is_fraud": r["is_fraud"], "label_source": r["label_source"], "auth_status": r["auth_status"],
            # The host's recorded outcome; authorization_ext carries a code only where the host wrote one.
            "response_code": r["response_code"] or _HOST_CODE.get(r["auth_status"]),
            "rules_fired": self._rules_fired(request, response),
            # Synthetic display names from the enriched view (src/common/presentation.py).
            "cardholder_name": r.get("cardholder_name"), "merchant_name": r.get("merchant_name"),
            "merchant_city": r.get("merchant_city"), "merchant_utc_offset_min": int(r.get("merchant_utc_offset_min") or 0),
        }
        return AuthorizationOut.model_validate({"request": request, "response": response, "context": context})

    def _rules_fired(self, request: dict[str, Any], response: dict[str, Any]) -> list[str]:
        segment = response.get("segment_code")
        row = next((x for x in self._routing_rows() if x["segment_code"] == segment), None)
        return rules_fired(row, request) if row and row["deciding_source"] == response.get("deciding_source") else []

    def injector_pick(self) -> InjectorPickOut | None:
        """The latest fraud_ops.injector_pick row, read as the signed-in analyst (OBO) like every other chat read; readers and
        approvers hold SELECT on it (gate2_grants.sql). Read only."""
        rows = self._read("injector_pick", "injector_pick", _INJECTOR_PICK_SQL)
        if not rows:
            return None
        r = rows[0]
        req, ctx = _json(r["request"]), _json(r["context"])
        return InjectorPickOut(pick_id=str(r["pick_id"]), authorization_id=int(req["authorization_id"]),
                               cardholder_name=ctx.get("cardholder_name"), merchant_name=ctx.get("merchant_name"),
                               merchant_city=ctx.get("merchant_city"), amount_requested=float(req["amount_requested"]),
                               currency_code=str(req["currency_code"]))

    def inject_next(self) -> InjectOut:
        """FR-4: the recorded pick scored now through the endpoint, then appended to the feed with
        `injected = true`. The app plays the host: the outcome follows the endpoint's recommendation."""
        app = self._warehouse.as_app()
        picks = app.query("injector_pick", _INJECTOR_PICK_SQL)
        if not picks:
            raise NotReady("fraud_ops.injector_pick has no record")
        p = picks[0]
        request, recorded = as_replay(_json(p["request"])), _json(p["response"])
        response = self._scoring.score(request)
        item = AuthorizationOut.model_validate({"request": request, "response": response, "context": _json(p["context"])})
        rec = item.response.recommendation
        context = {**item.context.model_dump(), "auth_status": AUTH_STATUS[rec], "response_code": RESPONSE_CODE[rec],
                   "rules_fired": self._rules_fired(request, response)}
        item = AuthorizationOut.model_validate({"request": request, "response": response, "context": context})
        app.query("inject_append", _INJECT_APPEND_SQL, event_id=str(uuid.uuid4()), authorization_id=item.request.authorization_id,
                  request=json.dumps(rounded(request)), response=json.dumps(rounded(response)),
                  context=json.dumps(rounded(context)),
                  routing_version=item.response.routing_version)
        self._cache.invalidate("feed", "authorization")
        held = AuthorizationOut.model_validate({"request": request, "response": recorded, "context": context}).response
        return InjectOut.model_validate({"pick_id": p["pick_id"], "item": item, "picked_at": RecordedResponse.of(held)})

    # --- comparison and proposals (OBO) ---

    def comparison(self) -> ComparisonOut:
        rows = self._read("comparison", "comparison", _COMPARISON_SQL)
        if not rows:
            raise NotReady("fraud.segment_metrics has no refresh yet")
        window = rows[0]["window_label"]
        return ComparisonOut.model_validate({"window": window, "sources": SOURCES, "hero_segments": list(HERO_SEGMENTS),
                                             "segments": [{k: v for k, v in r.items() if k != "window_label"} for r in rows]})

    def cases(self, segment_code: str) -> CasesOut:
        codes = cases_population(segment_code)
        rows = self._read("cases", "cases", _CASES_SQL, tuple(codes), segment_codes=",".join(codes))
        if not rows:
            raise NotReady("fraud_ops.t4_offline_result has no passing run")
        out = cases_out(rows, codes, t4_run_id=rows[0]["run_id"], source="fraud_ops.t4_offline_result",
                        window=rows[0]["window_label"])
        self._watch.observe(self._cache, "champion", out.t4_run_id)
        return out

    def source_matrix(self) -> SourceMatrixOut:
        rows = self._read("source_matrix", "source_matrix", _SOURCE_MATRIX_SQL)
        if not rows:
            raise NotReady("fraud_ops.t4_source_matrix has no rows for a passing T4 run")
        out = source_matrix_out(rows, source="fraud_ops.t4_source_matrix", window=rows[0]["window_label"])
        self._watch.observe(self._cache, "champion", out.t4_run_id)
        return out

    # --- CS-10 auditor: separation of duties, live, under the signed-in auditor's own identity ---

    def caller_groups(self, *, fresh: bool = True) -> frozenset[str]:
        """The signed-in person's own groups. Fresh (the approve check) reads their /Me now; otherwise the minute cache
        the identity chip uses. No token means no groups, so nobody is an approver by accident."""
        if fresh:
            return self._my_groups()
        token = self._identity.token_value() if self._identity is not None else None
        if not token:
            return frozenset()
        return frozenset(str(g.get("display") or "") for g in self._me_groups(token))

    @property
    def approvers_group(self) -> str:
        return self._approvers_group

    def _my_groups(self) -> frozenset[str]:
        token = self._identity.token_value() if self._identity is not None else None
        if not token:
            raise UserIdentityRequired("the auditor check needs the signed-in user's token")
        me = self._me_lookup(token)
        return frozenset(str(g.get("display") or "") for g in me.get("groups") or ())

    def _me_groups(self, token: str) -> list[dict[str, Any]]:
        """The signed-in user's own `/Me`, cached for a minute per caller (GAPS perf 2026-10-24): the roster role and the
        identity chip both read it, so one `/Me` serves `/api/me`. The approver and auditor gates read it fresh."""
        gov = self._governance
        load = ((lambda: gov.user_client(token).api_client.do("GET", _ME_PATH)) if gov is not None
                else (lambda: self._me_lookup(token)))
        return list(self._cache.get("me", self._ikey, (), load).get("groups") or ())

    def roles(self) -> list[Role]:
        token = self._identity.token_value() if self._identity is not None else None
        if not token:
            return []
        try:
            groups = frozenset(str(g.get("display") or "") for g in self._me_groups(token))
        except Exception as e:  # the identity chip never blocks /api/me
            logger.info("roles lookup failed: %s", type(e).__name__)
            return []
        return roles_from_groups(groups, self._approvers_group, self._auditors_group)

    def auditor_verify(self) -> AuditorVerifyOut:
        if not self._auditors_group:
            raise AuditorNotConfigured("FRAUD_DEMO_AUDITORS_GROUP is not set")
        session = self._obo()  # 401 before anything without a signed-in token
        try:
            groups = self._my_groups()
        except (UserIdentityRequired, StaleScopes):
            raise
        except Exception:
            raise NotAuditor("the workspace did not confirm the caller's groups") from None
        if self._auditors_group not in groups:
            raise NotAuditor("the caller is not in the auditors group")
        if self._approvers_group and self._approvers_group in groups:
            raise AuditorIsApprover("the caller is in both the auditors and the approvers group")
        rows = session.query("auditor_record", _AUDITOR_RECORD_SQL)
        record = [AuditRecordRow(proposal_id=str(r["proposal_id"]), segment_code=str(r["segment_code"]),
                                 version_number=str(r["version_number"]), approver_email=str(r["approver_email"]),
                                 executed_at=str(r["executed_at"])) for r in rows]
        try:
            session.query("auditor_write_probe", _AUDITOR_WRITE_SQL, rule_version_id=AUDITOR_PROBE_RULE_VERSION_ID,
                          condition_logic='{"auditor_probe": true}')
        except StaleScopes:
            raise
        except WarehouseError as e:
            attempt = _probe_attempt(e.error_code, str(e))
        except Exception as e:  # the SDK can raise the denial instead of returning a FAILED statement
            attempt = _probe_attempt(None, str(e), fallback=type(e).__name__)
        else:
            logger.error("GRANT DEFECT: an auditor's write to fraud.rule_version passed the privilege check (probe %s)",
                         AUDITOR_PROBE_RULE_VERSION_ID)
            attempt = AuditorWriteAttempt(target="fraud.rule_version", attempt=AUDITOR_WRITE_ATTEMPT, refused=False,
                                          outcome="accepted",
                                          message="The write passed Unity Catalog's privilege check. No row was written "
                                                  "(the probe selects zero rows), but this is a grant defect: auditors "
                                                  "must hold no MODIFY.")
        return AuditorVerifyOut(principal=str(self._identity.email if self._identity else ""),
                                auditors_group=self._auditors_group, record=record, write_attempt=attempt,
                                data_mode="live")

    def gate_rows(self) -> GateRowsOut:
        rows = [{**r, "metrics": _json(r["metrics"]) or {}} for r in self._read("gate_rows", "gate_rows", _GATE_ROWS_SQL)]
        passing = [r for r in rows if r["passed"]]
        if not passing:
            raise NotReady("fraud_ops.gate_run has no passing unplanted T4 run")
        run_id = passing[0]["run_id"]
        matrix = self._read("gate_rows", "gate_matrix", _GATE_MATRIX_SQL, ("matrix", run_id), run_id=run_id)
        self._watch.observe(self._cache, "champion", str(run_id))
        return gate_rows_out(rows, matrix, source="fraud_ops.gate_run, fraud_ops.t4_source_matrix")

    def proposals(self) -> ProposalsOut:
        # The proposal rows, the routing they are checked against and the audit rows every check reads: independent, so
        # they run side by side (GAPS perf 2026-10-24). The audit read is the same cached read `_checked` makes.
        run = self._my_open_run()
        sql, params = (_RUN_PROPOSALS_SQL, {"run_id": run.run_id}) if run is not None else (self._proposals_sql(), {})
        rows, active, _audit = gather(lambda: self._read("proposals", "run_proposals" if run else "proposals", sql,
                                                         (run.run_id,) if run else (), **params),
                                      lambda: self.routing().rows,
                                      lambda: self._read("proposals", "record_audit", _RECORD_AUDIT_SQL, ("record_audit",)))
        book = self._run_book_for(run) if run is not None and self._run_book_for is not None else None
        run_audit = None
        if book is not None:
            ids = [str(r["proposal_id"]) for r in rows]
            rows = with_run_audit(rows, _on_branch(lambda: book.audit_for(ids)))
            run_audit = _on_branch(book.all_audit)  # once per refresh, shared by every proposal's checks
        out = [self._checked(_proposal_from_row(r), r, active, book, run_audit) for r in rows] if rows else []
        if book is not None and run is not None:
            out = self._with_quorum(out, book, run)
        return ProposalsOut(proposals=mark_superseded(out, active))

    def _with_quorum(self, out: list[ProposalOut], book: Any, run: Any) -> list[ProposalOut]:
        """A run's pending proposals with their open approval window (ADR 0023 item 7), read on the run's branch."""
        from .live.runs import run_name_of

        now, name = datetime.now(UTC), _on_branch(lambda: run_name_of(run))
        return [p.model_copy(update={"quorum": _on_branch(lambda: quorum_out(book, p.proposal_id, now, name))})
                if p.status == "pending_approval" else p for p in out]

    def _checked(self, p: ProposalOut, row: dict[str, Any], active: list[RoutingRow], book: Any = None,
                 run_audit: list[dict[str, Any]] | None = None) -> ProposalOut:
        """CS-6: each record row carries what was checked and the result (coworker.record_checks)."""
        from . import coworker

        if book is not None and row.get("run_id"):
            # A run's record is its branch: the audit, the kit execution record and the rule versions.
            audit, all_audit = _on_branch(
                lambda: run_record_facts(book, str(row["proposal_digest"]), run_audit))
            binding = self._approval_binding(row, audit_rows=book.audit_rows,
                                             read_executions=lambda identity, key: book.executions_by_key(key)) if audit else None
            ids = sorted({int(a["rule_version_id"]) for a in audit})
            uc = (_on_branch(lambda: book.rule_version_ids(ids))
                  if ids and binding is not None and binding.status != "unreadable" else set())
        else:
            all_audit = self._read("proposals", "record_audit", _RECORD_AUDIT_SQL, ("record_audit",))
            audit = [a for a in all_audit if a["proposal_digest"] == row["proposal_digest"]]
            binding = self._approval_binding(row) if audit else None
            ids = sorted({int(a["rule_version_id"]) for a in audit})
            uc = set()
            # The rule-version existence read runs as the app SP (readers hold no SELECT on fraud.rule_version), so it
            # answers only for a viewer who can read the approval record itself (review M3: no per-id oracle).
            if ids and binding is not None and binding.status != "unreadable":
                app = self._warehouse.as_app()
                got = self._cache.get("proposals", "app-sp", ("uc_rule_versions", *ids), lambda: app.query(
                    "record_rule_versions", _RECORD_RULE_VERSIONS_SQL, rule_version_ids=json.dumps(ids)))
                uc = {int(r["rule_version_id"]) for r in got}
        try:
            content_ok = content_matches(_record_of(row))
        except (KeyError, TypeError, ValueError):
            content_ok = False
        facts = coworker.RecordFacts(content_ok=content_ok, audit=audit, uc_rule_version_ids=uc,
                                     active={r.segment_code: r.rule_version_id for r in active}, all_audit=all_audit,
                                     approval=binding)
        trail = coworker.record_checks([t.model_dump() for t in p.trail], facts)
        return p.model_copy(update={"trail": [TrailRow.model_validate(t) for t in trail]})

    def _approval_binding(self, row: dict[str, Any], *, audit_rows: Callable[[str], list[dict[str, Any]]] | None = None,
                          read_executions: ExecutionsReader | None = None) -> Any:
        """Review H1: the audit checked against records the audit does not hold. The kit's execution record is read
        on the viewer's own approvers-group Lakebase credential and must bind the audit (live/reconstruction); the
        approver's email is resolved from the execution record's subject under the viewer's OBO, not taken from the
        audit. A viewer who cannot read the approval record gets `unreadable`, which the checks show as not checked."""
        from . import coworker
        from .live.reconstruction import ReconstructionError, reconstruct

        gov, digest = self._governance, str(row["proposal_digest"])
        read_executions = read_executions or self._executions_for
        token = self._identity.token_value() if self._identity is not None else None
        if gov is None or read_executions is None or not token:
            return coworker.ApprovalBinding("unreadable")

        def load() -> dict[str, Any]:
            record = gov.ledger.get(str(row["proposal_id"]))
            full = _on_branch(lambda: audit_rows(digest)) if audit_rows else gov.store.audit_rows(digest)
            if record is None or not full:
                return {"status": "mismatch", "detail": "no proposal or audit row carries this digest"}
            try:
                executions = read_executions(self._identity, str(full[0]["idempotency_key"]))
            except Exception as e:  # noqa: BLE001  any refusal of the viewer's own Lakebase read
                logger.info("record check: approval record not readable as this user: %s", type(e).__name__)
                return {"status": "unreadable"}
            try:
                c = reconstruct(digest, record, executions, full)
            except ReconstructionError as e:
                return {"status": "mismatch", "detail": str(e)}
            try:
                who = self._subject_lookup(token, str(c.approver_subject))
            except Exception as e:  # noqa: BLE001
                logger.info("record check: approver subject not resolvable: %s", type(e).__name__)
                return {"status": "unreadable", "detail": "The approver's identity could not be resolved from the approval record."}
            email = str(who.get("userName") or "")
            if ungroup(str(who.get("id") or "")) != ungroup(str(c.approver_subject)) or not email:
                return {"status": "unreadable", "detail": "The approver's identity could not be resolved from the approval record."}
            if email.lower() != str(c.approver_email).lower():
                return {"status": "mismatch", "detail": "the audit names another approver than the approval record"}
            return {"status": "matched", "approver_email": email, "executed_hms": c.executed_at.strftime("%H:%M:%S")}

        got = self._cache.get("proposals", self._ikey, ("approval_binding", digest), load)
        return coworker.ApprovalBinding(**got)

    # --- Reset the demo (DEMO-OPS 2026-10-24): approvers start demo_reset as the app SP; nothing is written here ---

    def _reset_jobs_or_raise(self) -> ResetJobs:
        if self._reset_jobs is None:
            raise NotReady("FRAUD_DEMO_RESET_JOB_ID is not set: the demo reset job is not configured")
        return self._reset_jobs

    def _approver_here(self, fresh: bool = True) -> None:
        """The caller's own groups decide (OBO /Me, not the app SP). Anyone else is Forbidden. The write reads them fresh;
        the status read may use the minute-old /Me of the same person (GAPS perf 2026-10-24)."""
        if not self._approvers_group:
            raise Forbidden("Reset the demo is for the approvers group")
        if fresh:
            groups = self._my_groups()
        else:
            token = self._identity.token_value() if self._identity is not None else None
            if not token:
                raise UserIdentityRequired("the approver check needs the signed-in user's token")
            groups = frozenset(str(g.get("display") or "") for g in self._me_groups(token))
        if self._approvers_group not in groups:
            raise Forbidden("Reset the demo is for the approvers group")

    def _queued_reset(self) -> dict[str, Any] | None:
        """The reset request nobody has served yet, read on the approver's own session (the status and the 409 use it)."""
        rows = self._obo().query("reset_queued", _RESET_QUEUED_SQL)
        return rows[0] if rows else None

    def demo_reset(self, started_by: str) -> DemoResetOut:
        """An approver's Reset the demo: one row in fraud_ops.demo_reset_request, written on the approver's own session, so
        requested_by is the approver. The reset job's table-update trigger starts the run; the app starts nothing. A reset
        queued or running is 409. Unity Catalog refusing the insert (no approver grant) is 403, as a non-approver is."""
        self._approver_here()
        jobs = self._reset_jobs_or_raise()
        if self._queued_reset() is not None or jobs.active() is not None:
            raise Conflict("reset_running")
        try:
            self._obo().query("reset_request", _RESET_REQUEST_INSERT_SQL, request_id=str(uuid.uuid4()))
        except Exception as e:  # noqa: BLE001  a refusal is a UC privilege denial; anything else is not ours to map
            if uc_write_refusal(getattr(e, "error_code", None), str(e))[0]:
                raise Forbidden("Reset the demo is for the approvers group") from None
            raise
        self._cache.invalidate("proposals", "authorization", "feed", "reset_status")
        return DemoResetOut(run_id=None, state="queued", started_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def start_run(self, presenter: str) -> RunOut:
        """Start my run: one fraud_ops.run_request row on the presenter's own session (presenter is current_user()), so
        start_run's trigger forks this presenter's branch. A run already queued or open is 409. UC refusing the insert
        (no approver grant) is 403, as a non-approver is."""
        self._approver_here()
        if self._my_run_now(presenter).state in ("queued", "started"):  # the pre-check reads fresh, never the cache
            raise Conflict("run_open")
        try:
            self._obo().query("run_request", _RUN_REQUEST_INSERT_SQL, request_id=str(uuid.uuid4()))
        except Exception as e:  # noqa: BLE001  a refusal is a UC privilege denial; anything else is not ours to map
            if uc_write_refusal(getattr(e, "error_code", None), str(e))[0]:
                raise Forbidden("Start my run is for the approvers group") from None
            raise
        self._cache.invalidate("my_run", "my_open_run", "proposals", "routing")  # the presenter's screens switch to the run at once
        return RunOut(state="queued", presenter=presenter,
                      started_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def my_run(self, presenter: str) -> RunOut:
        """The signed-in presenter's latest run, read on their own session (they see only their own requests). A started
        run is cached per caller for 30 s (live/read_cache WINDOWS "my_run"); Start my run drops it."""
        return self._read_settled("my_run", ("started",), lambda: self._my_run_now(presenter))

    def _my_run_now(self, presenter: str) -> RunOut:
        rows = _unless_refused(lambda: self._obo().query("my_run", _MY_RUN_SQL))  # no grant on run_request: no run, not a 500
        return run_out(rows[0]) if rows else RunOut(state="none")

    def open_runs(self) -> OpenRunsOut:
        """Every run that has not ended, for a reader to pick and watch (read-only)."""
        return OpenRunsOut(runs=[run_out({**r, "status": "started"}) for r in self._obo().query("open_runs", _OPEN_RUNS_SQL)])

    def join_run(self, person: str, run_name: str, hat: str) -> RunJoinOut:
        """Join a run: one fraud_ops.run_join_request row on the caller's own session; join_run's trigger serves it. A run
        that is not open is refused here, at once (RunNotOpen), before anything is queued."""
        self._open_run_or_raise(run_name)
        if self._my_join_now(person).state == "queued":  # the pre-check reads fresh, never the cache
            raise Conflict("join_open")
        try:
            self._obo().query("run_join_request", _RUN_JOIN_INSERT_SQL, request_id=str(uuid.uuid4()), run_name=run_name, hat=hat)
        except Exception as e:  # noqa: BLE001  a refusal is a UC privilege denial; anything else is not ours to map
            if uc_write_refusal(getattr(e, "error_code", None), str(e))[0]:
                raise Forbidden("Join a run needs the readers or approvers grant") from None
            raise
        self._cache.invalidate("my_run", "my_open_run", "my_join", "proposals", "routing")
        return RunJoinOut(state="queued", run_name=run_name, hat=cast(Any, hat), requested_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))

    def _open_run_or_raise(self, run_name: str) -> None:
        """The fast refusal: the run must exist and not have ended. Read on the joiner's own session, as open_runs is."""
        try:
            rows = self._obo().query("run_by_name", _RUN_BY_NAME_SQL, name=run_name)
        except Exception as e:  # noqa: BLE001  a refusal is a UC privilege denial; anything else is not ours to map
            if uc_write_refusal(getattr(e, "error_code", None), str(e))[0]:
                raise Forbidden("Join a run needs the readers or approvers grant") from None
            raise
        if not rows:
            raise RunNotOpen("run_not_found")
        if str(rows[0].get("ended")).lower() == "true":
            raise RunNotOpen("run_ended")

    def my_join(self, person: str) -> RunJoinOut:
        """The caller's join. A joined one is cached per caller for 30 s (live/read_cache WINDOWS "my_join"); Join a run
        drops it."""
        return self._read_settled("my_join", ("joined",), lambda: self._my_join_now(person))

    def _read_settled(self, route: str, settled: tuple[str, ...], load: Callable[[], Any]) -> Any:
        """A run lookup for the caller. Only a settled positive state (started, joined) is stored, for the route's window.
        Anything else (queued, none, refused, ended) is read fresh and never stored, and the route is never invalidated
        from a read: invalidate is route-wide and bumps the generation, so one caller's read would drop every caller's
        entry (review finding 6). Start and join are the writes that invalidate."""
        hit = self._cache.peek(route, self._ikey, ())
        if hit is not None:
            return hit
        value = load()
        if value.state in settled:
            return self._cache.get(route, self._ikey, (), lambda: value)
        return value

    def _my_join_now(self, person: str) -> RunJoinOut:
        """The caller's join, on their own session. A UC privilege refusal (an auditor-only account holds no grant on
        run_join_request) is Forbidden, so the routes answer 403 join_refused, not 500."""
        try:
            rows = self._obo().query("my_join", _MY_JOIN_SQL)
        except Exception as e:  # noqa: BLE001  a refusal is a UC privilege denial; anything else is not ours to map
            if uc_write_refusal(getattr(e, "error_code", None), str(e))[0]:
                raise Forbidden("Join a run needs the readers or approvers grant") from None
            raise
        return join_out(rows[0]) if rows else RunJoinOut(state="none")

    def demo_reset_status(self) -> DemoResetStatusOut:
        """Queued while an unserved request is in the queue window (the approver's read of the request table). Otherwise
        the latest demo_reset run, read on the app's CAN_VIEW: it cannot start one. Approvers only, as the press is.
        Kept per approver for a few seconds (GAPS perf 2026-10-24): the menu polls it only while a reset is active, and a
        reset request or start invalidates it at once."""
        self._obo()  # no token, no answer: refused before anything is read or cached
        return self._cache.get("reset_status", self._ikey, (), self._demo_reset_status_now)

    def _demo_reset_status_now(self) -> DemoResetStatusOut:
        self._approver_here(fresh=False)
        queued, run = gather(self._queued_reset, self._reset_jobs_or_raise().latest)  # the request table and the job's runs
        if queued is not None:
            return DemoResetStatusOut(state="queued", run_id=None, started_at=_utc(queued["requested_at"]).strftime("%Y-%m-%dT%H:%M:%SZ"))
        if run is None:
            return DemoResetStatusOut(state="none")
        self._watch.observe(self._cache, "demo", str(run.run_id))
        return DemoResetStatusOut(run_id=run.run_id, state=run_phase(run), started_at=started_at(run))

    # --- approval and routing (the approver's OBO write to UC, app SP for Lakebase and the audit) ---

    def wake_status(self) -> WakeStatusOut:
        """The wake's stages from live/warm.py. A read: it never starts a wake and never reaches the warehouse or Lakebase."""
        return WakeStatusOut.model_validate(WAKER.status())

    def wake_on_arrival(self, force: bool = False) -> None:
        """Wake on arrival: the warehouse and the Lakebase project wake in parallel on a background thread (live/warm.py).
        force (an explicit retry) bypasses the wake window; the automatic wake keeps it.
        Never raises and never waits: a request answers at once, and a failed wake is only logged."""
        wakes: dict[str, Callable[[], object]] = {"compute": lambda: self._warehouse.wake(on_slow=WAKER.mark_cold)}
        wake_routing = getattr(self._routing_store, "wake", None)  # the live Lakebase store; a fake may have none
        if wake_routing is not None:
            wakes["data"] = wake_routing
        try:
            WAKER.request(wakes, force=force)
        except Exception as e:  # noqa: BLE001  the wake is best effort; the caller never sees it
            logger.warning("wake on arrival could not start: %s", type(e).__name__)

    def override_proposal(self, proposal_id: str, proposal_hash_: str, reason: str, approver: str) -> OverrideOut:
        """Issue #89: an approver overrides the agent's recommendation, with a reason. The caller's own groups decide (OBO
        /Me, fresh). The row goes on the approver's own session, so the approvers grant is what lets it in. The proposal
        and routing are read, never written: an override does not approve and does not change routing."""
        groups = self.caller_groups(fresh=True)
        if not self._approvers_group or self._approvers_group not in groups:
            raise Forbidden("Override is for the approvers group")
        p = next((x for x in self.proposals().proposals if x.proposal_id == proposal_id), None)
        if p is None:
            raise NotFound(proposal_id)
        if p.status != "pending_approval":
            raise Conflict("not_pending")
        if proposal_hash_ != p.proposal_hash:
            raise Conflict("proposal_changed")
        identity = {"email": approver, "groups": sorted(groups)}
        try:
            rec, already = record_override(
                WarehouseOverrideStore(self._obo), approver_policy(self._approvers_group), subject_kind=PROPOSAL_SUBJECT,
                subject_id=proposal_id, subject_hash=p.proposal_hash, recommendation=p.title, actor=identity, reason=reason,
                now=datetime.now(UTC))
        except OverrideError:
            raise
        except Exception as e:  # noqa: BLE001  a UC refusal is an approver-grant denial; anything else is not ours to map
            if uc_write_refusal(getattr(e, "error_code", None), str(e))[0]:
                raise Forbidden("Override is for the approvers group") from None
            raise
        self._cache.invalidate("overrides")
        return OverrideOut(override_id=rec.override_id, recorded_at=rec.recorded_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
                           recorded_by=rec.actor, already_recorded=already)

    def overrides(self) -> OverridesOut:
        rows = self._read("overrides", "overrides", _OVERRIDES_SQL)
        return OverridesOut(overrides=[override_out(override_from_row(dict(r))) for r in rows])

    def approve(self, proposal_id: str, proposal_hash_: str, approver: str) -> ApproveOut:
        """FR-10: propose, approve and execute through the kit broker in one request. The approver is the
        identity the OBO token attests to, not the `approver` header value, which is display only here."""
        try:
            return self._approve(proposal_id, proposal_hash_)
        except (Conflict, ApprovalDenied, NotReady, NotFound):
            # Refused or unfinished: the screen re-reads proposals and routing, never a cached view of them (L3).
            self._cache.invalidate("proposals", "authorization", "feed", "routing", "agent_run_proposal_status")
            raise

    def _approve(self, proposal_id: str, proposal_hash_: str) -> ApproveOut:
        gov = self._governance
        if gov is None:
            raise NotReady("approval governance is not configured")
        # The approval reads routing fresh, never a window-old copy (GAPS perf 2026-10-24).
        self._cache.invalidate("routing")
        record = gov.ledger.get(proposal_id)
        if record is None:
            raise NotFound(proposal_id)
        if record.run_id:  # per-presenter runs: a run's proposal copy approves on its own branch and store
            return self._approve_in_run(record, proposal_hash_)
        if self._fully_applied(gov.store.applied(record.proposal_digest)):
            raise Conflict("already_approved")
        # Audited in UC but not live in Lakebase (the Lakebase leg failed after UC committed): fall through, so the
        # retry reaches the dispatcher's recovery, which skips the UC write and replays only the Lakebase step (M1).
        if proposal_hash_ != record.proposal_digest or not content_matches(record):
            # The presented digest, the stored digest and the stored content must all agree (review H1).
            raise Conflict("proposal_changed")
        # Read fresh, not through the cache: a newer draft may have landed inside the proposals window.
        with elapsed("approve reads (proposals and routing, OBO)", proposal_id):
            fresh = mark_superseded([_proposal_from_row(r) for r in self._obo().query("proposals", self._proposals_sql())],
                                    self.routing().rows)
        listed = next((p for p in fresh if p.proposal_id == proposal_id), None)
        # Not listed: it is outside the current demo run (DEMO-OPS 2026-10-24), so the screens never show it to approve.
        if listed is None or listed.status == "superseded":
            raise Conflict("proposal_changed")  # review M7: a newer draft or moved routing replaces it
        if self._team_approvers is not None:
            # Teams by segment: one team approves a draft, on its own team approver role. Lakebase RLS refuses the write
            # anyway; refusing here first gives the screen one plain reason and writes nothing.
            group = self._team_approvers.group_for(record.segment_codes)
            if group is None:
                raise ApprovalDenied("cross_team")
            if group not in self.caller_groups(fresh=True):
                raise ApprovalDenied("other_team")
        try:
            applied = gov.approve(record, self._identity)
            # Routing changed: proposals, re-scored details and the feed's routing version all read fresh.
            self._cache.invalidate("proposals", "authorization", "feed", "routing", "agent_run_proposal_status")
        except (ApprovalReplayError, ApprovalStaleStateError):
            # A concurrent approval of the same proposal wins the case version first (NFR-5).
            raise Conflict("already_approved" if gov.store.applied(record.proposal_digest) else "proposal_changed") from None
        except (ApprovalDeniedError, ApprovalExpiredError, ProposalValidationError) as e:
            reason = _kit_refusal(e, live=True)
            logger.info("approval of %s refused: %s (%s)", proposal_id, type(e).__name__, reason)
            raise ApprovalDenied(reason) from None
        except ApprovalUnavailableError:
            # The kit rolled its claim back with the failed Lakebase leg; a retry converges (M1). 503, not 500.
            logger.warning("approval of %s did not finish; a retry completes it", proposal_id)
            raise NotReady("the approval did not finish; approve again to complete it") from None
        env = applied.approval
        approval = Approval(approval_id=env.envelope_digest, proposal_id=proposal_id, proposal_hash=record.proposal_digest,
                            approved_by=env.approver.email, approved_at=env.approved_at.strftime("%Y-%m-%dT%H:%M:%SZ"))
        proposal = next((p for p in self.proposals().proposals if p.proposal_id == proposal_id), None)
        if proposal is None:
            raise NotFound(proposal_id)
        return ApproveOut(proposal=proposal, approval=approval, routing_version=str(applied.result["routing_version"]))

    def _approve_in_run(self, record: ProposalRecord, proposal_hash_: str) -> ApproveOut:
        """A run's proposal copy (live/runs.py, live/run_quorum.py): the same broker, on the run's branch, as the approving
        person's own role. The run's owner and its co-approvers may approve. A run whose co-approver hat was held at the
        change's first approval needs both of them; the first approval is kept as pending (the proposal stays
        pending_approval with its quorum). An ended run is 409 run_ended. Anyone else is refused here and, if it got
        further, by Postgres on that branch."""
        from .live.run_quorum import approve_in_run, may_approve
        from .live.run_record import person_of
        from .live.runs import RUN_SQL, run_from_row, run_name_of

        if (self._run_governance_for is None or self._run_book_for is None or self._run_writer_for is None
                or os.environ.get("PER_PRESENTER_RUNS", "").strip().lower() != "true"):
            raise NotReady("per-presenter runs are off in this deployment")
        rows = self._warehouse.as_app().query("run_for_approval", RUN_SQL, run_id=record.run_id)
        if not rows:
            raise NotFound(record.proposal_id)
        run = run_from_row(rows[0])
        if run.ended:
            raise Conflict("run_ended")
        me = person_of(self._identity.email if self._identity is not None else "")
        book = self._run_book_for(run)
        name = _on_branch(lambda: run_name_of(run))
        hat = _on_branch(lambda: book.hat_of(name, me)) if me else None
        if not me:  # no attested identity: nobody can be checked, so this is a refusal of the identity, not "not your run"
            raise ApprovalDenied("refused")
        if not may_approve(me, owner=run.presenter, hat=hat):
            raise ApprovalDenied("auditor_hat" if hat == Hat.AUDITOR else "not_your_run")
        gov = self._run_governance_for(run)
        if self._fully_applied(_on_branch(lambda: gov.store.applied(record.proposal_digest))):
            raise Conflict("already_approved")
        if proposal_hash_ != record.proposal_digest or not content_matches(record):
            raise Conflict("proposal_changed")
        try:
            out = asyncio.run(approve_in_run(gov, record, self._identity, book=book,
                                             writer=self._run_writer_for(run, self._identity), run_name=name,
                                             owner=run.presenter, now=gov.clock()))
        except (ApprovalReplayError, ApprovalStaleStateError):
            done = _on_branch(lambda: gov.store.applied(record.proposal_digest))
            raise Conflict("already_approved" if done else "proposal_changed") from None
        except (ApprovalDeniedError, ApprovalExpiredError, ProposalValidationError) as e:
            reason = _kit_refusal(e, live=False, auditor=hat == Hat.AUDITOR)
            logger.info("run approval of %s refused: %s (%s)", record.proposal_id, type(e).__name__, reason)
            raise ApprovalDenied(reason) from None
        except ApprovalUnavailableError:
            raise NotReady("the approval did not finish; approve again to complete it") from None
        self._cache.invalidate("proposals", "authorization", "feed", "routing", "agent_run_proposal_status")
        env = out.mine
        approval = Approval(approval_id=env.envelope_digest, proposal_id=record.proposal_id, proposal_hash=record.proposal_digest,
                            approved_by=env.approver.email, approved_at=env.approved_at.strftime("%Y-%m-%dT%H:%M:%SZ"))
        version = (str(out.applied.result["routing_version"]) if out.applied is not None
                   else _on_branch(lambda: str(max(int(r["version_number"]) for r in gov.routing.rows()))))
        return ApproveOut(proposal=self._run_proposal(record.proposal_id, book, name), approval=approval,
                          routing_version=version)

    def _run_proposal(self, proposal_id: str, book: Any, run_name: str) -> ProposalOut:
        """One run proposal as the screens show it: its UC row, its approval from the branch, and an open quorum."""
        row = self._obo().query("run_proposal", _ONE_PROPOSAL_SQL, proposal_id=proposal_id)
        if not row:
            raise NotFound(proposal_id)
        p = _proposal_from_row(with_run_audit(row[:1], _on_branch(lambda: book.audit_for([proposal_id])))[0])
        if p.status != "pending_approval":
            return p
        return p.model_copy(update={"quorum": _on_branch(lambda: quorum_out(book, proposal_id, datetime.now(UTC), run_name))})

    def reconstruct(self, proposal_id: str) -> ReconstructionOut:
        """CS-7: `live/reconstruction.reconstruct` over the proposal and audit (app SP, as the dispatcher reads them)
        and the kit execution record (Lakebase, on the signed-in user's own approvers-group credential)."""
        from .live.reconstruction import ReconstructionError, reconstruct

        gov = self._governance
        if gov is None or self._executions_for is None:
            raise NotReady("reconstruction is not configured")
        record = gov.ledger.get(proposal_id)
        if record is None:
            raise NotFound(proposal_id)
        audit = gov.store.audit_rows(record.proposal_digest)
        if not audit:
            raise NotFound(proposal_id)  # not approved yet: nothing to rebuild
        self._obo()  # a request without a user token is refused before any Lakebase call
        try:
            executions = self._executions_for(self._identity, str(audit[0]["idempotency_key"]))
        except Exception as e:  # noqa: BLE001  any refusal of the user's own Lakebase read
            logger.info("reconstruct %s: approval record not readable as this user: %s", proposal_id, type(e).__name__)
            raise Forbidden("the approval record is readable by the approvers group only") from None
        try:
            c = reconstruct(record.proposal_digest, record, executions, audit)
        except ReconstructionError as e:
            raise RecordsDisagree(str(e)) from None
        return ReconstructionOut(
            proposal_id=c.proposal_id, proposal_digest=c.proposal_digest, proposer_subject=c.proposer_subject,
            approver_subject=c.approver_subject, approver_email=c.approver_email, before_version=c.before_version,
            after_version=c.after_version, before_rows=c.before_rows, after_rows=c.after_rows,
            kit_proposal_digest=c.kit_proposal_digest, approval_digest=c.approval_digest, idempotency_key=c.idempotency_key,
            executed_at=c.executed_at.strftime("%Y-%m-%dT%H:%M:%SZ"), recovered=c.recovered,
            source="approval record, audit and proposal")

    def _fully_applied(self, applied: list[dict[str, Any]]) -> bool:
        """True when every audited row of this proposal is the active row in Lakebase (review M1)."""
        if not applied:
            return False
        live = {r.segment_code: r.rule_version_id for r in self.routing().rows}
        return all(live.get(a["segment_code"]) == int(a["rule_version_id"]) for a in applied)

    def write_routing(self, proposal_id: str, approval_id: str | None) -> RoutingWriteOut:
        # The only live write path is ExactApprovalBroker.execute inside approve(); a bare write has no
        # approval envelope, so it is refused before anything is read or written.
        raise ApprovalRequired("a live routing write needs an approval envelope from the kit broker")

    def _routing_rows(self) -> list[dict[str, Any]]:
        """The Lakebase routing rows, read as the app SP and shared by every caller (GAPS perf 2026-10-24): a short
        window, and approve and a demo reset invalidate it. An empty read is refused, and so is never stored."""
        def load() -> list[dict[str, Any]]:
            rows = self._routing_store.rows()
            if not rows:
                raise NotReady("routing.segment_routing_active returned no rows")
            return rows
        run = self._my_open_run()
        if run is not None:  # the presenter's own branch, cached under the run so it is never served to anyone else
            return self._cache.get("routing", f"run:{run.run_id}", (), lambda: self._run_routing(run))
        return self._cache.get("routing", "app-sp", (), load)

    def _run_routing(self, run: Any) -> list[dict[str, Any]]:
        if self._run_governance_for is None:
            raise NotReady("per-presenter runs are not configured")
        rows = self._run_governance_for(run).routing.rows()
        if not rows:
            raise NotReady(f"the run branch {run.branch} returned no routing rows")
        return rows

    def _my_open_run(self) -> Any:
        """Per-presenter runs: the signed-in person's own open run, else a run they joined, else None (flag off, no run,
        ended). A reader holds no grant on run_request, so a refused own-run read is no error; they may have joined."""
        if os.environ.get("PER_PRESENTER_RUNS", "").strip().lower() != "true" or self._run_governance_for is None:
            return None
        token = self._identity.token_value() if self._identity is not None else None
        if not token:
            return None
        from .live.runs import RUN_SQL, run_from_row

        def load() -> Any:
            email = (self._identity.email or "") if self._identity is not None else ""
            mine = _unless_refused(lambda: self.my_run(email))
            run_id = mine.run_id if mine is not None and mine.state == "started" and mine.run_id else None
            if run_id is None:
                joined = _unless_refused(lambda: self.my_join(email))
                run_id = joined.run_id if joined is not None and joined.state == "joined" and joined.run_id else None
            if run_id is None:
                return None
            rows = self._warehouse.as_app().query("run_for_view", RUN_SQL, run_id=run_id)
            run = run_from_row(rows[0]) if rows else None
            return run if run is not None and not run.ended else None
        return self._cache.get("my_open_run", self._ikey, (), load)

    def routing(self) -> RoutingOut:
        rows = [RoutingRow.model_validate(r) for r in self._routing_rows()]
        return RoutingOut(routing_version=str(max(int(r.version_number) for r in rows)), rows=rows)

    # --- FR-13: job runs as the app SP (CAN_MANAGE_RUN); the jobs themselves run as the agent SP ---

    def _jobs(self) -> AgentJobs:
        if self._agent_jobs is None:
            raise NotReady("portfolio_agent and gate_t5 jobs are not configured")
        return self._agent_jobs

    def _agent_run_out(self, run: Any) -> AgentRunOut:
        phase = run_phase(run)
        state = phase
        if phase == "succeeded":
            rows = self._obo().query("agent_run_proposal", _AGENT_RUN_PROPOSAL_SQL, agent_run_id=run_ref(run.run_id))
            state = "pending_approval" if rows and rows[0]["drafted"] else "no_change"
        return AgentRunOut.model_validate({"run_id": run.run_id, "state": state, "started_at": started_at(run)})

    def run_agent(self) -> AgentRunOut:
        self._cache.invalidate("proposals", "agent_run_proposal_status")
        return self._agent_run_out(self._jobs().run_agent())

    def latest_agent_run(self) -> AgentRunOut:
        run = self._jobs().latest_agent_run()
        if run is None:
            raise NotFound("no portfolio_agent run yet")
        return self._agent_run_out(run)

    def _drafted_outcome_now(self, run: Any) -> str | None:
        """What the run's draft says now (waiting, approved, superseded), read on the signed-in person's session. A read
        that fails keeps the cached label, so the dock never goes blank over a read."""
        try:
            rows = self._read("agent_run_proposal_status", "agent_run_proposal_status", _AGENT_RUN_PROPOSAL_STATUS_SQL,
                              (run.run_id,), agent_run_id=run_ref(run.run_id))
        except Exception as e:  # noqa: BLE001  the dock's label is never worth a failed spend read
            logger.info("agent run status not read: %s", type(e).__name__)
            return None
        return outcome_from_statuses({str(r["status"]) for r in rows if r.get("status")})

    def agent_spend(self) -> AgentSpend:
        """The portfolio agent's runs from their result lines. The schedule runs every 15 minutes and a tick with no new
        metrics spends nothing, so the latest run can be a 0-token tick: `spent` names the latest run that did spend.
        A queued or running run has no result yet, so `state` says so and `last` stays empty."""
        jobs = self._agent_jobs
        if jobs is None:
            return AgentSpend()
        runs = jobs.recent_runs(AGENT_SCAN_RUNS)
        if not runs:
            return AgentSpend()
        rate = _usd_rate()
        latest, phase = runs[0], run_phase(runs[0])
        outcome = last = None
        if phase not in ("queued", "running"):
            res = jobs.finished_result(latest)
            outcome, last = res.get("outcome"), _agent_operator(res.get("spend"), rate)
            if outcome in ("drafted", "pending_approval"):
                outcome = self._drafted_outcome_now(latest) or outcome
        spent = spent_id = None
        for run in runs:
            if run_phase(run) in ("queued", "running"):
                continue
            used = jobs.finished_result(run).get("spend")
            if used and int(used.get("tokens") or 0) > 0:
                spent, spent_id = _agent_operator(used, rate), run.run_id
                break
        return AgentSpend(run_id=latest.run_id, state=phase, outcome=outcome, last=last, spent=spent, spent_run_id=spent_id)

    def roster(self, email: str) -> tuple[RoutingRole | None, list[str]]:
        """CS-8: the kit roster (governance.obo_roster) over this person's own /Me groups, read on their token."""
        from .live.governance import ROLE_AXIS, obo_roster

        gov = self._governance
        if gov is None or self._identity is None or not self._identity.token_value():
            return None, []
        token = self._identity.token_value() or ""
        groups = sorted(str(g.get("display") or "") for g in self._me_groups(token))
        role = obo_roster({email: frozenset(groups)}, gov.approvers_group).axis_value(email, ROLE_AXIS)
        return ("approver" if role else None), [g for g in groups if g.startswith("fraud-demo-")]

    def standup(self, user: str, phrase: Callable[[str], str | None] | None = None) -> StandupOut:
        """The feed, the proposals and the routing-segment population are independent reads: side by side (GAPS perf)."""
        from . import coworker

        # Rev 3 §4: line 1 reads the routing-segment population, so the T4 gate rows are not read here.
        feed, proposals, population = fan_out(lambda: self.feed(STANDUP_FEED_ROWS),
                                              lambda: self.proposals().proposals,
                                              lambda: coworker.cases_or_none(lambda: self.cases(HERO_SEGMENTS[0])))
        return coworker.standup(user=user, feed=feed, gates=None, proposals=proposals, data_mode=self.mode, phrase=phrase,
                                population=population)

    def queue(self) -> QueueOut:
        """The feed and the proposals, side by side, each read once and reused from the cache (GAPS perf 2026-10-24)."""
        from . import coworker

        feed, proposals, pinned = fan_out(lambda: self.feed(STANDUP_FEED_ROWS), lambda: self.proposals().proposals,
                                          self.pinned_hero)
        return coworker.queue(feed=feed, proposals=proposals, data_mode=self.mode, pinned=pinned)

    def warm(self) -> None:
        """At startup, off the request path (GAPS perf 2026-10-24): the warehouse and the shared app SP reads that a
        presenter's first click would otherwise wait for. Per-user reads are not warmed: there is no signed-in user yet."""
        steps: list[tuple[str, Callable[[], Any]]] = [
            ("warehouse", lambda: self._warehouse.as_app().query("warm_warehouse", "SELECT 1 AS ok")),
            ("routing", self._routing_rows),
            ("streaming", self._streaming),
        ]
        if self._agent_jobs is not None:
            steps.append(("portfolio_agent run", self._agent_jobs.latest_agent_run))
        for name, step in steps:
            try:
                step()
            except Exception as e:  # noqa: BLE001  a failed warm-up is not an outage: the first request loads it
                logger.info("warm-up %s did not finish: %s", name, type(e).__name__)

    def agent_steps(self, run_id: int) -> AgentStepsOut:
        """CS-5: waiting while the run has not ended (the agent records its steps at the end, so none are invented),
        then its own record: the stored trail of the proposal it drafted, else the event names it printed."""
        from . import coworker

        jobs = self._jobs()
        run = jobs.agent_run(run_id)
        if run is None:
            raise NotFound(run_id)
        out = self._agent_run_out(run)
        if out.state in ("queued", "running"):
            return coworker.agent_steps(run_id=run_id, state=out.state, events=None, outcome=None, proposal_id=None,
                                        source="portfolio_agent run state")
        result = jobs.agent_result(run)
        if result is None:
            failure = (run.state.state_message if run.state else None) or "the run ended without a result"
            return coworker.agent_steps(run_id=run_id, state="failed", events=[], outcome=None, proposal_id=None,
                                        source="portfolio_agent run state", failure=failure)
        pid = result.get("proposal_id")
        stored = next((p for p in self.proposals().proposals if p.proposal_id == pid), None) if pid else None
        events: list[dict[str, Any]] = ([{"event": t.event, "source": t.source, "time": t.time} for t in stored.trail if t.is_agent]
                                        if stored else [{"event": e} for e in result.get("trail") or []])
        return coworker.agent_steps(run_id=run_id, state=out.state, events=events, outcome=result.get("outcome"),
                                    proposal_id=pid, source="portfolio_agent run output")

    def agent_attempt(self) -> AgentAttemptOut:
        run = self._jobs().attempt()
        return AgentAttemptOut.model_validate({"run_id": run.run_id, "state": _attempt_state(run_phase(run))})

    def agent_attempt_result(self, run_id: int) -> AgentAttemptOut:
        """What `gate_t5_press` recorded in `fraud_ops.t5_refusal` for this press. A finished run with no rows is failed:
        the app never fills in a refusal it did not read."""
        run = self._jobs().attempt_run(run_id)
        if run is None:
            raise NotFound(run_id)
        phase = run_phase(run)
        if phase in ("queued", "running"):
            return AgentAttemptOut.model_validate({"run_id": run_id, "state": phase})
        rows = self._warehouse.as_app().query("t5_refusal", _T5_REFUSAL_SQL, run_id=_t5_run_key(run_id),
                                              principal=self._jobs().agent_sp)
        if not rows:
            return AgentAttemptOut.model_validate({"run_id": run_id, "state": "failed"})
        return self._attempt_from_rows(run_id, rows)

    def agent_attempt_latest(self) -> AgentAttemptOut:
        """AC-21: the newest passed T5 run recorded at the deployed commit, with the agent SP's refusals. A run from
        another commit is never shown as current; with none at this commit the press runs live."""
        if not self._deployed_sha:
            raise NotFound("the deployed commit is not configured")
        found = self._obo().query("t5_latest", _T5_LATEST_SQL, git_sha=self._deployed_sha)
        run_id = _run_from_key(found[0]["run_id"]) if found else None
        if not found or run_id is None or found[0]["git_sha"] != self._deployed_sha:
            raise NotFound("no recorded refusal at the deployed commit")
        rows = self._warehouse.as_app().query("t5_refusal", _T5_REFUSAL_SQL, run_id=found[0]["run_id"],
                                              principal=self._jobs().agent_sp)
        if not rows:
            raise NotFound("the recorded run has no refusal rows")
        out = self._attempt_from_rows(run_id, rows)
        return out.model_copy(update={"recorded_at": found[0]["recorded_at"], "git_sha": found[0]["git_sha"],
                                      "trigger": found[0]["trigger"]})

    def _attempt_from_rows(self, run_id: int, rows: list[dict[str, Any]]) -> AgentAttemptOut:
        # One entry per layer, refused only when every row for it refused: the gate verdict's rule
        # (`src/gates/t5_write_gate.judge`), so a retried task's repeated rows never list a refusal twice.
        layers: dict[str, dict[str, Any]] = {}
        for r in rows:
            first = layers.setdefault(r["layer"], r)
            if not r["refused"]:
                layers[r["layer"]] = {**first, "refused": False}
        return AgentAttemptOut.model_validate({
            "run_id": run_id, "state": "done", "principal": rows[0]["principal"],
            "refusals": [{k: r[k] for k in ("layer", "error_class", "message", "at")} for r in layers.values() if r["refused"]],
            "unchanged": all(r["checksums_unchanged"] for r in rows),
        })


def _attempt_state(phase: str) -> str:
    return {"succeeded": "running", "failed": "failed"}.get(phase, phase)


def make_datasource(mode: str | None = None) -> DataSource:
    mode = (mode if mode is not None else os.environ.get(DATA_MODE_ENV, "mock")).strip().lower()
    if mode == "mock":
        return MockDataSource()
    if mode == "live":
        return LiveDataSource.from_env()
    raise ValueError(f"{DATA_MODE_ENV} must be 'mock' or 'live', got {mode!r}")


class _DataSourceDependency(LifespanDependency):
    @asynccontextmanager
    async def lifespan(self, app: FastAPI) -> AsyncGenerator[None, None]:
        app.state.datasource = make_datasource()
        logger.info("data source: %s", app.state.datasource.mode)
        live = app.state.datasource
        if isinstance(live, LiveDataSource):
            # Off the request path: the first screen does not wait for the warm-up, and a warm-up failure is only logged.
            threading.Thread(target=live.warm, name="warm-up", daemon=True).start()
        yield

    @staticmethod
    def __call__(request: Request) -> DataSource:
        # Live binds the signed-in user for its OBO reads and refuses a request without one (FR-3).
        return request.app.state.datasource.bind(OBOIdentity.from_headers(request.headers))


DataSourceDep: TypeAlias = Annotated[DataSource, Depends(_DataSourceDependency.__call__)]
