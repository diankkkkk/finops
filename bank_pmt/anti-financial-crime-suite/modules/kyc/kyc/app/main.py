"""KYC conversational intake — FastAPI app (the live counterpart to the headless batch pipeline).

An API-callable intake service: a prospect (or a caller driving one) holds one onboarding
conversation with the CDD agent over a streaming SSE endpoint; the agent captures identity, runs
KYC's screening/enrichment UC tools, reads the Risk Engine tier, and emits an onboard/escalate/reject
verdict that is persisted to the governed ``cdd_records`` table. A slim single-page dev UI is served
at ``/`` for testing; the real surface is the API.

Endpoints:
  POST /api/kyc/onboarding-step  — one turn of the conversation, returns an SSE stream. An empty
                                   ``user_response`` (with ``segment`` + optional ``customer_id``)
                                   mints a session and streams the greeting; subsequent calls resume.
  GET  /health                   — `status` is ok only when every dependency the conversation needs
                                   (Lakebase, the agent) is available; otherwise `degraded`, with
                                   `unavailable` naming which.

Config (strict ${VAR}, fail-loud via agent_framework.config): CATALOG, KYC_SCHEMA, KYC_MODEL_ENDPOINT,
KYC_RISK_ENDPOINT, DATABRICKS_WAREHOUSE_NAME (or _ID), LAKEBASE_INSTANCE_NAME.
"""
from __future__ import annotations

from agent_framework.schema import fq

import json
import logging
import os
from dataclasses import dataclass
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

_chat_service = None
_checkpointer_cm = None


def get_chat_service():
    """The running ChatService, or None before startup finishes.

    An accessor rather than importing the module global directly: a caller that reads ``main._chat_service``
    captures whatever the value was at import time, which is None — the service is built in the lifespan.
    """
    return _chat_service

SEGMENTS = ("retail_sme", "wealth", "corporate")
CUSTOMER_TYPES = ("individual", "legal_entity")


class OnboardingStep(BaseModel):
    """One turn of an onboarding conversation.

    Which fields matter depends on whether this call OPENS the conversation or continues one, so the
    descriptions say so per field rather than marking everything optional and leaving a caller to guess.
    An integrating channel sends `session_id` on every call after the first and nothing else changes.
    """

    session_id: str | None = Field(
        default=None,
        description="Omit to OPEN a conversation — the response's first event (`session_created`) carries "
                    "the id to use from then on. Required on every later turn; without it the call opens "
                    "another new conversation instead of continuing this one.",
        examples=[None])
    user_response: str = Field(
        default="",
        description="What the applicant said. Empty opens the conversation and streams the agent's "
                    "greeting, so the first call carries no text.",
        examples=["My name is Anna Meyer, born 14 March 1979."])
    segment: str = Field(
        default="retail_sme",
        description="Which onboarding lane the case runs in, one of: retail_sme | wealth | corporate. Set "
                    "when opening; ignored afterwards. The lane decides the due-diligence depth and who a "
                    "blocked case is routed to.",
        examples=["retail_sme"])
    customer_type: str | None = Field(
        default=None,
        description="REQUIRED when opening: individual | legal_entity. Whether the applicant is opening "
                    "this as a person or as a company — it decides whether the beneficial-ownership "
                    "obligations apply at all (AMLR Arts. 51-68), and the lane does not imply it because an "
                    "SME business account runs on the retail_sme lane. There is deliberately no default: "
                    "assuming a person would exempt a company from the ownership rules, and assuming a "
                    "company would fail every genuine applicant.",
        examples=["individual"])
    customer_id: str | None = Field(
        default=None,
        description="Leave this out for a walk-in. A genuine applicant is not in the customer master yet, "
                    "so the service mints an id (`KYC-…`) and returns it on `session_created`. Send one "
                    "only to review somebody who already exists.",
        examples=[None])
    uploaded_doc_type: str | None = Field(
        default=None,
        description="Send on the turn AFTER `POST /api/kyc/documents` to tell the agent a file is waiting "
                    "for it (e.g. passport). The upload on its own does not enter the conversation.",
        examples=[None])

    # The example a caller actually runs: opening a retail walk-in. Swagger fills its request box from
    # this rather than from per-field placeholder strings, which read as though every field were needed.
    model_config = {
        "json_schema_extra": {
            "examples": [
                {"user_response": "", "segment": "retail_sme", "customer_type": "individual"},
            ]
        }
    }


@dataclass(frozen=True)
class _BatchSubject:
    """Who a HEADLESS review is about, standing in for the chat session it never had.

    The governed writer reads four things off a session — the customer, the lane, the subject's kind, and an
    id for its log lines — and a batch review carries all four on its graph state, put there by the run that
    opened the case. It has no ``chat_sessions`` row and never will: its session id names a batch run rather
    than a conversation.

    Not a stub for something missing: every field is a fact the batch established. Frozen, so nothing
    downstream mistakes it for a session it can update.
    """
    session_id: str
    customer_id: str
    segment: str | None
    subject_kind: str | None


