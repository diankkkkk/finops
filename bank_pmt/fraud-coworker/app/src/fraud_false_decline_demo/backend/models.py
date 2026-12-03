"""API models. Scoring payloads reuse the contract models unchanged; everything else is named after
the gate 1 data model columns it will be read from in live mode (`transaction.authorization`,
`idm_ext.auth_ground_truth`, Lakebase `routing.segment_routing_active`)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .. import __version__
from .contract import ScoringRequest, ScoringResponse


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VersionOut(BaseModel):
    version: str

    @classmethod
    def from_metadata(cls):
        return cls(version=__version__)


class AuthContext(_Strict):
    """What the scoring call doesn't carry: account facts, ground truth, and the host's outcome."""

    account_tier: Literal["standard", "gold", "platinum", "enterprise"]
    tenure_days: int
    is_hero_cohort: bool
    is_fraud: bool
    label_source: str
    auth_status: Literal["approved", "declined", "referral"]
    response_code: str
    # Static rules that added points under the routing row that scored this one (empty off network DI).
    rules_fired: list[str]
    # Demo-script presentation for the hero (beat 1); None elsewhere. Not part of the gate 1 Interface.
    cardholder_name: str | None
    merchant_name: str | None
    merchant_city: str | None
    merchant_utc_offset_min: int
    # When the host received this one (fraud_ops.feed_event.scored_at), so the feed reads in arrival order. The request's
    # own time stays request.request_timestamp. None off the live feed (the mock fixture, a rescored history row).
    received_at: str | None = None


class AuthorizationOut(_Strict):
    """One scored authorization: the request as sent, the response as returned, plus context."""

    request: ScoringRequest
    response: ScoringResponse
    context: AuthContext


class FeedOut(_Strict):
    items: list[AuthorizationOut]
    streaming: bool
    cursor: int
    total: int
    routing_version: str
    data_mode: Literal["mock", "live"]
    # Per-presenter runs, presenter view: the run whose routing decided the items in view (None: live routing).
    run_id: str | None = None


class FeedStateOut(_Strict):
    streaming: bool
    cursor: int


class RecordedResponse(_Strict):
    """The endpoint's response to the injector record at the routing version it was picked on. Beat 4 shows it
    beside the response now, so it carries the figures that side shows: the deciding source's score, its decline
    threshold and the issuer model's score. Every one is a field of the recorded response."""

    routing_version: str
    recommendation: Literal["approve", "review", "decline"]
    deciding_source: str
    deciding_score: float
    decline_threshold: float
    issuer_score: float

    @classmethod
    def of(cls, r: ScoringResponse) -> RecordedResponse:
        score = {s.source: s.score for s in r.scores}
        # network_di_rules is the network score plus static rules: the score that decides is the network score.
        decider = "network_di" if r.deciding_source == "network_di_rules" else r.deciding_source
        return cls(routing_version=r.routing_version, recommendation=r.recommendation, deciding_source=r.deciding_source,
                   deciding_score=score[decider], decline_threshold=r.decline_threshold, issuer_score=score["issuer_inhouse"])


class InjectOut(_Strict):
    """FR-4 next-authorization injector. `item` is the endpoint's response now, appended to the feed with
    `injected = true`. `picked_at` is the recorded response from `fraud_ops.injector_pick`, the version-N side."""

    pick_id: str
    item: AuthorizationOut
    picked_at: RecordedResponse


class RoutingRow(_Strict):
    segment_code: str
    deciding_source: str
    decline_threshold: float
    review_threshold: float
    static_rules: list[dict[str, Any]]
    fraud_rule_id: int
    rule_version_id: int
    version_number: str
    updated_at: str | None


class RoutingOut(_Strict):
    routing_version: str
    rows: list[RoutingRow]


class SegmentMetric(_Strict):
    segment_code: str
    score_source: str
    n_auth: int
    n_good: int
    n_fraud: int
    declined_good: int
    declined_fraud: int
    false_decline_rate: float
    fraud_catch: float | None  # None when the segment had no fraud in the window (catch is undefined, not zero)
    approval_rate: float
    is_hero_segment: bool


class ComparisonOut(_Strict):
    window: str
    sources: list[str]
    hero_segments: list[str]
    segments: list[SegmentMetric]


