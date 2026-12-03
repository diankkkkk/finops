import os

from fastapi import Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fins_coworker import OBOIdentity
from fins_coworker.budgets import BudgetError
from fins_coworker.console import encode
from fins_coworker.console.ghost import fill_completion
from fins_coworker.overrides import OverrideError
from fins_coworker.runs import RunError, parse_run_name
from pydantic import TypeAdapter

from . import memory
from .ai import budget_api
from .ai.budget import shared_budget
from .ai.chat import NO_ANSWER, ChatDep, screen_line, suggestions as chat_suggestion_list, tools as chat_tools
from .ai.genie import GenieDep, GenieError
from .ai.note import CaseNotesDep
from .assets import asset_links
from .core import Dependencies, create_router
from .datasource import (ApprovalDenied, ApprovalRequired, AuditorIsApprover, AuditorNotConfigured, Conflict,
                         DataSourceDep, Forbidden, NotAuditor, NotFound, NotReady, RecordsDisagree, RunNotOpen)
from .models import (
    AgentAttemptOut,
    AgentRunOut,
    AgentStepsOut,
    ApproveIn,
    ApproveOut,
    MemoryRecallOut,
    AssetsOut,
    AuditorVerifyOut,
    AuthorizationOut,
    CaseNoteOut,
    ChatAnswerOut,
    ChatContext,
    ChatIn,
    ChatTurnIn,
    ChatSuggestionsOut,
    CasesOut,
    CohortOut,
    ComparisonOut,
    DemoResetOut,
    DemoResetStatusOut,
    OpenRunsOut,
    RunOut,
    RunJoinIn,
    RunJoinOut,
    ErrorOut,
    WakeStatusOut,
    FeedOut,
    FeedStateOut,
    FeedSummaryOut,
    GenieAnswerOut,
    GenieAskIn,
    GenieSpaceOut,
    InjectOut,
    MeOut,
    OverrideIn,
    OverrideOut,
    OverridesOut,
    ProposalsOut,
    RoutingOut,
    RoutingWriteIn,
    RoutingWriteOut,
    QueueOut,
    ReconstructionOut,
    RoutingRole,
    SourceMatrixOut,
    BudgetAdminOut,
    BudgetApproveIn,
    BudgetOut,
    BudgetRequestIn,
    BudgetRequestOut,
    SpendOut,
    StandupOut,
    VersionOut,
    T4HeadlineOut,
)

router = create_router()

MOCK_USER = os.environ.get("FRAUD_DEMO_MOCK_USER", "fraud.analyst@demo-issuer.example")


def _error(status: int, error: str, detail: str | None = None) -> JSONResponse:
    body: dict[str, str] = {"error": error}
    if detail:
        body["detail"] = detail
    return JSONResponse(status_code=status, content=body)


@router.get("/version", response_model=VersionOut, operation_id="version")
async def version():
    return VersionOut.from_metadata()


@router.post("/warm", status_code=202, operation_id="warmDependencies", response_model=WakeStatusOut)
def warm_dependencies(ds: DataSourceDep, force: bool = Query(False)):
    """Wake on arrival (2026-11-06): the page's first request wakes the warehouse and the Lakebase project in the background.
    Answers 202 at once with the wake's stages; nothing about a wake ever fails the request."""
    try:
        ds.wake_on_arrival(force=force)
    except Exception:  # noqa: BLE001  best effort: the page loads with or without the wake
        pass
    return JSONResponse(status_code=202, content=ds.wake_status().model_dump(mode="json"))


@router.get("/warm", response_model=WakeStatusOut, operation_id="getWakeStatus")
def wake_status(ds: DataSourceDep):
    """The current wake's stages, for the page's progress. A read: it never starts a wake."""
    return ds.wake_status()