def _require_env() -> None:
    """Fail loud at startup if a required variable is missing (no silent defaults)."""
    from agent_framework.config import require
    for var in ("CATALOG", "KYC_MODEL_ENDPOINT", "LAKEBASE_INSTANCE_NAME"):
        require(var)
    # warehouse: either an explicit id or a name to resolve
    if not (os.environ.get("DATABRICKS_WAREHOUSE_ID") or os.environ.get("DATABRICKS_WAREHOUSE_NAME")):
        raise RuntimeError("Set DATABRICKS_WAREHOUSE_ID or DATABRICKS_WAREHOUSE_NAME")


def _kyc_hooks():
    """The KYC-specific behaviour injected into the generic ChatService: the CDD graph, customer-safe
    message rendering (the <say>/scrub net), the <decision> parser, and the governed write.

    The governed write is a NODE in the graph rather than an after-the-fact hook, because the human review
    path depends on its result. Whether a case needs a person is the compliance gate's judgement, and the gate
    reads what the conversation established — so the answer does not exist until the verdict has been resolved
    and written. Making the write a step puts the two in the only workable order: record, read what the gate
    said, then suspend if it asked for a human. It also means the Agent Ledger shows the write where it
    happened, between the agent's conclusion and the escalation.
    """
    import asyncio

    from agent_framework.chat_service import ChatServiceHooks
    from agent_framework.warehouses import get_configured_warehouse_id
    from kyc.agent import build_conversational_graph, extract_decision
    from kyc.agent.headless_graph import BATCH_GRAPH, build_batch_cdd_graph
    from kyc.extract_ownership import declared_ownership
    from kyc.scrub_output import customer_visible
    from kyc.extract_screens import extract_screens
    from kyc.persist_live import persist_live_decision

    def _customer_type(session) -> str:
        """Whether this conversation is about a person or a company — as the APPLICANT declared it.

        It decides whether the ownership obligations apply at all (AMLR Arts. 51-68), so it cannot be inferred
        from whether the agent happened to emit an ownership block: a company whose block was absent or
        malformed would be recorded as a private individual, and the registry check and resolved-UBO
        requirement would never run for it. The applicant chooses what they are opening, so this is declared
        at the start like the lane.

        Fail-loud on an unknown value rather than defaulting: assuming a person exempts a company from the
        ownership rules, and assuming a company fails every genuine person.
        """
        declared = (getattr(session, "subject_kind", None) or "").strip()
        if declared not in ("individual", "legal_entity"):
            raise ValueError(f"session {session.session_id} declared no usable subject kind "
                             f"({declared!r}) — the ownership obligations on the case depend on it")
        return declared

    def render_message(content: str) -> str:
        rendered = customer_visible(content)
        if content and not rendered:
            # Expected on a re-review — the applicant left when the case was referred, and the agent is
            # writing for a compliance reader, so an untagged turn is correct there rather than a leak. It
            # stays a warning because on a LIVE turn it means the applicant saw a blank message.
            logger.warning("Agent turn marked no customer-facing text (<say> absent or empty) — nothing "
                           "shown to the customer for this turn. Expected while re-reviewing a referred "
                           "case (nobody is on the line); a defect during a live conversation.")
        return rendered

    async def record_decision(state: dict) -> dict:
        """Write the conversation's verdict to the governed tables, and say whether a person is needed.

        The graph's own recording step. It returns the facts the routing after it depends on — the ``cdd_id``
        a reviewer will act on, whether the gate refused the agent's conclusion, and the gate's reasons — so
        the decision to suspend is made from the record that was just written rather than from anything the
        model said about itself.

        Raises on a failed write. The graph turns that into a case routed to a human with the failure as its
        reason (``chat_graph.make_record_decision``), which is the fail-closed direction: a customer must never
        be straight-through processed on a decision that was not recorded.
        """
        # The session is looked up by the id the state carries, rather than carried on the state itself: the
        # state is checkpointed to Lakebase, so anything put there has to serialise, and a live object handed
        # into a graph would come back from a resumed run as whatever it was at the moment it was written.
        # One pooled read is cheaper than that class of bug.
        service = get_chat_service()
        session = await service.get_session(state.get("session_id") or "") if service else None
        if session is None:
            # A HEADLESS review has no conversation — its session id names a batch run — so there is no
            # ``chat_sessions`` row to find and never was. The state carries what the session would have
            # supplied: the customer, the lane, and the subject's kind, all set by the run that opened the
            # case. Refusing here instead would leave a reviewer's request for more diligence on a batch case
            # recording nothing at all, which is the defect this path exists to close. A state naming no
            # customer still refuses, below.
            session = _BatchSubject(session_id=str(state.get("session_id") or ""),
                                    customer_id=str(state.get("customer_id") or ""),
                                    segment=state.get("segment"),
                                    subject_kind=state.get("customer_type"))
        messages = list(state.get("messages") or [])
        decision = {"recommendation": state.get("recommendation"),
                    "confidence_score": state.get("confidence_score") or 0.0,
                    "risk_rating": state.get("risk_rating"),
                    "evidence_summary": state.get("evidence_summary") or ""}
        # A pass a reviewer asked for is a re-review, not a fresh onboarding, and the row says so. Its
        # conclusion may also be the FIRST pass's: the agent restates what it can establish, and the gate reads
        # the evidence rather than the prose — so a second pass that resolved nothing correctly reaches the same
        # verdict, on a new row, with the disposition between them showing why it was re-run.
        rounds = int(state.get("review_rounds") or 0)
        if not session.customer_id:
            logger.error("Live decision for session %s has no customer_id — no governed cdd_records row can "
                         "be written, so this case cannot reach a reviewer either", session.session_id)
            return {}
        try:
            screens = extract_screens(messages)
            if not screens:
                logger.warning("No onboarding screens extracted for %s — will miss verify's "
                               "decided_without_screens (did screening run?)", session.session_id)
        except Exception:
            logger.exception("Failed to extract screens for %s (cdd_records still written; "
                             "screening_checks rows NOT)", session.session_id)
            screens = []
        # The declared owners the agent established, for the audit trail. Whether this is a COMPANY is a
        # separate question the applicant answered at the start — an absent block does not make a company a
        # person.
        ownership = declared_ownership(messages)
        # The verdict, the depth, the confidence and the routing all come from the gate, applied to
        # what THIS conversation's tools established — so the lane rules (KYC-011/012) hold
        # structurally rather than by the model following its prompt.
        result = await asyncio.to_thread(
            persist_live_decision, catalog=os.environ.get("CATALOG", ""),
            warehouse_id=get_configured_warehouse_id(), customer_id=session.customer_id,
            segment=session.segment or "retail_sme", decision=decision, screens=screens,
            ownership=ownership, messages=messages, customer_type=_customer_type(session),
            # A reviewer asked for this pass, so it is a MANUAL review rather than the onboarding one. Recorded
            # on the row because the two are different acts of diligence on the same customer, and a reader
            # comparing them has to know which was which.
            cdd_trigger_type="manual" if rounds else "onboarding")
        logger.info("Live decision persisted for %s: agent said %s -> recorded %s (cdd_id=%s, "
                    "%d screens, %d BOs)", session.customer_id, decision.get("recommendation"),
                    result.get("cdd_decision"), result.get("cdd_id"),
                    result.get("screens_written", 0), result.get("beneficial_owners_written", 0))
        await _queue_for_review(session, result, decision)

        # Whether this case now goes to a person is read from the RECORDED verdict, which is the gate's
        # answer: a verdict a reviewer must act on is exactly one the gate would not let stand as an
        # onboarding. Read from the record rather than from the gate object, so what the graph pauses on and
        # what an auditor reads are the same fact.
        needs_human = result.get("cdd_decision") in ("review", "fail")
        reasons = [str(r) for r in (result.get("block_reasons") or []) if str(r).strip()]
        return {"cdd_id": result.get("cdd_id"),
                "awaiting_human_review": needs_human,
                "human_review_reasons": reasons or ([
                    f"the recorded verdict is {result.get('cdd_decision')}, which requires a human decision"]
                    if needs_human else [])}

    async def finalize(session, decision: dict, messages: list) -> None:
        """What is left after the graph has recorded its own verdict and come to rest.

        The governed write is a graph STEP (``record_decision`` above), so there is nothing to persist here.
        This exists because a session whose graph suspended at the human step still needs to be findable as
        such, and because a conversation that reached a decision with no customer to key it to is a defect
        worth stating rather than inferring from a missing row.
        """
        if not session.customer_id:
            logger.error("Session %s reached a decision with no customer_id — nothing was recorded in the "
                         "governed tables for it", session.session_id)

    async def _queue_for_review(session, result: dict, decision: dict) -> None:
        """Put a verdict that needs a human onto the Lakebase work list.

        AFTER the governed write, and never in place of it: the work list is a view of `cdd_records`, so a
        failure here costs a reviewer's speed, not the record. `verify.py` asserts every undecided verdict
        is queued, and `rebuild_from_catalog` repairs any that are not — which is why this can be
        best-effort without a case going missing.

        The row also pins THIS conversation's thread, because that is what the reviewer's decision has to be
        resumed on. Written here rather than looked up later: a customer can hold more than one session — they
        re-apply, or an earlier attempt is still waiting on them — and nothing about a customer identifies which
        of their conversations produced this verdict. A resume that picked their newest session instead would
        deliver the decision to whichever conversation happened to be latest.
        """
        from kyc.review_work_list import enqueue, set_review_thread

        try:
            queued = await enqueue(
                cdd_id=result.get("cdd_id"), customer_id=session.customer_id,
                cdd_decision=result.get("cdd_decision"), segment=session.segment,
                cdd_type=result.get("cdd_type"), routed_to=result.get("routed_to"),
                snapshot={"decision_confidence": result.get("confidence"),
                          "blocked_by_gate": result.get("blocked_by_gate"),
                          "agent_recommendation": decision.get("recommendation")})
            # graph=None: a walk-in is suspended in the service's DEFAULT graph, which is the conversational
            # one. Named explicitly so the column's meaning is the same on every row that has a thread.
            if queued and session.thread_id:
                await set_review_thread(cdd_id=result.get("cdd_id"), thread_id=session.thread_id, graph=None)
            # A verdict a person must act on that reached no queue is the failure this whole path exists to
            # prevent, so it is stated at ERROR rather than inferred from the absence of a row. `enqueue`
            # returning False for a `clear` is not that — straight-through processing means nobody is owed a
            # decision — so only a reviewable verdict is worth complaining about.
            if not queued and result.get("cdd_decision") in ("review", "fail"):
                logger.error("Verdict %s for %s is %s but was NOT queued for review — the case is in the "
                             "governed record and invisible to reviewers until the work list is rebuilt",
                             result.get("cdd_id"), session.customer_id, result.get("cdd_decision"))
        except Exception:
            logger.error("Recorded the verdict for %s but could not queue it for review in Lakebase — the "
                         "case IS in the governed record and verify.py will report it as unqueued; run the "
                         "work-list rebuild to repair.", session.customer_id, exc_info=True)

    async def on_undecided(session, messages: list) -> None:
        """Record a conversation that went quiet without a verdict, so the customer cannot vanish.

        With no verdict there is no cdd_records row, so the customer is in no queue and nobody will ever
        contact them — and the agent may already have told them otherwise (the case that surfaced this had
        been promised a call from an advisor within the day). Why the conversation stopped does not change
        what is owed: somebody applied and nothing was recorded.

        An unconcluded case is exactly what human review is for, so it is written as a review with the gate
        applied to whatever the conversation DID establish — the same rule and the same evidence as any
        other case, plus an honest reason saying no conclusion was reached. A conversation that established
        little simply produces a thinly-evidenced review, which is the correct reading of it.
        """
        if not session.customer_id:
            logger.error("Session %s reached its end with no decision AND no customer_id — nothing can be "
                         "recorded for this conversation", session.session_id)
            return
        screens = []
        try:
            screens = extract_screens(messages)
        except Exception:  # noqa: BLE001
            logger.exception("Could not extract screens while recovering session %s", session.session_id)
        ownership = declared_ownership(messages)
        await asyncio.to_thread(
            persist_live_decision, catalog=os.environ.get("CATALOG", ""),
            warehouse_id=get_configured_warehouse_id(), customer_id=session.customer_id,
            segment=session.segment or "retail_sme",
            # 'escalate' is the truthful conclusion for a case nobody concluded: it goes to a human. The
            # gate re-derives the depth, confidence and routing from the evidence, as on any other case.
            decision={"recommendation": "escalate", "confidence_score": 0.0,
                      "risk_rating": "unknown",
                      "evidence_summary": "The review examined this case but produced no conclusion. "
                                          "Recorded for human review so the customer is not lost; the "
                                          "conversation transcript holds what was established."},
            screens=screens, ownership=ownership, messages=messages,
            customer_type=_customer_type(session),
            # Not an onboarding review: the row exists BECAUSE the diligence never finished, so it must not
            # read as a completed review that happens to be missing its screening.
            cdd_trigger_type="abandoned_intake")
        logger.error("Recovered session %s: customer %s recorded for human review after the review "
                     "reached no conclusion", session.session_id, session.customer_id)

    return ChatServiceHooks(
        build_graph=lambda llm: build_conversational_graph(llm, record_decision=record_decision),
        render_message=render_message, parse_decision=extract_decision, finalize=finalize,
        on_undecided=on_undecided,
        # The headless graph, carrying the SAME governed write. A batch-reviewed case a reviewer sends back
        # is resumed here, in this app, and its second pass must record a verdict of its own: the cohort
        # driver writes the first one set-based, long before any reviewer sees it, so without this the pass
        # ran a full review and produced no row for anybody to act on.
        #
        # Registered from INSIDE this factory because ``record_decision`` is a closure over its imports.
        # Reaching it from the review endpoint by lifting it to module level is what broke the live write
        # twice; a NAME travels to the resume instead.
        alternate_graphs={BATCH_GRAPH: lambda llm: build_batch_cdd_graph(
            llm, record_decision=record_decision)})