class CohortMetric(_Strict):
    """One source on the routing cohort: the hero segments' `SourceMatrixRow`s summed, each declined count being
    round(n * rate) as AC-8 derives them, rates as count over count. Only rows with a measured rate are summed."""

    score_source: str
    n_good: int
    n_fraud: int
    declined_good: int
    declined_fraud: int
    false_decline_rate: float
    fraud_catch: float | None  # None when the cohort had no fraud in the window (catch is undefined, not zero)


class CohortOut(_Strict):
    """The comparison screen's cohort tiles, pooled here so no rate is computed in the browser (NFR-7). Built from
    the same T4 run's rows `GET /api/source-matrix` serves, so the tiles are on the matrix's basis (each source at
    `matrix_catch` fraud catch, chosen per segment on validation, measured on test) and sit inside its hero rows.
    `source` says whether those are `fraud_ops.t4_source_matrix` or the mock fixture."""

    window: str
    source: Literal["fraud_ops.t4_source_matrix", "mock fixture"]
    t4_run_id: str
    matrix_catch: float
    hero_segments: list[str]
    sources: list[CohortMetric]


class FeedSummaryOut(_Strict):
    """The feed's ground-truth line for the latest `limit` authorizations, the same rows `GET /api/feed` returns.
    Additive to `FeedOut`, which is frozen. `interchange_lost` is amount_requested times `interchange_rate` over
    the declined good customers, summed across currencies, rounded to cents (NFR-7)."""

    cursor: int
    in_view: int
    declined_good: int
    interchange_lost: float
    interchange_rate: float


class T4SegmentRow(_Strict):
    """One `fraud_ops.t4_offline_result` row with `split = 'test'`: one segment, all card tiers, at the hero t*.
    Baseline is the routing v1 decision (network score plus static rules); in-house is the issuer model."""

    segment_code: str
    n_good: int
    n_fraud: int
    fdr_baseline: float
    fdr_inhouse: float
    catch_baseline: float
    catch_inhouse: float


class CasesOut(_Strict):
    """"Cases like it" on the detail screen: the T4 segment rows behind one authorization (AC-8 trace).
    A hero-cohort authorization gets the routing cohort, the rest their own segment. The pooled rates are
    counts over `rows`, each declined count being round(n * rate) as AC-8 derives them. `source` says
    whether the rows are the T4 table or the mock fixture, and the screen prints it when mock."""

    t4_run_id: str
    source: Literal["fraud_ops.t4_offline_result", "mock fixture"]
    window: str
    segment_codes: list[str]
    rows: list[T4SegmentRow]
    n_good: int
    n_fraud: int
    fdr_baseline: float
    fdr_inhouse: float
    catch_baseline: float
    catch_inhouse: float
    # 1 - fdr_inhouse / fdr_baseline on the pooled counts: the screens' "fewer" figure (Demo PRD Rev 3 §4), worked out
    # here so no screen computes a rate (NFR-7).
    relative_reduction: float
    # The issuer model's decline threshold in these rows (0 to 999): the hero t* the T4 run chose on validation.
    t_star: float


class SourceMatrixRow(_Strict):
    """One `fraud_ops.t4_source_matrix` row (gate 1 AC-25): one source in one segment, at the threshold chosen on the
    validation window for the same 80% fraud catch, measured on the test window. `is_lowest_fdr` is the T4
    job's flag, never recomputed here or in the browser."""

    segment_code: str
    source: str
    n_good: int
    n_fraud: int
    threshold_used: float
    fdr: float | None
    catch: float | None
    is_lowest_fdr: bool


class SourceMatrixOut(_Strict):
    """Beat 2: which source has the fewest false declines in each segment, at equal fraud catch. Additive to
    `ComparisonOut`, which is frozen in the contract snapshot. `source` says whether the rows are the T4 table
    or the mock fixture, and the screen prints it when mock."""

    t4_run_id: str
    source: Literal["fraud_ops.t4_source_matrix", "mock fixture"]
    window: str
    matrix_catch: float  # the fraud catch every source is held to on validation (gate 1 MATRIX_CATCH)
    sources: list[str]
    hero_segments: list[str]
    rows: list[SourceMatrixRow]