@router.get("/me", response_model=MeOut, operation_id="me")
def me(headers: Dependencies.Headers, ds: DataSourceDep):
    email = headers.user_email or headers.user_name
    if email:
        role, groups = _roster(ds, email)
        return MeOut(name=headers.user_name or email, email=email, source="headers", data_mode=ds.mode,
                     routing_role=role, groups=groups, roles=ds.roles(), runs_on=_runs_on())
    role, groups = _roster(ds, MOCK_USER) if ds.mode == "mock" else (None, [])
    return MeOut(name=MOCK_USER, email=MOCK_USER, source="mock_default", data_mode=ds.mode,
                 routing_role=role, groups=groups, roles=ds.roles() if ds.mode == "mock" else [], runs_on=_runs_on())


@router.get("/assets", response_model=AssetsOut, operation_id="assets")
def assets(ds: DataSourceDep):
    """Where the real assets are (UC catalog, scoring endpoint, Genie space, Lakebase project, job ids) and the workspace
    host the runtime was given. The provenance chips link through it; mock serves no host, so mock chips never link."""
    return asset_links(os.environ, ds.mode)


def _roster(ds, email: str) -> tuple[RoutingRole | None, list[str]]:
    """CS-8: the kit roster role from the person's own groups; a failed /Me read shows no role, never a guessed one."""
    try:
        return ds.roster(email)
    except Exception:  # noqa: BLE001  /api/me must answer; the role is display only, enforcement is UC and Lakebase
        return None, []


@router.post("/auditor/verify", response_model=AuditorVerifyOut, operation_id="auditorVerify",
             responses={403: {"model": ErrorOut}, 409: {"model": ErrorOut}, 503: {"model": ErrorOut}})
def auditor_verify(ds: DataSourceDep):
    """CS-10. The signed-in auditor reads the routing record and attempts one write, both on their own identity;
    Unity Catalog refuses the write. Only members of the auditors group (and not of the approvers group) may run it."""
    try:
        return ds.auditor_verify()
    except AuditorNotConfigured:
        return _error(503, "auditor_not_configured")
    except NotAuditor:
        return _error(403, "not_auditor")
    except AuditorIsApprover:
        return _error(409, "auditor_is_approver")


@router.get("/feed", response_model=FeedOut, operation_id="getFeed")
def get_feed(ds: DataSourceDep, limit: int = Query(default=60, ge=1, le=200)):
    return ds.feed(limit)


@router.get("/feed/summary", response_model=FeedSummaryOut, operation_id="getFeedSummary")
def get_feed_summary(ds: DataSourceDep, limit: int = Query(default=60, ge=1, le=200)):
    return ds.feed_summary(limit)


@router.post("/feed/start", response_model=FeedStateOut, operation_id="startFeed")
def start_feed(ds: DataSourceDep):
    return ds.start_feed()


@router.post("/feed/stop", response_model=FeedStateOut, operation_id="stopFeed")
def stop_feed(ds: DataSourceDep):
    return ds.stop_feed()


@router.post("/feed/inject-next", response_model=InjectOut, operation_id="injectNext")
def inject_next(ds: DataSourceDep):
    """One scripted hero-cohort authorization, scored now. The response is the scorer's, never predicted."""
    return ds.inject_next()


@router.get("/auth/{authorization_id}", response_model=AuthorizationOut, operation_id="getAuthorization",
            responses={404: {"model": ErrorOut}})
def get_authorization(authorization_id: int, ds: DataSourceDep):
    try:
        return ds.authorization(authorization_id)
    except NotFound:
        return _error(404, "not_found", f"authorization {authorization_id} is not in the feed")


@router.get("/comparison", response_model=ComparisonOut, operation_id="getComparison")
def get_comparison(ds: DataSourceDep):
    return ds.comparison()


@router.get("/comparison/t4", response_model=T4HeadlineOut, operation_id="getT4Headline")
def get_t4_headline(ds: DataSourceDep):
    """The champion T4 row for the Comparison headline (503 not_ready until a passing T4 run is on record)."""
    try:
        return ds.t4_headline()
    except NotReady as e:
        return _error(503, "not_ready", str(e))