async def _build_services():
    """Build the chat service: bind the KYC tools, construct the LLM + graph, open the Lakebase
    checkpointer and chat schema. Idempotent."""
    global _chat_service, _checkpointer_cm
    if _chat_service is not None:
        return
    from databricks_langchain import ChatDatabricks

    # MLflow tracing — configured before the graph is built + autolog attaches (each conversational
    # turn's spans feed the UC trace tables the Agent Ledger extracts). See
    # libs/agent_framework/mlflow_tracing.py. Tracing is a monitored SIDE-CHANNEL: it must NOT block
    # a customer from onboarding. A missing
    # config var or a trace-destination permission gap is logged LOUD (ERROR — never silent, so a
    # tracing regression is caught) but the app still starts and onboards. The onboarding decision is
    # the product; the trace is observability that degrades behind a loud signal.
    try:
        from agent_framework.mlflow_tracing import setup_mlflow_tracing
        setup_mlflow_tracing()
    except Exception:  # noqa: BLE001
        logger.error("MLflow tracing setup FAILED — the intake app will run WITHOUT Agent-Ledger "
                     "traces until this is fixed (check the app SP's audit-schema grants and "
                     "KYC_MLFLOW_EXPERIMENT/KYC_TRACE_SCHEMA)", exc_info=True)

    from agent_framework.chat_service import ChatService
    from agent_framework.checkpointer import create_langgraph_checkpointer
    from agent_framework.db import ensure_schema
    from kyc.agent import init_tools
    from kyc.review_work_list import QUEUE_DDL, QUEUE_TABLES

    # Bind KYC's UC functions + local tools once (fail-loud if UC/warehouse unresolved).
    init_tools(catalog=os.environ["CATALOG"], kyc_schema=os.environ.get("KYC_SCHEMA", "gold"))
    llm = ChatDatabricks(endpoint=os.environ["KYC_MODEL_ENDPOINT"])
    _chat_service = ChatService(hooks=_kyc_hooks(), llm=llm)

    # The chat tables plus KYC's own reviewer work list, in one statement. The queue's DDL travels from the
    # module that owns its vocabulary; the framework runs it, so this database keeps one creator and one
    # insufficient-privilege path.
    await ensure_schema(extra_ddl=QUEUE_DDL, extra_tables=QUEUE_TABLES)
    _checkpointer_cm = create_langgraph_checkpointer()
    saver = await _checkpointer_cm.__aenter__()
    _chat_service.set_checkpointer(saver)
    logger.info("KYC intake service ready (Lakebase checkpointer attached)")