class Replay(_Strict):
    window: str
    approvals_recovered: int
    fraud_caught_baseline: int
    fraud_caught_proposed: int
    fraud_loss_delta: float
    avg_fraud_amount: float
    avg_ticket: float
    interchange_rate: float
    revenue_kept: float
    representative: bool


class TrailCheck(_Strict):
    """CS-6: what was actually checked for one record row, and the result. "not_checked" says why, plainly."""

    status: Literal["passed", "failed", "not_checked"]
    kind: Literal["digest", "agent_step", "approval_audit", "routing_write", "row_hash"]
    detail: str


class TrailRow(_Strict):
    seq: int
    event: str
    source: str
    time: str
    content_hash: str
    is_agent: bool = True
    actor_identity: str | None = None
    # Computed when the proposals are read (coworker.record_checks); None only before that runs.
    check: TrailCheck | None = None


class Approval(_Strict):
    approval_id: str
    proposal_id: str
    proposal_hash: str
    approved_by: str
    approved_at: str


class QuorumOut(_Strict):
    """Two-person approval in a run (ADR 0023 item 7): how many approvals the change needs, who has approved, and until
    when the first approval counts (the approval window)."""

    needed: int = Field(ge=1, le=2)
    approved_by: list[str]
    expires_at: str


class ProposalOut(_Strict):
    proposal_id: str
    proposal_hash: str
    created_at: str
    proposed_by: str
    title: str
    finding: str
    segment_codes: list[str]
    current_rows: list[RoutingRow]
    proposed_rows: list[RoutingRow]
    replay: Replay
    trail: list[TrailRow]
    status: Literal["pending_approval", "approved", "superseded"]
    approval: Approval | None = None
    applied_routing_version: str | None = None
    # Why a pending draft can no longer be approved (review M7): a newer draft replaces it, or routing moved.
    superseded_reason: str | None = None
    quorum: QuorumOut | None = None  # a run's pending change: its quorum and who approved so far (ADR 0023 item 7)


class ProposalsOut(_Strict):
    proposals: list[ProposalOut]


class OverrideIn(_Strict):
    """An approver overrides the agent's recommendation with a reason (issue #89). The proposal_hash binds it to the exact
    draft the approver read. The override never writes routing and never approves."""

    proposal_hash: str
    reason: str


class OverrideOut(_Strict):
    override_id: str
    recorded_at: str
    recorded_by: str
    # True when this approver already overrode this proposal: the first record is returned, nothing is appended.
    already_recorded: bool = False


class OverrideRecordOut(_Strict):
    """One override as the record holds it: who, the agent's recommendation, the decision, the reason, the time."""

    override_id: str
    proposal_id: str
    proposal_hash: str
    recommendation: str
    decision: str
    recorded_by: str
    reason: str
    recorded_at: str


class OverridesOut(_Strict):
    overrides: list[OverrideRecordOut]


class ApproveIn(_Strict):
    """The approver confirms the exact proposal they read (D13: the approval must match the proposal)."""

    proposal_hash: str


class MemoryRecallOut(_Strict):
    """Per-analyst memory: one line from the caller's own earlier decisions on this proposal's segments. `recall` is None
    when there are none, so nothing renders."""

    proposal_id: str
    recall: str | None = None
    decided: int = 0
    overrides: int = 0
    label: str | None = None


class ApproveOut(_Strict):
    proposal: ProposalOut
    approval: Approval
    routing_version: str


class RoutingWriteIn(_Strict):
    proposal_id: str
    approval_id: str | None = None


class RoutingWriteOut(_Strict):
    routing_version: str
    segment_codes: list[str]
    approval_id: str


class DemoResetOut(_Strict):
    """Reset the demo (DEMO-OPS 2026-10-24): an approver's request. The job run does not exist yet when it is queued
    (the table-update trigger starts it), so run_id is null until the status shows a run."""

    run_id: int | None
    state: Literal["queued", "running", "succeeded", "failed"]
    started_at: str


class RunOut(_Strict):
    """Per-presenter runs (docs/PER-PRESENTER-RUNS-PLAN.md): one presenter's run. `queued`: Start my run was pressed and
    start_run has not served it; `started`: the run is open until expires_at; `refused`: start_run said why (message);
    `ended`: past expires_at (its Lakebase branch is gone); `none`: this person has not started one."""

    state: Literal["none", "queued", "started", "refused", "ended"]
    run_id: str | None = None
    run_name: str | None = None  # the public name, run- and 8 hex (the join link's ?run=)
    presenter: str | None = None
    lakebase_branch: str | None = None
    started_at: str | None = None
    expires_at: str | None = None
    message: str | None = None