@router.get("/comparison/cohort", response_model=CohortOut, operation_id="getCohort")
def get_cohort(ds: DataSourceDep):
    return ds.cohort()


@router.get("/source-matrix", response_model=SourceMatrixOut, operation_id="getSourceMatrix")
def get_source_matrix(ds: DataSourceDep):
    return ds.source_matrix()


@router.get("/cases/{segment_code}", response_model=CasesOut, operation_id="getCases",
            responses={404: {"model": ErrorOut}})
def get_cases(segment_code: str, ds: DataSourceDep):
    try:
        return ds.cases(segment_code)
    except NotFound:
        return _error(404, "not_found", f"no T4 test row for segment {segment_code}")


@router.get("/proposals", response_model=ProposalsOut, operation_id="listProposals")
def list_proposals(ds: DataSourceDep):
    return ds.proposals()


_OVERRIDE_REFUSALS = {"not-eligible": 403, "actor-required": 403, "reason-required": 422, "reason-too-long": 422}


@router.post("/proposals/{proposal_id}/override", response_model=OverrideOut, operation_id="overrideProposal",
             responses={403: {"model": ErrorOut}, 404: {"model": ErrorOut}, 409: {"model": ErrorOut}, 422: {"model": ErrorOut}})
def override_proposal(proposal_id: str, body: OverrideIn, ds: DataSourceDep, headers: Dependencies.Headers):
    """Issue #89: an approver overrides the agent's recommendation, with a reason, recorded beside the approval. Approvers
    only, on the caller's own groups. It never writes routing and never approves; a second override by this approver is the
    first record. The reason is required."""
    approver = headers.user_email or headers.user_name or MOCK_USER
    try:
        out = ds.override_proposal(proposal_id, body.proposal_hash, body.reason, approver)
        if not out.already_recorded:
            _remember(approver, proposal_id, override_reason=body.reason, ds=ds)
        return out
    except NotFound:
        return _error(404, "not_found", f"proposal {proposal_id}")
    except Conflict as e:
        return _error(409, str(e))
    except Forbidden:
        return _error(403, "approvers_only")
    except OverrideError as e:
        status = _OVERRIDE_REFUSALS.get(e.code, 422)
        return _error(status, "approvers_only" if status == 403 else e.code)


def _proposal(ds, proposal_id: str):
    return next((p for p in ds.proposals().proposals if p.proposal_id == proposal_id), None)


def _remember(analyst: str, proposal_id: str, *, override_reason: str, ds) -> None:
    """Per-analyst memory: the override as one event row, read and written on the memory worker. Fail-soft: a failed
    read or write never fails the override."""

    def run() -> None:
        try:
            p = _proposal(ds, proposal_id)
        except Exception:  # noqa: BLE001
            return
        if p is not None:
            memory.record_decision(analyst, proposal_id, p.title, p.segment_codes, override_reason=override_reason)

    memory.later(run)


@router.get("/proposals/{proposal_id}/recall", response_model=MemoryRecallOut, operation_id="recallForProposal",
            responses={404: {"model": ErrorOut}})
def recall_for_proposal(proposal_id: str, ds: DataSourceDep, headers: Dependencies.Headers):
    """Per-analyst memory: one line from the caller's own earlier decisions on this proposal's segments, or recall null.
    Grounded only in recorded decision rows; only the caller's own rows are read."""
    analyst = headers.user_email or headers.user_name or MOCK_USER
    p = _proposal(ds, proposal_id)
    if p is None:
        return _error(404, "not_found", f"proposal {proposal_id}")
    found = memory.recall(analyst, proposal_id, p.segment_codes)
    return MemoryRecallOut(proposal_id=proposal_id, **(found or {}))


@router.get("/overrides", response_model=OverridesOut, operation_id="listOverrides")
def list_overrides(ds: DataSourceDep):
    """Issue #89: the override records beside each proposal, read by an approver or a reader. Read only."""
    return ds.overrides()