@asynccontextmanager
async def lifespan(app: FastAPI):
    _require_env()
    await _build_services()
    yield
    global _checkpointer_cm
    if _checkpointer_cm is not None:
        await _checkpointer_cm.__aexit__(None, None, None)
        _checkpointer_cm = None
    # Release the pooled Lakebase connections rather than leaving Postgres sessions behind on every
    # redeploy — an app restarted often would otherwise accumulate them until the instance refuses more.
    from agent_framework.db import close_pool
    await close_pool()


_API_DESCRIPTION = """
An **API-first customer due-diligence service**. A channel — a self-service portal, an advisor desk, an
RM front-end — holds one onboarding conversation with the CDD agent over these endpoints; the agent
captures and verifies identity from uploaded documents, screens against the governed sanctions/PEP/
watchlist/adverse-media tables, reads the customer's risk tier from the Risk Engine, and produces a
`clear` / `review` / `fail` verdict persisted to the governed `cdd_records` table.

The conversation is the audit record: every turn is traced, and a deterministic compliance gate — holding
no model — decides whether the agent's conclusion may stand, so a straight-through decision is one a rule
authorised and an auditor can re-derive (AMLR Arts. 19-25, GDPR Art. 22).

### Onboarding one customer

1. **Open** — `POST /api/kyc/onboarding-step` with an empty `user_response`, plus `segment` and
   `customer_type`. Read `session_id` from the first event. Do **not** send `customer_id`: a walk-in has
   none, so one is minted for you.
2. **Converse** — the same endpoint per turn, now with `session_id` and what the applicant said.
3. **Documents** — when the agent asks for one, `POST /api/kyc/documents` (multipart), then send the next
   turn with `uploaded_doc_type` so the agent parses it.
4. **Finish** — a `decision` event on the stream means the verdict is recorded. There is nothing to commit.

### When a human must decide

A verdict of `review` means the case was routed to a person: every wealth and corporate case, and any
retail case the compliance gate refused to straight-through. The **Review** endpoints are that person's
side of the work — `GET /api/kyc/reviews` lists what is waiting, `GET /api/kyc/reviews/{cdd_id}` returns
the case pack, and `POST /api/kyc/reviews/{cdd_id}/decide` records their judgement and closes the case.
Until a decision is recorded there, the case stays open: the machine's verdict and the human's are
separate records, and only the second one concludes a review.

`POST /api/kyc/sweep-undecided` is an operational safety net, not part of a customer's journey: it puts
any conversation that went quiet without a verdict into human review, so an applicant nobody recorded
cannot fall out of every queue.

⚠️ **The sweep is not yet on a schedule in this deployment** — it has to be called. An applicant who
closes the browser mid-conversation is recovered only when somebody runs it, so until it is scheduled,
run it deliberately. The endpoint itself is proven; what is missing is the app-scoped credential a
scheduled caller needs.
"""