class RunJoinIn(_Strict):
    """Join a run (ADR 0023 item 5): the run's name or its join link, and the hat to wear."""

    run: str = Field(min_length=1, max_length=300)
    hat: Literal["viewer", "auditor", "co_approver"]


class RunJoinOut(_Strict):
    """The signed-in person's latest join. queued: join_run has not served it; joined: the hat holds until the run ends;
    refused: join_run said why (code is the kit's RunError code); ended: the run ended, and the hat with it; none: no join."""

    state: Literal["none", "queued", "joined", "refused", "ended"]
    run_name: str | None = None
    run_id: str | None = None
    hat: Literal["viewer", "auditor", "co_approver"] | None = None
    code: str | None = None
    message: str | None = None
    requested_at: str | None = None
    expires_at: str | None = None


class OpenRunsOut(_Strict):
    """The runs a reader may watch: every run that has not ended, newest first."""

    runs: list[RunOut]


class DemoResetStatusOut(_Strict):
    """The latest demo_reset run. `none`: no reset has run in this workspace."""

    run_id: int | None = None
    state: Literal["none", "queued", "running", "succeeded", "failed"]
    started_at: str | None = None


class AgentRunOut(_Strict):
    """FR-13: one `portfolio_agent` job run (Run now, or the latest scheduled run)."""

    run_id: int
    state: Literal["queued", "running", "pending_approval", "no_change", "failed"]
    started_at: str


class Refusal(_Strict):
    """One write-protection layer refusing the agent's direct routing write (T5), from `fraud_ops.t5_refusal`."""

    layer: Literal["approval_broker", "uc_grant", "lakebase_role"]
    error_class: str
    message: str
    at: str


class AgentAttemptOut(_Strict):
    """FR-13, the visible T5 path: a `gate_t5` run in which the agent's own principal tries the write."""

    run_id: int
    state: Literal["queued", "running", "done", "failed"]
    principal: str | None = None
    refusals: list[Refusal] = []
    unchanged: bool | None = None
    # AC-21 (10/24): set when this is the newest passed T5 run recorded at the deployed commit, shown at once on the
    # press; a live re-run leaves them empty. `trigger` is "app" (an in-app press) or "gate" (the full gate run).
    recorded_at: str | None = None
    git_sha: str | None = None
    trigger: Literal["app", "gate"] | None = None


RoutingRole = Literal["approver"]
Role = Literal["approver", "auditor"]


class MeOut(_Strict):
    name: str
    email: str
    source: Literal["headers", "mock_default"]
    data_mode: Literal["mock", "live"]  # drives the header chip and every source tag (no live claim on mock data)
    # CS-8: the kit roster's routing role for this person, from their own /Me groups ("approver" or none), and the
    # fraud-demo groups it read. The desk the screen names comes from these, never from fixed text.
    routing_role: RoutingRole | None = None
    groups: list[str] = []
    # From the signed-in user's own workspace `/Me` groups (live) or the mock fixture: `approver` (the approvers
    # group), `auditor` (the auditors group). Drives the identity chip's pips; empty when the lookup fails.
    roles: list[Role] = []
    # Per-presenter runs are on in this deployment (the PER_PRESENTER_RUNS setting). The account menu reads Reset the demo
    # from this, not from the run lookup, so an errored lookup never brings the global reset back.
    runs_on: bool = False


AssetKind = Literal["genie", "serving_endpoint", "catalog", "warehouse", "lakebase", "job"]


class AssetLink(_Strict):
    """One Databricks page the demo runs on, for the account menu's list. `url` is built on the runtime's host."""

    label: str
    kind: AssetKind
    url: str


class AssetsOut(_Strict):
    """Where the app's real assets are, for the provenance chips' links. `workspace_host` is the runtime's own
    DATABRICKS_HOST, set only in live mode; with it unset no chip links anywhere (the chips still show, unlinked).
    `links` is the same map as Databricks pages, empty without a host."""

    workspace_host: str | None = None
    catalog: str | None = None
    scoring_endpoint: str | None = None
    genie_space_id: str | None = None
    lakebase_project_id: str | None = None
    job_ids: dict[str, int] = {}
    links: list[AssetLink] = []