@router.post("/proposals/{proposal_id}/approve", response_model=ApproveOut, operation_id="approveProposal",
             responses={403: {"model": ErrorOut}, 404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def approve_proposal(proposal_id: str, body: ApproveIn, ds: DataSourceDep, headers: Dependencies.Headers):
    approver = headers.user_email or headers.user_name or MOCK_USER
    try:
        out = ds.approve(proposal_id, body.proposal_hash, approver)
        memory.record_decision_later(approver, proposal_id, out.proposal.title, out.proposal.segment_codes)
        return out
    except NotFound:
        return _error(404, "not_found", f"proposal {proposal_id}")
    except Conflict as e:
        return _error(409, str(e))
    except ApprovalDenied as e:
        # No kit text: the refusal can name identities and groups. The reason is one fixed word (datasource APPROVAL_REASONS).
        return JSONResponse(status_code=403, content={"error": "approval_denied", "reason": e.reason})


@router.post("/demo/reset", response_model=DemoResetOut, operation_id="startDemoReset",
             responses={403: {"model": ErrorOut}, 409: {"model": ErrorOut}, 503: {"model": ErrorOut}})
def start_demo_reset(headers: Dependencies.Headers, ds: DataSourceDep):
    """Reset the demo (DEMO-OPS 2026-10-24). Approvers only, on the caller's own groups. Writes one request row as the
    approver; the reset job's trigger starts the run (the app starts nothing). A reset queued or running is 409. The
    run writes its demo run row first; the append-only tables keep every run."""
    try:
        return ds.demo_reset(headers.user_email or headers.user_name or MOCK_USER)
    except Forbidden:
        return _error(403, "approvers_only")
    except Conflict as e:
        return _error(409, str(e))
    except NotReady as e:
        return _error(503, "not_ready", str(e))


def _runs_on() -> bool:
    """Per-presenter runs ship dark (bundle variable per_presenter_runs, docs/PER-PRESENTER-RUNS-PLAN.md)."""
    return os.environ.get("PER_PRESENTER_RUNS", "").strip().lower() == "true"


@router.post("/runs/start", response_model=RunOut, operation_id="startMyRun",
             responses={403: {"model": ErrorOut}, 404: {"model": ErrorOut}, 409: {"model": ErrorOut}, 503: {"model": ErrorOut}})
def start_my_run(headers: Dependencies.Headers, ds: DataSourceDep):
    """Start my run: approvers only, on the caller's own groups. One request row as the presenter; start_run's trigger
    forks the presenter's Lakebase branch (ttl 2h). A run already queued or open is 409. 404 while the flag is off."""
    if not _runs_on():
        return _error(404, "runs_off")
    try:
        return ds.start_run(headers.user_email or headers.user_name or MOCK_USER)
    except Forbidden:
        return _error(403, "approvers_only")
    except Conflict as e:
        return _error(409, str(e))
    except NotReady as e:
        return _error(503, "not_ready", str(e))


@router.get("/runs/mine", response_model=RunOut, operation_id="myRun",
            responses={404: {"model": ErrorOut}, 503: {"model": ErrorOut}})
def my_run(headers: Dependencies.Headers, ds: DataSourceDep):
    """The signed-in presenter's latest run: none, queued, started, refused (with why) or ended."""
    if not _runs_on():
        return _error(404, "runs_off")
    try:
        return ds.my_run(headers.user_email or headers.user_name or MOCK_USER)
    except NotReady as e:
        return _error(503, "not_ready", str(e))


@router.get("/runs/open", response_model=OpenRunsOut, operation_id="openRuns",
            responses={404: {"model": ErrorOut}, 503: {"model": ErrorOut}})
def open_runs(ds: DataSourceDep):
    """Every run that has not ended, for a reader to pick and watch."""
    if not _runs_on():
        return _error(404, "runs_off")
    try:
        return ds.open_runs()
    except NotReady as e:
        return _error(503, "not_ready", str(e))


@router.post("/runs/join", response_model=RunJoinOut, operation_id="joinRun",
             responses={400: {"model": ErrorOut}, 403: {"model": ErrorOut}, 404: {"model": ErrorOut}, 409: {"model": ErrorOut},
                        503: {"model": ErrorOut}})
def join_a_run(body: RunJoinIn, headers: Dependencies.Headers, ds: DataSourceDep):
    """Join a run in a hat: one request row on the caller's own session; join_run's trigger grants the hat on that run's
    branch. A bad run name is 400, a run that is not open 404 (run_not_found or run_ended, refused before anything is
    queued), a join already queued 409, a UC refusal 403. 404 with runs_off while the flag is off."""
    if not _runs_on():
        return _error(404, "runs_off")
    try:
        name = parse_run_name(body.run)
    except RunError as e:
        return _error(400, e.code, str(e))
    try:
        return ds.join_run((headers.user_email or headers.user_name or MOCK_USER).strip(), name, body.hat)
    except RunNotOpen as e:
        return _error(404, e.code)
    except Forbidden:
        return _error(403, "join_refused")
    except Conflict as e:
        return _error(409, str(e))
    except NotReady as e:
        return _error(503, "not_ready", str(e))


@router.get("/runs/join", response_model=RunJoinOut, operation_id="myJoin",
            responses={403: {"model": ErrorOut}, 404: {"model": ErrorOut}, 503: {"model": ErrorOut}})
def my_join(headers: Dependencies.Headers, ds: DataSourceDep):
    """The signed-in person's join: an open request, else an active hat, else the latest (none, queued, joined, refused
    with why, or ended). A UC refusal (an auditor-only account) is 403."""
    if not _runs_on():
        return _error(404, "runs_off")
    try:
        return ds.my_join((headers.user_email or headers.user_name or MOCK_USER).strip())
    except Forbidden:
        return _error(403, "join_refused")
    except NotReady as e:
        return _error(503, "not_ready", str(e))


@router.get("/demo/reset/status", response_model=DemoResetStatusOut, operation_id="demoResetStatus",
            responses={403: {"model": ErrorOut}, 503: {"model": ErrorOut}})
def demo_reset_status(ds: DataSourceDep):
    """The reset: queued (an approver's request nobody has served), or the latest demo_reset run: none, running,
    succeeded or failed. Read only. Approvers only, as the press is."""
    try:
        return ds.demo_reset_status()
    except Forbidden:
        return _error(403, "approvers_only")
    except NotReady as e:
        return _error(503, "not_ready", str(e))


@router.get("/routing", response_model=RoutingOut, operation_id="getRouting")
def get_routing(ds: DataSourceDep):
    return ds.routing()


@router.post("/routing", response_model=RoutingWriteOut, operation_id="writeRouting",
             responses={403: {"model": ErrorOut}, 404: {"model": ErrorOut}})
def write_routing(body: RoutingWriteIn, ds: DataSourceDep):
    """Approval-gated. Without an approval record that matches the exact proposal: 403, nothing written."""
    try:
        return ds.write_routing(body.proposal_id, body.approval_id)
    except ApprovalRequired:
        return JSONResponse(status_code=403, content={"error": "approval_required"})
    except NotFound:
        return _error(404, "not_found", f"proposal {body.proposal_id}")


# --- FR-13, additive: the agent's Run now and its direct-write attempt ---


@router.post("/agent/run", response_model=AgentRunOut, operation_id="runAgent")
def run_agent(ds: DataSourceDep):
    """Starts `portfolio_agent` with `mode=run_now`. The agent drafts at most one proposal; it writes nothing."""
    return ds.run_agent()


@router.get("/agent/runs/latest", response_model=AgentRunOut, operation_id="latestAgentRun",
            responses={404: {"model": ErrorOut}})
def latest_agent_run(ds: DataSourceDep):
    try:
        return ds.latest_agent_run()
    except NotFound:
        return _error(404, "not_found", "no portfolio_agent run yet")


@router.post("/routing/agent-attempt", response_model=AgentAttemptOut, operation_id="agentAttempt")
def agent_attempt(ds: DataSourceDep):
    """Starts `gate_t5_press` (no parameters): the agent's own principal tries the routing write directly. The full
    `gate_t5` with its plants and the app SP leg is not startable from the app."""
    return ds.agent_attempt()


@router.get("/routing/agent-attempt/latest", response_model=AgentAttemptOut, operation_id="agentAttemptLatest",
            responses={404: {"model": ErrorOut}})
def agent_attempt_latest(ds: DataSourceDep):
    """AC-21: the newest passed T5 refusal recorded at the deployed commit, shown at once; 404 means run it live."""
    try:
        return ds.agent_attempt_latest()
    except NotFound:
        return _error(404, "no_recorded_attempt")


@router.get("/routing/agent-attempt/{run_id}", response_model=AgentAttemptOut, operation_id="agentAttemptResult",
            responses={404: {"model": ErrorOut}})
def agent_attempt_result(run_id: int, ds: DataSourceDep):
    try:
        return ds.agent_attempt_result(run_id)
    except NotFound:
        return _error(404, "not_found", f"run {run_id} is not a gate_t5 run")


# --- stream g2-genie: G1, "Ask about this". The Genie space, as the signed-in user; read only ---


@router.get("/genie/space", response_model=GenieSpaceOut, operation_id="genieSpace")
def genie_space(genie: GenieDep):
    return genie.space()


@router.post("/genie/ask", response_model=GenieAnswerOut, operation_id="askGenie",
             responses={502: {"model": ErrorOut}})
def ask_genie(body: GenieAskIn, request: Request, genie: GenieDep):
    """The user's token comes from the request header, never the body. No token in live: 401, no call made."""
    try:
        return genie.ask(OBOIdentity.from_headers(request.headers), body.question, body.conversation_id)
    except GenieError:
        # No detail: the plain error state is the same whatever Genie said.
        return _error(502, "genie_error")


# --- stream g2-genie: G2, "Explain this decline". AI Gateway on the scored response only; no tools ---


@router.get("/auth/{authorization_id}/note", response_model=CaseNoteOut, operation_id="explainDecline",
            responses={404: {"model": ErrorOut}})
def explain_decline(authorization_id: int, headers: Dependencies.Headers, ds: DataSourceDep, notes: CaseNotesDep):
    """G2: a case note on this authorization's scored response, number-checked against it. Writes nothing."""
    try:
        a = ds.authorization(authorization_id)
    except NotFound:
        return _error(404, "not_found", f"authorization {authorization_id} is not in the feed")
    return notes.note(a.response, headers.user_email or headers.user_name)


# --- stream g2-genie: G3, analyst chat. AI Gateway with read tools, as the signed-in user; no write tool ---


@router.get("/chat/suggestions", response_model=ChatSuggestionsOut, operation_id="chatSuggestions")
def chat_suggestions(chat: ChatDep, ds: DataSourceDep):
    live = chat.mode == "live"
    return ChatSuggestionsOut(suggestions=chat_suggestion_list(ds, live), data_mode="live" if live else "mock")


@router.post("/chat", response_model=ChatAnswerOut, operation_id="analystChat")
def analyst_chat(body: ChatIn, request: Request, headers: Dependencies.Headers, ds: DataSourceDep, genie: GenieDep,
                 chat: ChatDep):
    """G3: the data source is bound to the user's header token and Genie gets the same identity. Writes nothing.
    Over today's budget (G9) the model is not called: a 429 with budget_spent, before any tool or model call."""
    analyst = headers.user_email or headers.user_name
    if chat.spent(analyst):
        return _error(429, "budget_spent", NO_ANSWER["budget_spent"])
    available = chat_tools(ds, genie, OBOIdentity.from_headers(request.headers))
    return chat.answer(body.question, body.history, available, analyst, body.context)


# --- the agent console: the dock's streamed turn and its ghost, on the kit's console. Same tools, spend gate and number
# check as /api/chat (which is the same loop collected into one answer). ---

GHOST_DEADLINE_S = float(os.environ.get("FRAUD_DEMO_GHOST_DEADLINE_S", "2.5"))


def _screen(context: str):
    """The screen the question came from (ids only). A malformed context is no context, never an error."""
    if not context:
        return None
    try:
        return ChatContext.model_validate_json(context)
    except ValueError:
        return None


DOCK_PACE_S = 0.015  # seconds between words, 1.2 s at most per answer (the kit's pace_cap_s)
HISTORY_TURNS = 8  # the dock sends at most a few answered turns; more than this is trimmed to the newest


def _history(history: str) -> list[ChatTurnIn]:
    """The dock's earlier answered turns, oldest first. A malformed history is no history, never an error."""
    if not history:
        return []
    try:
        turns = TypeAdapter(list[ChatTurnIn]).validate_json(history)
    except ValueError:
        return []
    return turns[-HISTORY_TURNS:]


@router.get("/console/ask", include_in_schema=False)
def console_ask(q: str, request: Request, headers: Dependencies.Headers, ds: DataSourceDep, genie: GenieDep,
                chat: ChatDep, context: str = "", history: str = "") -> StreamingResponse:
    """The dock's turn as SSE: plan_step, tool_call, token, refused, done (see fins_coworker.console.frames)."""
    analyst = headers.user_email or headers.user_name
    question = q.strip()
    available = chat_tools(ds, genie, OBOIdentity.from_headers(request.headers))

    def frames():
        if not question:
            yield encode("done", {"answer": "Ask the agent a question.", "source": "no answer", "refused": False,
                                  "fallback_reason": None, "tool_calls": [], "citations": [],
                                  "rejected_numbers": [], "proposals": [], "tokens": 0})
            return
        # The dock writes the checked answer out word by word (Demo PRD Rev 3 F14); /api/chat collects it unpaced.
        for event, data in chat.stream(question, _history(history), available, analyst, _screen(context), pace_s=DOCK_PACE_S):
            yield encode(event, data)

    return StreamingResponse(frames(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/console/ghost", include_in_schema=False)
async def console_ghost(headers: Dependencies.Headers, chat: ChatDep, q: str = "", context: str = "") -> dict[str, str]:
    """The model's ghost for a partial input, under a hard deadline. Any miss is "" and the dock keeps its pool."""
    analyst = headers.user_email or headers.user_name
    screen = screen_line(_screen(context)) or ""
    completion = await fill_completion(q, lambda partial: chat.ghost(partial, analyst, screen),
                                       deadline_s=GHOST_DEADLINE_S)
    return {"completion": completion}


# --- gate 3, the coworker shell (prd_gate2.md CS-3 to CS-8): what the agent dock and the waiting queue read ---


@router.get("/standup", response_model=StandupOut, operation_id="getStandup")
def get_standup(headers: Dependencies.Headers, ds: DataSourceDep):
    """CS-3: the agent's brief for the signed-in user, from the feed run, the champion T4 row and the pending
    proposal. Template text; every number names its source."""
    return ds.standup(headers.user_email or headers.user_name or MOCK_USER)


@router.get("/queue", response_model=QueueOut, operation_id="getQueue")
def get_queue(ds: DataSourceDep):
    """CS-4: what waits on the signed-in user, read under their OBO: pending proposals, then the newest good hero
    customers the current routing declined. One action each; nothing here writes."""
    return ds.queue()


@router.get("/proposals/{proposal_id}/reconstruct", response_model=ReconstructionOut, operation_id="reconstructChange",
            responses={403: {"model": ErrorOut}, 404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def reconstruct_change(proposal_id: str, ds: DataSourceDep):
    """CS-7: who proposed, who approved, the exact rows and the versions before and after, rebuilt from the proposal,
    the audit and the kit's approval record, every binding checked. The approval record is approvers-only."""
    try:
        return ds.reconstruct(proposal_id)
    except NotFound:
        return _error(404, "not_found", f"no approved change for proposal {proposal_id}")
    except Forbidden as e:
        return _error(403, "approvers_only", str(e))
    except RecordsDisagree as e:
        return _error(409, "records_disagree", str(e))


@router.get("/agent/runs/{run_id}/steps", response_model=AgentStepsOut, operation_id="agentRunSteps",
            responses={404: {"model": ErrorOut}})
def agent_run_steps(run_id: int, ds: DataSourceDep):
    """CS-5, polled: the portfolio agent's plan for one run and how far it got, from the agent's own record."""
    try:
        return ds.agent_steps(run_id)
    except NotFound:
        return _error(404, "not_found", f"run {run_id} is not a portfolio_agent run")


@router.get("/spend", response_model=SpendOut, operation_id="getSpend")
def get_spend(headers: Dependencies.Headers, ds: DataSourceDep):
    """CS-8: tokens (and USD only when a price is configured) for the signed-in user, the app process and the
    portfolio agent's latest run, from the kit SpendLedger."""
    return ds.spend(headers.user_email or headers.user_name or MOCK_USER)


# --- AI budget (issue #82): a person asks for more tokens, an approver approves, the ceiling rises. The kit's budget
# module decides; the approvers' group is checked on the caller's own /Me groups, as the reset route checks it. ---


def _budget_error(e: BudgetError):
    status = {"not-approver": 403, "self-approval-disallowed": 403, "request-not-found": 404, "expired": 409,
              "window-closed": 409, "unavailable": 503}.get(e.code, 422)
    return _error(status, "approvers_only" if e.code == "not-approver" else e.code, str(e))


@router.get("/budget", response_model=BudgetOut, operation_id="getBudget")
def get_budget(headers: Dependencies.Headers, ds: DataSourceDep):
    """The signed-in person's ceiling today, what they have used, and their request. Read only."""
    person = headers.user_email or headers.user_name or MOCK_USER
    try:
        out = budget_api.status(shared_budget(), person)
    except BudgetError as e:
        return _budget_error(e)
    out["is_approver"] = budget_api.is_approver(ds.caller_groups(fresh=False), ds.approvers_group)
    return out


@router.post("/budget/requests", response_model=BudgetRequestOut, operation_id="requestBudget",
             responses={409: {"model": ErrorOut}, 422: {"model": ErrorOut}, 503: {"model": ErrorOut}})
def request_budget(body: BudgetRequestIn, headers: Dependencies.Headers):
    """The person asks for more tokens today, with a reason. A request already pending is returned, not doubled."""
    person = headers.user_email or headers.user_name or MOCK_USER
    try:
        return budget_api.request_more(shared_budget(), person, body.tokens, body.reason)
    except BudgetError as e:
        return _budget_error(e)


@router.post("/budget/requests/{budget_request_id}/approve", response_model=BudgetRequestOut, operation_id="approveBudgetRequest",
             responses={403: {"model": ErrorOut}, 404: {"model": ErrorOut}, 409: {"model": ErrorOut}})
def approve_budget_request(budget_request_id: str, body: BudgetApproveIn, ds: DataSourceDep, headers: Dependencies.Headers):
    """An approver approves a pending request for today. Self-approval is allowed for this single-approver demo and the
    record says so. An approval that already holds returns the first decision with already_decided."""
    approver = headers.user_email or headers.user_name or MOCK_USER
    try:
        return budget_api.approve(shared_budget(), approver_email=approver, groups=ds.caller_groups(fresh=True),
                                  approvers_group=ds.approvers_group, request_id=budget_request_id, reason=body.reason)
    except BudgetError as e:
        return _budget_error(e)


@router.get("/budget/admin", response_model=BudgetAdminOut, operation_id="getBudgetAdmin",
            responses={403: {"model": ErrorOut}})
def get_budget_admin(ds: DataSourceDep):
    """Every person's spend and ceiling today, and the requests. Approvers only, on the caller's own groups."""
    try:
        return budget_api.admin(shared_budget(), groups=ds.caller_groups(fresh=True), approvers_group=ds.approvers_group)
    except BudgetError as e:
        return _budget_error(e)