app = FastAPI(
    title="AFC Suite — KYC Intake",
    description=_API_DESCRIPTION,
    version="1.0.0",
    lifespan=lifespan,
    openapi_tags=[
        {"name": "Onboarding", "description": "Drive a customer's due-diligence conversation."},
        {"name": "Review", "description": "The bank's side: cases awaiting a human decision, the evidence "
                                          "each rests on, and recording what the reviewer concluded."},
        {"name": "Operations", "description": "Service health and the undecided-conversation sweep."},
    ],
)

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    import os

    if os.getenv("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-anti-financial-crime-suite", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))(?!.*/(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    print(f"dbdemos tracker not enabled: {e}")

# Document upload lives on its own multipart endpoint (SSE can't carry a file) — see app/documents.py.
from kyc.app.documents import router as documents_router  # noqa: E402
app.include_router(documents_router)

# The human review surface: the queue, one case pack, and the disposition that closes a review. A separate
# audience from onboarding — these serve the bank's reviewer, who reads the screening hits and the gate's
# reasons that an applicant never sees.
from kyc.app.reviews import router as reviews_router  # noqa: E402
app.include_router(reviews_router)


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


@app.post(
    "/api/kyc/onboarding-step",
    tags=["Onboarding"],
    summary="Drive one turn of an onboarding conversation",
    # Declared as a stream, not JSON: a caller reading the spec has to know the body arrives as SSE
    # events over a held-open connection, because a client that waits for one JSON object never
    # processes a turn. Declaring the real media type also stops an OpenAPI viewer reporting the
    # stream as a malformed JSON response.
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "The turn's events, streamed as they happen (`text/event-stream`).",
            "content": {"text/event-stream": {
                "schema": {"type": "string"},
                "example": (
                    'data: {"type": "session_created", "session_id": "c3287307-3093-4fd0-a559-2bfb20536697",'
                    ' "segment": "retail_sme"}\n\n'
                    'data: {"type": "agent_message", "content": "Hello and welcome! May I start by asking'
                    ' for your full legal name?"}\n\n'
                    'data: {"type": "tool_start", "tool": "sanctions_check"}\n\n'
                    'data: {"type": "tool_done", "tool": "sanctions_check"}\n\n'
                    'data: {"type": "decision", "recommendation": "onboard", "risk_rating": "low",'
                    ' "confidence_score": 0.94, "evidence_summary": "Identity verified against passport;'
                    ' all screens clear."}\n\n'
                    'data: {"type": "done"}\n\n'),
            }},
        },
        422: {"description": "The call cannot open a conversation: an unknown `segment`, or a "
                             "`customer_type` that is missing or not individual/legal_entity."},
        503: {"description": "The intake service is not ready (a dependency is unavailable) — see "
                             "`GET /health` for which."},
    },
)
async def onboarding_step(step: OnboardingStep):
    """One turn of the CDD conversation, as a Server-Sent Events stream.

    This one endpoint runs the whole journey. Omit `session_id` with an empty `user_response` to open a
    conversation; the stream's first event names the session to send on every later turn.

    Events on the stream, each a `data:` line of JSON with a `type`:

    | type | carries |
    |---|---|
    | `session_created` | `session_id` + `segment` — only on the opening call |
    | `agent_message` | `content`, what to show the applicant |
    | `tool_start` / `tool_done` | `tool` — a screening/enrichment check running |
    | `decision` | `recommendation`, `risk_rating`, `confidence_score`, `evidence_summary` |
    | `done` | the turn is complete; wait for the applicant |
    | `error` | `message` — the turn failed |

    A `decision` event means the verdict is persisted to the governed `cdd_records` table. To attach a
    document mid-conversation, `POST /api/kyc/documents` and then send the next turn with
    `uploaded_doc_type` set.

    **Read the events as they arrive.** A turn that runs several screens holds the connection open for
    tens of seconds while emitting progress, so a client that buffers to the end of the body shows the
    applicant nothing until the turn finishes. An interactive API console typically buffers, which is why
    the response there appears all at once when the turn completes.
    """
    if _chat_service is None:
        raise HTTPException(status_code=503, detail="KYC intake service not ready")

    # Validate what OPENING a conversation needs, here at the boundary. The lane and the subject kind
    # decide which obligations the case carries, so a wrong value must be refused at the call that set it
    # rather than surfacing much later as a failed decision the caller cannot trace back to this request.
    if not step.session_id:
        if step.segment not in SEGMENTS:
            raise HTTPException(
                status_code=422,
                detail=f"segment must be one of {', '.join(SEGMENTS)} — got {step.segment!r}")
        if step.customer_type not in CUSTOMER_TYPES:
            raise HTTPException(
                status_code=422,
                detail=f"customer_type is required when opening a conversation and must be one of "
                       f"{', '.join(CUSTOMER_TYPES)} — got {step.customer_type!r}. It decides whether the "
                       f"beneficial-ownership obligations apply, so there is no safe default.")

    async def gen():
        if not step.session_id:
            # New conversation: mint a session (segment + customer_id seed the lane + persist),
            # emit session_created, then stream the greeting.
            session = await _chat_service.create_session(
                segment=step.segment, subject_kind=(step.customer_type or ""),
                customer_id=step.customer_id)
            yield _sse({"type": "session_created", "session_id": session.session_id,
                        "segment": session.segment})
            async for event in _chat_service.stream_initial(session.session_id):
                yield _sse(event)
        else:
            async for event in _chat_service.stream_message(
                    step.session_id, step.user_response, uploaded_doc_type=step.uploaded_doc_type):
                yield _sse(event)

    return StreamingResponse(gen(), media_type="text/event-stream")