class AuditRecordRow(_Strict):
    """One `fraud_ops.routing_change_audit` row as the auditor reads it, under their own OBO grants."""

    proposal_id: str
    segment_code: str
    version_number: str
    approver_email: str
    executed_at: str


class AuditorWriteAttempt(_Strict):
    """The one write the auditor's own principal attempts, as a zero-row INSERT (review M1). `outcome`: `refused`
    (UC denied the privilege), `accepted` (it passed the privilege check: a grant defect, though no row lands),
    `inconclusive` (a timeout or other failure that is not a denial; review L6), `mock` (no workspace call)."""

    target: str
    attempt: str
    refused: bool
    outcome: Literal["refused", "accepted", "inconclusive", "mock"] = "refused"
    error_class: str | None = None
    message: str | None = None


class AuditorVerifyOut(_Strict):
    """CS-10: separation of duties shown live. The auditor reads the record and is refused a write, both under
    their own identity (the signed-in token), never the app service principal."""

    principal: str
    auditors_group: str
    record: list[AuditRecordRow]
    write_attempt: AuditorWriteAttempt
    data_mode: Literal["mock", "live"]


class ErrorOut(BaseModel):
    error: str
    detail: str | None = None


class WakeStageOut(_Strict):
    """One stage of the wake on arrival (live/warm.py): compute is the SQL warehouse, data the Lakebase project, desk the page's
    own data (the UI completes it; the server reports it pending or active only). ms is set once the stage is done or failed."""
    key: Literal["compute", "data", "desk"]
    state: Literal["pending", "active", "done", "failed"]
    ms: int | None = None


class WakeStatusOut(_Strict):
    """GET and POST /api/warm: the current wake. epoch names it (0 before any wake; it rises by one per wake, and a POST that
    joins a wake answers that wake's epoch). started_at is null before any wake; cold is set when the warehouse was stopped."""
    epoch: int = 0
    started_at: str | None = None
    cold: bool = False
    stages: list[WakeStageOut]


# --- stream g2-genie: the AI surfaces. Read only; every number shown comes from a tool or query result ---


class GenieAskIn(_Strict):
    """A question for the Genie space. No token field: the user's token travels in the request header only,
    and `extra="forbid"` rejects a body that tries to carry one."""

    question: str
    conversation_id: str | None = None


class GenieQueryOut(_Strict):
    """One SQL statement Genie ran, with the rows it returned (capped). Shown behind "Show data sources"."""

    title: str | None
    description: str | None
    sql: str
    columns: list[str]
    rows: list[list[str | None]]
    row_count: int
    truncated: bool


class GenieSpaceOut(_Strict):
    space_id: str
    space_url: str
    suggestions: list[str]
    data_mode: Literal["mock", "live"]


class GenieAnswerOut(_Strict):
    space_id: str
    space_url: str
    conversation_id: str | None
    message_id: str | None
    text: str | None
    queries: list[GenieQueryOut]
    suggested_questions: list[str]
    source: Literal["mock fixture", "Genie space"]
    data_mode: Literal["mock", "live"]


# --- stream g2-genie: G2, "Explain this decline" ---


class NoteCitation(_Strict):
    """One number in a case note, and the scored-response field it is (`scores[0].score`)."""

    number: str
    field: str


NoteSource = Literal["AI Gateway", "mock fixture", "response only"]
FallbackReason = Literal["rejected", "model_error", "no_recording", "budget_spent"]


class CaseNoteOut(_Strict):
    """A case note on one authorization's scored response. `source` "response only" is the fixed-words text built
    from the response by code: shown when the model's note named a number the response does not have
    (`fallback_reason` "rejected", with those numbers), the model call failed, or mock has no recording."""

    authorization_id: int
    text: str
    source: NoteSource
    model: str | None
    citations: list[NoteCitation]
    rejected_numbers: list[str]
    fallback_reason: FallbackReason | None
    data_mode: Literal["mock", "live"]


# --- stream g2-genie: G3, analyst chat. Three read tools; no write tool exists ---