@app.post("/api/kyc/sweep-undecided", tags=["Operations"],
          summary="Put every conversation that went quiet without a verdict into human review")
async def sweep_undecided(idle_minutes: int | None = None):
    """Record every conversation that has gone quiet without producing a verdict.

    A conversation can stop without one for reasons the app cannot tell apart — the agent finished its work
    and failed to conclude, a turn errored, the person closed the browser. In every case somebody applied
    and nothing was recorded, so they are in no queue and nobody will contact them. This finds those
    sessions and puts each into human review.

    Driven by SILENCE rather than by how far the journey got: which steps end the work is a property of the
    agent's prompt, and a prompt that grows a stage would silently move that line.

    ``idle_minutes`` defaults to the configured window and cannot go below the configured floor — a sweep
    more eager than that records people who are still typing, and once a case is in review a reviewer must
    handle it. Both live in ``kyc.core.policy`` for a bank to tune. Called on a schedule (see the DAB job).
    """
    from kyc.core.policy import (UNDECIDED_SWEEP_IDLE_MINUTES_DEFAULT,
                                 UNDECIDED_SWEEP_IDLE_MINUTES_FLOOR)

    if _chat_service is None:
        raise HTTPException(status_code=503, detail="KYC intake service not ready")
    window = UNDECIDED_SWEEP_IDLE_MINUTES_DEFAULT if idle_minutes is None else idle_minutes
    if window < UNDECIDED_SWEEP_IDLE_MINUTES_FLOOR:
        raise HTTPException(
            status_code=400,
            detail=f"idle_minutes must be at least {UNDECIDED_SWEEP_IDLE_MINUTES_FLOOR} — a shorter window "
                   f"records customers who are still typing as abandoned")
    swept = await _chat_service.sweep_undecided_sessions(idle_minutes=window)
    return {"swept": len(swept), "session_ids": swept, "idle_minutes": window}


@app.get("/health", tags=["Operations"],
         summary="Whether this instance can actually take a conversation")
async def health():
    """Whether this instance can actually take a conversation.

    ``status`` reflects the dependencies, not merely that the process is answering. A health check that says
    ok while its database is unreachable is worse than none: whatever reads it — a load balancer, a probe, a
    person — keeps sending customers to an instance that cannot record their decision, and the failure
    surfaces as lost applications rather than as an unhealthy instance. The conversation needs Lakebase (the
    session and its checkpoints) and the agent, so neither being available is ``degraded``, and the reason is
    named so a reader knows which.
    """
    lakebase = "connected"
    try:
        from agent_framework.db import get_conn
        async with get_conn() as conn:
            await conn.execute("SELECT 1")
    except Exception:
        lakebase = "unavailable"
        logger.error("health: Lakebase is unreachable — this instance cannot hold a conversation",
                     exc_info=True)
    agent = "live" if _chat_service else "not_ready"
    unmet = [n for n, ok in (("lakebase", lakebase == "connected"), ("agent", agent == "live")) if not ok]
    if unmet:
        logger.error("health: reporting degraded — unavailable dependencies: %s", ", ".join(unmet))
    return {"status": "degraded" if unmet else "ok", "unavailable": unmet,
            "lakebase": lakebase, "agent": agent}


# The fixed test personas per lane, mirrored from internal/test_scenarios/kyc/walkin_driver.py — the same
# identities every walk-in of that lane was driven with, so a walk-in's documents (the passport carries the
# name, the utility bill the address) describe exactly this person. Held here rather than imported because
# walkin_driver lives under internal/ (test scenarios), which the shippable app does not depend on. Only the
# fields the reply-hints show; the wealth persona carries the source-of-wealth narrative the lane needs.
_DEV_PERSONAS = {
    "retail_sme": {"full_name": "Lise Vandermeer", "date_of_birth": "1990-04-12", "nationality": "Dutch",
                   "residence_address": "Keizersgracht 128, 1015 CW Amsterdam, Netherlands",
                   "customer_type": "individual",
                   "source_of_funds": "salary as a software engineer; day-to-day banking and savings"},
    "wealth": {"full_name": "Katarina Aaltonen", "date_of_birth": "1974-09-30", "nationality": "Dutch",
               "residence_address": "Apollolaan 171, 1077 AS Amsterdam, Netherlands",
               "customer_type": "individual",
               "source_of_funds": "proceeds from the 2019 sale of my logistics business, now in a portfolio",
               "source_of_wealth": "2019 sale of Aaltonen Logistics BV (~EUR 14m), reinvested in listed "
                                   "equities and real estate"},
    "corporate": {"full_name": "Thomas Berger", "date_of_birth": "1982-02-17", "nationality": "Dutch",
                  "residence_address": "Zuidas Tower, Gustav Mahlerlaan 10, 1082 PP Amsterdam, Netherlands",
                  "customer_type": "legal_entity", "company_name": "Meridian Trade Partners B.V.",
                  "source_of_funds": "operating revenue from wholesale trade; EU trade treasury and payments",
                  "ownership": "I own 60% directly; my co-founder Sofia Klein holds the other 40% — no "
                               "nominees, trusts, or intermediate holding companies"},
}