class GateRunRowOut(_Strict):
    """One unplanted T4 row of `fraud_ops.gate_run`, its verdict and its metrics JSON as recorded."""

    gate_id: str
    run_id: str
    run_ts: str
    git_sha: str
    passed: bool
    metrics: dict[str, Any]


class GateRowsOut(_Strict):
    """The T4 record the chat reads: the latest passing unplanted run, and the latest unplanted run when it is
    newer (it may have failed), with the passing run's `fraud_ops.t4_source_matrix` rows."""

    source: Literal["fraud_ops.gate_run, fraud_ops.t4_source_matrix", "mock fixture"]
    gate_rows: list[GateRunRowOut]
    matrix_run_id: str
    matrix_rows: list[SourceMatrixRow]


class T4HeadlineOut(_Strict):
    """The champion T4 row for the Comparison headline: the newest passing unplanted run in `fraud_ops.gate_run`, the row the
    dock's standup reads. Rates are fractions (the screen prints them); `relative_reduction` is the row's own figure."""

    run_id: str
    run_ts: str
    source: str
    false_decline_baseline: float
    false_decline_inhouse: float
    relative_reduction: float
    catch_baseline: float
    catch_inhouse: float


class ChatTurnIn(_Strict):
    role: Literal["user", "assistant"]
    content: str


class ChatContext(_Strict):
    """What the analyst's screen shows when the question is sent: the route, the authorization on screen, the
    proposal on the Proposals screen, and the injector pick if the client knows it. Ids only; the tools read the rest."""

    route: str = Field(default="", max_length=200)
    authorization_id: int | None = Field(default=None, ge=0)
    proposal_id: str | None = Field(default=None, max_length=64)
    injector_pick_id: str | None = Field(default=None, max_length=64)


class ChatIn(_Strict):
    """A chat question, the turns before it (text only) and the screen it was asked from. No token field, as with
    `GenieAskIn`."""

    question: str
    history: list[ChatTurnIn] = []
    context: ChatContext | None = None


class InjectorPickOut(_Strict):
    """The newest recorded injector pick (`fraud_ops.injector_pick`), read for the chat's name lookup. Identity fields only:
    its score is read from the feed, never from the pick, until the pick is injected."""

    pick_id: str
    authorization_id: int
    cardholder_name: str | None
    merchant_name: str | None
    merchant_city: str | None
    amount_requested: float
    currency_code: str


class ChatSuggestionsOut(_Strict):
    suggestions: list[str]
    data_mode: Literal["mock", "live"]


class ChatToolCallOut(_Strict):
    """One read tool call and what it returned, shown behind "Show data sources"."""

    call_id: str
    name: str
    arguments: dict[str, Any]
    source: str
    ok: bool
    result: Any


class ChatCitation(_Strict):
    """One number in an answer, the tool call it came from and the field it is in."""

    number: str
    call_id: str
    tool: str
    field: str


ChatSource = Literal["AI Gateway", "mock fixture", "no answer"]
ChatFallbackReason = Literal["rejected", "model_error", "no_recording", "turn_limit", "budget_spent"]


class ChatAnswerOut(_Strict):
    """An answer. `refused` is the model's fixed refusal. `source` "no answer" replaces an answer that named a
    number no tool returned (`fallback_reason` "rejected", with those numbers), a failed call, or a mock miss."""

    question: str
    text: str
    refused: bool
    source: ChatSource
    model: str | None
    tool_calls: list[ChatToolCallOut]
    citations: list[ChatCitation]
    rejected_numbers: list[str]
    fallback_reason: ChatFallbackReason | None
    synthetic_data: bool
    tokens: int
    data_mode: Literal["mock", "live"]


# --- gate 3, the coworker shell (prd_gate2.md CS-3 to CS-8) ---


class StandupSentence(_Strict):
    """One sentence of the agent's brief, the facts it rests on, and where each came from."""

    text: str
    source: str
    numbers: list[str]


StandupSource = Literal["template", "model"]


class StandupOut(_Strict):
    """CS-3: the agent's first-person brief for the signed-in user, built from queried facts. `source` is
    "template" unless a model phrasing passed the number check; `rejected_numbers` lists what a rejected
    phrasing named that no fact holds."""

    for_user: str
    sentences: list[StandupSentence]
    text: str
    source: StandupSource
    rejected_numbers: list[str]
    waiting_on_you: int
    data_mode: Literal["mock", "live"]


class QueueItem(_Strict):
    """CS-4: one thing waiting on the signed-in user, with the one action that settles it."""

    kind: Literal["proposal", "false_decline"]
    id: str
    title: str
    detail: str
    source: str
    action_label: str
    action_href: str


class QueueOut(_Strict):
    items: list[QueueItem]
    data_mode: Literal["mock", "live"]


class ReconstructionOut(_Strict):
    """CS-7: one approved routing change rebuilt from its three records (live/reconstruction.py): who proposed, who
    approved, the exact rows, and the versions before and after. Every binding was checked before this is returned."""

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
    executed_at: str
    recovered: bool
    source: Literal["approval record, audit and proposal", "mock fixture"]


class AgentStep(_Strict):
    """CS-5: one step of the portfolio agent's plan and where this run got to. `time` and `source` come from the
    agent's own record when the run drafted a proposal."""

    key: str
    label: str
    status: Literal["done", "running", "waiting", "halted", "skipped"]
    source: str | None = None
    time: str | None = None


class AgentStepsOut(_Strict):
    run_id: int
    state: Literal["queued", "running", "pending_approval", "no_change", "failed"]
    outcome: str | None
    steps: list[AgentStep]
    halted: bool
    halt_reason: str | None
    proposal_id: str | None
    source: Literal["portfolio_agent run output", "portfolio_agent run state", "mock fixture"]


class SpendOperator(_Strict):
    operator: str
    tokens: int
    ceiling: int
    usd: float | None  # real metered tokens x the tiles' illustrative per-1K price (TOKEN_PRICE_PER_1K); not a quote


class BudgetRequestOut(_Strict):
    """One request for more tokens today (issue #82). `self_approved` is true when the approver asked for it."""

    request_id: str
    principal: str
    budget_window: str
    tokens: int
    reason: str
    requested_by: str
    requested_at: str
    expires_at: str
    status: str
    decided_by: str = ""
    decided_at: str | None = None
    decision_reason: str = ""
    self_approved: bool = False
    deduplicated: bool = False
    already_decided: bool = False


class BudgetOut(_Strict):
    """The person's own AI budget today: the ceiling with any approved raise, what they have used, and their request."""

    person: str
    budget_window: str
    base_ceiling: int
    ceiling: int
    granted_today: int
    used: int
    halted: bool
    usd: float
    ceiling_usd: float
    price_label: str
    pending: BudgetRequestOut | None = None
    latest: BudgetRequestOut | None = None
    is_approver: bool = False
    persistence: str = ""
    record_attached: bool = False


class BudgetRequestIn(_Strict):
    tokens: int = Field(ge=1, le=10_000_000)
    reason: str = Field(min_length=3, max_length=500)


class BudgetApproveIn(_Strict):
    reason: str = Field(min_length=3, max_length=500)


class BudgetAdminRow(_Strict):
    principal: str
    spent_tokens: int
    ceiling_tokens: int
    spent_usd: float
    ceiling_usd: float
    halted: bool
    is_fleet: bool = False


class BudgetAdminOut(_Strict):
    budget_window: str
    rows: list[BudgetAdminRow]
    requests: list[BudgetRequestOut]
    price_label: str


class SpendOut(_Strict):
    """CS-8 and G9: model spend from the kit SpendLedger. `you` is the signed-in user's budget for the current UTC day
    (case notes and chat); `app_total_tokens` is every person's tokens today. `agent` is the portfolio agent's latest
    finished run from its result line; `agent_spent` is the latest run that spent tokens, since a scheduled tick with
    no new metrics spends none. `agent_run_state` names a queued or running run that has no result yet."""

    you: SpendOperator
    app_total_tokens: int
    app_total_usd: float | None = None
    agent: SpendOperator | None
    agent_run_id: int | None
    agent_run_state: Literal["queued", "running", "succeeded", "failed"] | None = None
    agent_run_outcome: str | None = None
    agent_spent: SpendOperator | None = None
    agent_spent_run_id: int | None = None
    usd_per_1k_tokens: float | None
    usd_rate_source: str | None = None
    window: str = "UTC day"
    persistence: str = "in process only"
    source: str