@app.get("/api/kyc/dev/random-customer", tags=["Dev"],
         summary="A test persona for a lane — reply hints + a matching walk-in's documents (dev)")
async def dev_random_customer(segment: str = "retail_sme"):
    """The lane's test persona for the intake UI: who to say you are, and documents that describe that person.

    A convenience for the dev intake surface only — it lets the tester drive a realistic conversation without
    inventing a person or finding a file. READ-ONLY; it writes nothing and is not part of any customer channel.

    Two consistent halves. The identity HINTS come from the lane's fixed persona (name, DOB, nationality,
    address, source of funds — and, for wealth, the source-of-wealth narrative the lane's diligence needs).
    The DOCUMENTS come from an existing walk-in of the SAME lane: those walk-ins were driven with this exact
    persona, so the passport carries this name and the utility bill this address — the identity the tester
    types and the identity in the uploaded documents agree, which is what the agent's subject-confirmation
    check requires. A wealth pick therefore includes a real source-of-wealth document; retail and corporate
    carry passport + utility bill. The bytes are returned base64 so the UI re-uploads them through the
    ordinary ``POST /api/kyc/documents`` path. No customer_id is returned as the conversation's id — a walk-in
    still mints its own ``KYC-…``; the persona is only the source of realistic answers.
    """
    import asyncio
    import base64

    if segment not in SEGMENTS:
        raise HTTPException(status_code=422,
                            detail=f"segment must be one of {', '.join(SEGMENTS)} — got {segment!r}")
    persona = _DEV_PERSONAS[segment]

    def _docs():
        from databricks.sdk import WorkspaceClient

        from agent_framework.sql import run_query
        from agent_framework.warehouses import get_configured_warehouse_id

        cat = os.environ["CATALOG"]
        schema = os.environ.get("KYC_SCHEMA", "gold")
        wh = get_configured_warehouse_id()
        ws = WorkspaceClient()
        # A random walk-in of THIS lane that has documents — its docs describe the lane's persona. One document
        # per type (a customer may carry several passports across re-runs); the newest of each. rand() so each
        # click is a different set of the same person's documents.
        docs_rows = run_query(
            f"""SELECT document_type, document_path FROM (
                    SELECT d.document_type, d.document_path,
                           row_number() OVER (PARTITION BY d.document_type
                                              ORDER BY d.uploaded_at DESC) AS rn
                      FROM {fq(cat, schema, 'documents')} d
                      JOIN {fq(cat, schema, 'cdd_records')} r ON r.customer_id = d.customer_id
                     WHERE r.segment_reviewed = :seg AND r.customer_id LIKE 'KYC-%'
                       AND r.customer_id = (
                           SELECT r2.customer_id FROM {fq(cat, schema, 'cdd_records')} r2
                            JOIN {fq(cat, schema, 'documents')} d2 ON d2.customer_id = r2.customer_id
                           WHERE r2.segment_reviewed = :seg AND r2.customer_id LIKE 'KYC-%'
                             AND d2.document_path IS NOT NULL
                           ORDER BY rand() LIMIT 1)
                       AND d.document_path IS NOT NULL)
                 WHERE rn = 1 ORDER BY document_type""",
            warehouse_id=wh, workspace_client=ws,
            parameters=[{"name": "seg", "value": segment, "type": "STRING"}])
        docs = []
        for doc_type, path in docs_rows:
            try:
                content = ws.files.download(path).contents.read()
            except Exception:
                logger.warning("dev random-customer: could not read %s — skipping", path)
                continue
            docs.append({"document_type": doc_type,
                         "filename": path.rsplit("/", 1)[-1],
                         "content_b64": base64.b64encode(content).decode()})
        return docs

    docs = await asyncio.to_thread(_docs)
    return {**persona, "segment": segment, "documents": docs}


# Slim UI at / — index.html is the dev intake chat (a testing surface, not a customer channel);
# review.html is the REVIEWER's screen over the /api/kyc/reviews endpoints. Mounted last so it cannot
# shadow the API routes above.
_UI_DIR = Path(__file__).parent / "ui"
if _UI_DIR.exists():
    app.mount("/", StaticFiles(directory=str(_UI_DIR), html=True), name="ui")
