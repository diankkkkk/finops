"""The headless CDD graph — the live conversational agent, minus the conversation.

A batch run is a collection of individual reviews. Each one is the same agent doing the same work as a
walk-in, so this graph is ``graph.build_conversational_graph`` with one node swapped: where the live
graph waits for the customer (``wait_for_user``), this one closes the file (``conclude``). Everything
else is shared — the same ``TOOL_REGISTRY``, the same ``ToolNode``, the same message-based
``ConvCddState``, the same lane overlays from ``kyc.core.policy``.

The agent runs the whole journey itself: it reads the identity document, screens the party, resolves
ownership for an entity, and reads the risk tier. Nothing is pre-computed and handed to it, because a
review whose evidence was gathered elsewhere leaves a trace that shows only a fragment of the diligence —
and the trace IS the audit record (AMLR Art. 77).

Two things are prepared before the agent starts, mirroring the live path exactly:

* **documents** — a walk-in uploads through ``POST /api/kyc/documents``, which parses the file and
  writes the ``gold.documents`` row *before* the agent's ``parse_id_document`` reads it. The batch
  equivalent parses the scans staged in the volume. Onboarding only: an existing customer under
  periodic or event-driven review already has document rows, often several versions.
* **ownership edges** — ``ownership_lookup`` reads ``gold.ownership_structures``, the registry's stated
  structure. Snapshotting the register is ingestion; resolving it to natural persons is the agent's work.

The gate decides whether this review's conclusion may stand (``kyc.core.gate.apply_gate``), so the
same facts always yield the same outcome and an auditor can re-derive it from the stored row.
"""
from __future__ import annotations

import json
import logging
import os
import uuid
from contextlib import contextmanager
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, Field
from langgraph.graph import END, StateGraph
from langgraph.prebuilt import ToolNode

from kyc.agent.state import ConvCddState
from kyc.agent.tools import TOOL_REGISTRY, reviewing_endpoint
from kyc.core.policy import lane_overlay
from kyc.core.required_evidence import check_required_evidence, wealth_depth_from_messages
from kyc.extract_screens import extract_risk_tier

logger = logging.getLogger(__name__)

# The name this graph is registered and resumed under. It lives beside the graph rather than beside either
# caller, because three modules have to agree on it — the app registers the graph under it, the batch records
# it on a case it suspends, and the review endpoint resumes by it — and a name that agrees with nothing
# resumes nothing: the endpoint would report the case as having no suspended graph at all.
BATCH_GRAPH = "batch_cdd"

# The agent works one case; a bounded number of model turns keeps cost and runtime predictable across a
# whole cohort. A case that has not concluded by then is handed to a human — never left undecided. A
# corporate file uses a dozen checks across several turns (identity parse, the screening battery,
# registry, ownership chain, UBO resolution, risk), so the ceiling leaves room for the work
# AND for the closing turn that states the findings.
MAX_TURNS = 16

# Endpoint throttling under a cohort's concurrent load. Retries are exponential-backoff inside the client;
# the rate limit is a shared budget across the whole pool, set below the endpoint's capacity so a burst
# waits rather than being rejected.
_MAX_ENDPOINT_RETRIES = 8
# Each review makes ~20 model calls (a turn per journey stage), so a modest pool still generates
# sustained load. Retries absorb a burst; they cannot absorb a rate that exceeds the
# endpoint's capacity — 13 of 40 reviews still exhausted their retries at 4 workers and 2 rps. Throughput
# per case matters less than the whole cohort completing: a review that could not run is worth nothing.
_REQUESTS_PER_SECOND = 1.0

# The AMLR Art. 20 battery every review must run, whatever the file looks like. Checked structurally after
# each turn: seeing ANY of these means the agent has started screening (the prompt lists all five, and the
# deterministic required-evidence check holds it to the full set).
_MANDATORY_SCREENS = frozenset({
    "sanctions_check", "pep_screening", "enhanced_pep_screening", "news_search", "check_fraud",
    "check_sanctioned_country"})

_SYSTEM_PROMPT = """\
You are a due-diligence analyst reviewing ONE customer file. Nobody is available to ask — no customer is
on the line — so you work from the file below and the checks you can run yourself. Every fact you need
comes from a tool; nothing has been gathered for you.

## THE JOURNEY — work through it in order, do not skip a stage

**Stage 1 — Identity.** Call `parse_id_document`. It returns the identity document on file for this
customer, its extraction quality, when it was captured (`captured_on`, `age_days`), and how many versions
are on file.
  - `extraction_quality` = **good** → identity is verified from the document; note the parsed name,
    date of birth, and nationality and check them against the file below.
  - **poor** / **unreadable** / `status` = no_document → identity is NOT established. Record that as a
    gap; there is nobody to ask for a re-upload.
  - A document is proof AS OF `captured_on`. One captured more than five years ago, or whose parsed expiry
    date has passed, is a gap even when the parse was clean — say so explicitly.
Then call `extract_proof_of_address` for the address, judging its age the same way.

**Stage 2 — Screening.** Run the mandatory battery on the party named in the file: `sanctions_check`,
`pep_screening`, `news_search`, `check_fraud`, and `check_sanctioned_country` on their country. These are
obligations, not options — they run for EVERY customer, because they are the AMLR Art. 20 floor rather
than a response to something suspicious. An empty result or "no records found" is a POSITIVE finding: the
customer is clean on that check, not a gap.

Run them even when the file is thin, contradictory, or obviously unworkable. A file missing half its
details is not a reason to skip the battery — it is a reason to screen the party you DO have and record
what is missing. A review that concluded without screening anybody established nothing, whatever else it
correctly observed about the file.

**Stage 3 — Enhanced checks where the file calls for them** (AMLR Arts. 33, 34-41). Also obligations, not
options — recording a red flag is not the same as investigating it:
  - a PEP or watchlist hit, or a wealth-segment customer  ->  `enhanced_pep_screening` on the party name
  - a legal entity or a corporate-segment customer        ->  `lookup_registry` on the name, then
                                                              `ownership_lookup` on the customer_id, then
                                                              `resolve_ubo` and `ownership_analysis` on
                                                              the chain it returns
  - a sanctions or adverse-media hit on a customer who is ALREADY onboarded (the review type below is
    not "onboarding")                                      ->  `enhanced_pep_screening`, and the ownership
                                                              chain again for an entity: a new hit on an
                                                              existing relationship is exactly what must
                                                              be dug into

**Stage 4 — Risk.** Call `score_risk` ONCE, built from what YOUR checks established: the country code,
the segment, whether your own sanctions/PEP screens hit, how many adverse-media articles came back, and
for an entity the ownership facts you resolved.

**Stage 5 — Source of wealth (WEALTH lane only).** Call `assess_wealth_narrative_depth`. It judges the one
requirement your other checks cannot settle: whether the file explains HOW the capital was accumulated,
with specifics. Skip this stage entirely for retail/SME and corporate. Everything else the lane requires —
identity, address, the screening battery, the risk tier, the ownership chain — is read from the results of
the checks you already ran, so there is no separate call to make for it.

**Stage 6 — Stop.** Once you have nothing further to check, say in plain words that
your review is DONE and what it concluded. A case you are handing to a human is a finished review — say so
that way, and keep what the human must still obtain separate from the state of your own work. You will
then be asked to record your findings on a fixed form.

You DO reach your own conclusion — onboard, escalate, or reject — on the evidence you gathered. A
deterministic gate then checks it: it will not let an onboard stand that the evidence does not support,
and it never overrides caution, so escalate whenever you are unsure rather than guessing at onboard. On a
clean, fully-evidenced retail file, your onboard is the decision.

You do NOT assign the risk rating or the diligence depth — `score_risk` supplies the tier and a
deterministic rule sets the depth from it. Nobody reads your prose during the review, so write plainly and
skip the customer-facing wording the live intake agent uses.
"""


class AnalystFindings(BaseModel):
    """The closing record of one review, on a fixed form.

    Schema-enforced rather than parsed out of prose: a model asked for reasoning AND a JSON blob in one
    free-text answer reliably returns its own shape, and an unreadable conclusion would leave the audit
    row without the sufficiency it exists to record. The framework holds the model to these fields.
    """
    recommendation: Literal["onboard", "escalate", "reject"] = Field(
        description=("What YOU conclude should happen, on the evidence you gathered. onboard = the file is "
                     "complete, every mandatory check ran clean, and nothing needs a human; escalate = a "
                     "human must decide — anything unresolved, contradictory, thin, or beyond a routine "
                     "file; reject = you found a CONFIRMED SANCTIONS DESIGNATION. Use reject only for "
                     "that: an unreadable document or an unresolvable ownership chain is an escalate, "
                     "because refusing a customer is a decision a human makes and a designation is the "
                     "one case where the law leaves nothing to weigh. "
                     "State your own judgement: a deterministic gate checks it afterwards and will not let "
                     "an unsupported onboard stand, but it never overrides caution — so escalate whenever "
                     "you are unsure rather than guessing at onboard."))
    sufficiency: Literal["sufficient", "need_more", "ambiguous"] = Field(
        description=("sufficient = every check the file called for has run and the requirements are "
                     "answered; need_more = a requirement is still unanswered and no available check "
                     "would settle it; ambiguous = the evidence is ACTIVELY CONTRADICTORY (rare — not "
                     "for thin or missing evidence)"))
    rationale: str = Field(
        description="What you established and why, naming the specific evidence, tool result, or unmet "
                    "requirement. Name any requirement you could not satisfy.")
    evidence_gaps: list[str] = Field(
        default_factory=list,
        description="Requirements still unanswered after your checks. Empty when nothing is outstanding.")
    escalation_note: str = Field(
        default="",
        description="For a case a human must pick up: what to resolve and what to obtain. Empty when the "
                    "file is clean and complete.")
    review_closed: str = Field(
        description="ONE sentence stating that YOUR review is finished and what it concluded — the checks "
                    "you ran and the judgement you reached. This is about the REVIEW, not the customer's "
                    "outstanding paperwork: a case handed to a human is a FINISHED review, and whatever "
                    "the human must still obtain belongs in escalation_note. Never describe the review "
                    "itself as pending, awaiting, or incomplete once you have finished it.")


def _file_brief(findings: dict, *, trigger_type: str) -> str:
    """The customer file the analyst opens — who the customer is, and nothing it should verify itself.

    Deliberately thin: identity, screening, and ownership are the agent's own work, so stating their
    outcomes here would let a review conclude without running them.
    """
    lines = [
        "CUSTOMER FILE",
        f"  customer_id: {findings.get('customer_id')}",
        f"  name: {findings.get('display_name')}",
        f"  segment: {findings.get('segment')}",
        f"  customer type: {findings.get('customer_type')}",
        f"  country: {findings.get('country_code') or 'not on file'}",
        f"  review type: {trigger_type}",
    ]
    if trigger_type != "onboarding":
        lines.append("  NOTE: this is a re-review of an EXISTING customer. Judge what is CURRENT — an "
                     "identity document accepted years ago may since have expired, and a list may have "
                     "designated a party who was clean at onboarding.")
    return "\n".join(lines)


def record_findings(llm, messages: list) -> dict | None:
    """Ask the model to record its findings on the fixed form, given the review it just performed.

    Returns the validated fields, or None if even the schema-enforced call fails — the review then has no
    stated conclusion and the caller escalates the case rather than assuming it is clean.
    """
    try:
        structured = llm.with_structured_output(AnalystFindings)
        result = structured.invoke(list(messages) + [HumanMessage(content=(
            "Your review is complete. Record your findings for the audit record. Handing a case to a human "
            "closes YOUR review — state that plainly, and put whatever the human must still obtain in the "
            "escalation note rather than describing the review as unfinished."))])
        if isinstance(result, AnalystFindings):
            return result.model_dump()
        return AnalystFindings.model_validate(result).model_dump()
    except Exception as exc:
        logger.error("could not record findings for this review (%s) — the case has no stated "
                     "conclusion and must be escalated: %s", type(exc).__name__, exc, exc_info=True)
        return None


def make_analyst(llm):
    """Build the analyst node — binds the tools and runs one model turn.

    The live path's ``chat_agent`` with the conversation removed: same ``bind_tools``, same lane overlay,
    no ``<say>`` handling and no ``<decision>`` parse (the decision rule owns the verdict).
    """
    tools = list(TOOL_REGISTRY.values())
    # The model may emit several independent checks in one turn; the ToolNode runs them concurrently.
    model_with_tools = llm.bind_tools(tools)

    def analyst(state: ConvCddState) -> dict:
        messages = list(state.get("messages", []))
        if not messages or not isinstance(messages[0], SystemMessage):
            # The same per-segment lane overlay the live agent gets, so questioning depth, required
            # tools, and routing match the lane in both paths.
            overlay = lane_overlay(state.get("segment"))
            messages = [SystemMessage(content=_SYSTEM_PROMPT + ("\n\n" + overlay if overlay else ""))
                        ] + messages
        response = model_with_tools.invoke(messages)
        return {"messages": [response], "turns": state.get("turns", 0) + 1}

    return analyst


def _route_after_analyst(state: ConvCddState) -> str:
    """Run whatever the agent called; otherwise close the review.

    Reads a STRUCTURAL fact — did the model emit tool calls — not a model-authored label, so a wording
    quirk can never strand a check the file required.

    Where the live graph waits for the customer, this closes instead: nobody is going to say anything
    more, so a turn that called no tool and stated no findings gets ONE prompt to conclude
    (``conclude``), then the review ends. Looping back to the analyst with nothing new would spin until
    the ceiling and produce no conclusion at all.
    """
    if state.get("turns", 0) >= MAX_TURNS:
        return END
    messages = state.get("messages", [])
    if messages:
        last = messages[-1]
        if isinstance(last, AIMessage) and getattr(last, "tool_calls", None):
            return "tools"
    # The mandatory battery and the gate are stages, not judgement calls, so a review that stopped without
    # either is not finished. Both are demanded STRUCTURALLY — from the transcript, not from the model
    # remembering — because a model reasoning its way past a stage is exactly how a step gets skipped: one
    # case correctly observed that a corporate file had no company, and concluded without screening anybody.
    if not state.get("floor_reminded") and not _screens_run(messages):
        return "require_screening"
    # Only the wealth lane has a requirement that no tool result can settle. Everywhere else a missing
    # requirement is already visible as a missing result, so there is nothing to demand.
    if (state.get("segment") == "wealth" and not state.get("gate_reminded")
            and wealth_depth_from_messages(messages) is None):
        return "require_wealth_assessment"
    return END if state.get("conversation_complete") else "conclude"


def _screens_run(messages: list) -> bool:
    """Whether the mandatory screening battery has produced any result yet.

    Reads the RESULTS (tool messages) rather than the calls, so a screen counts only once it has actually
    come back — a call the model emitted but that errored has established nothing.
    """
    for m in messages:
        if getattr(m, "type", "") != "tool":
            continue
        name = str(getattr(m, "name", "") or "").rsplit("__", 1)[-1]
        if name in _MANDATORY_SCREENS:
            return True
    return False


def _require_screening(state: ConvCddState) -> dict:
    """Send the agent back for the mandatory battery it has not yet run."""
    return {
        "floor_reminded": True,
        "messages": [HumanMessage(content=(
            "You have not screened this party. Run `sanctions_check`, `pep_screening`, `news_search`, "
            "`check_fraud` on the name in the file and `check_sanctioned_country` on their country now. "
            "This is the AMLR Art. 20 floor — it applies however thin or contradictory the file is, and "
            "no review can be concluded without it. Screen the party you have and record what is missing "
            "separately."))],
    }


def _require_wealth_assessment(state: ConvCddState) -> dict:
    """Send a wealth-lane agent back for the one requirement no tool result can settle.

    Every other mandatory requirement is read from the review's own tool results, so there is nothing to
    demand for it — a missing screen is already visible as a missing result. Source-of-wealth DEPTH is the
    exception (AMLR Arts. 34-41): no column records whether a narrative explains how capital accumulated.
    """
    return {
        "gate_reminded": True,
        "messages": [HumanMessage(content=(
            "You have not assessed this wealth customer's source of wealth. Call "
            "`assess_wealth_narrative_depth` now — no review in the wealth lane can be concluded without "
            "it, and it is the one requirement your other checks cannot settle."))],
    }


def make_conclude(llm):
    """Build the closing node — records the findings on the schema-enforced form."""
    def conclude(state: ConvCddState) -> dict:
        found = record_findings(llm, state.get("messages", []))
        return {"analyst_findings": found or {}, "conversation_complete": bool(found)}
    return conclude


def _route_after_conclude(state: ConvCddState) -> str:
    """Where a concluded review goes: to the governed write on a re-review, to the pack, or to the end.

    A pass a REVIEWER asked for records its own verdict. The cohort driver writes the first one set-based,
    after the whole cohort is reviewed and before any reviewer sees it — so a re-review, which happens later
    and for one case, has no other way to record what it just did. Without that step a reviewer's request for
    more diligence burned a full agent pass and produced no row for anybody to act on.

    Otherwise keyed on the flag the CALLER set from the gate, never on the agent's own recommendation: a review
    that could route itself away from a human would be deciding its own oversight. A caller that sets nothing
    gets a graph ending at ``conclude``, so nothing changes for a path that has not opted in.
    """
    if state.get("review_rounds"):
        return "record_decision"
    return "assemble_case_pack" if state.get("awaiting_human_review") else END


def build_batch_cdd_graph(llm, *, record_decision=None) -> StateGraph:
    """Return the uncompiled headless CDD graph — the conversational graph, closing instead of waiting.
    Bind tools first via ``tools.init_tools`` so TOOL_REGISTRY is populated.

    Where the gate requires a person, the review continues INSIDE this graph: the agent writes the reviewer's
    briefing, the graph suspends, and the reviewer's decision either ends it or sends the case back to the
    analyst for another pass (:mod:`kyc.agent.review`). Suspending needs a checkpointer — a caller that
    compiles this without one gets a graph that reaches the pause and cannot hold it, so the batch driver
    only sets ``awaiting_human_review`` when it has one.

    ``record_decision`` is the governed write, injected exactly as the live graph injects it, and it is what
    gives a reviewer's ``request_info`` an effect on a batch-reviewed case: the cohort driver writes the first
    verdict set-based, so a pass asked for afterwards has no other way to record itself. The batch driver
    passes nothing — it writes its own — and gets a node that records nothing, so its behaviour is unchanged.
    """
    from kyc.agent.chat_graph import _route_after_record, make_record_decision
    from kyc.agent.review import (human_review, make_apply_human_decision, make_assemble_case_pack,
                                  route_after_human_decision)

    graph = StateGraph(ConvCddState)
    graph.add_node("analyst", make_analyst(llm))
    graph.add_node("tools", ToolNode(list(TOOL_REGISTRY.values())))
    graph.add_node("require_screening", _require_screening)
    graph.add_node("require_wealth_assessment", _require_wealth_assessment)
    graph.add_node("conclude", make_conclude(llm))
    graph.add_node("record_decision", make_record_decision(record_decision))
    graph.add_node("assemble_case_pack", make_assemble_case_pack(llm))
    graph.add_node("human_review", human_review)
    graph.add_node("apply_human_decision", make_apply_human_decision())

    # A case the gate has ALREADY escalated enters at the briefing rather than re-running the diligence: the
    # evidence was gathered by the run that escalated it, and re-establishing it would both cost a second
    # full review and risk reaching a different conclusion about the same file. It enters at the PACK rather
    # than at the pause so the reviewer still gets a briefing — the case pack is part of the review path, not
    # a by-product of the review that preceded it.
    graph.set_conditional_entry_point(
        lambda state: "assemble_case_pack" if state.get("awaiting_human_review")
                      and state.get("analyst_findings") else "analyst",
        {"assemble_case_pack": "assemble_case_pack", "analyst": "analyst"})
    graph.add_conditional_edges("analyst", _route_after_analyst,
                                {"tools": "tools", "require_screening": "require_screening",
                                 "require_wealth_assessment": "require_wealth_assessment",
                                 "conclude": "conclude", END: END})
    graph.add_edge("tools", "analyst")
    graph.add_edge("require_screening", "analyst")
    graph.add_edge("require_wealth_assessment", "analyst")
    graph.add_conditional_edges("conclude", _route_after_conclude,
                                {"record_decision": "record_decision",
                                 "assemble_case_pack": "assemble_case_pack", END: END})
    # After the write, the same question the live path asks: did the gate that judged THIS pass ask for a
    # person again? Read from what was recorded, never from the agent's own conclusion.
    graph.add_conditional_edges("record_decision", _route_after_record,
                                {"assemble_case_pack": "assemble_case_pack", END: END})
    graph.add_edge("assemble_case_pack", "human_review")
    graph.add_edge("human_review", "apply_human_decision")
    # The one edge that makes this a workflow rather than a traced pause: a reviewer who asks for more
    # evidence sends the case back to the analyst, which then concludes again in the SAME session.
    graph.add_conditional_edges("apply_human_decision", route_after_human_decision,
                                {"analyst": "analyst", END: END})
    return graph


def _ensure_evidence_tools() -> None:
    """Populate ``TOOL_REGISTRY`` if a caller has not already done so.

    Registering the UC function tools needs a SQL warehouse. Without one the agent has no checks at all,
    so fail LOUD rather than run reviews that can establish nothing.
    """
    if TOOL_REGISTRY:
        return
    from kyc.agent.tools import init_tools
    init_tools()


def _setup_batch_tracing() -> bool:
    """Trace the headless runs to their OWN MLflow experiment. Returns whether tracing is on.

    MLflow 3 links an experiment to one Unity Catalog trace location permanently, so the batch cannot
    share the intake app's experiment — it gets its own experiment and table prefix, and the Agent Ledger
    reads both. Tracing is observability: if it cannot be configured the run still decides every case, so
    this never aborts the caller. Logged at ERROR — a lost audit trail is never silent.

    GraphInterrupt suppression is ON because this graph now SUSPENDS: a case the compliance gate will not let
    stand pauses at ``human_review`` until a person decides. LangGraph raises ``GraphInterrupt`` as control
    flow to do that, and without the suppression MLflow records the pause as a span EXCEPTION — so a correctly
    escalated case reads in the ledger as a review that crashed, with the whole case-pack payload rendered as
    an error message.
    """
    try:
        from agent_framework.mlflow_tracing import setup_mlflow_tracing
        setup_mlflow_tracing(experiment_var="KYC_BATCH_MLFLOW_EXPERIMENT",
                             table_prefix_var="KYC_BATCH_TRACE_TABLE_PREFIX",
                             suppress_graph_interrupt=True)
        return True
    except Exception as exc:
        logger.error("batch tracing unavailable — cases will be decided but not traced, so this run "
                     "will not appear in the Agent Ledger: %s", exc, exc_info=True)
        return False


def _tools_called(messages: list) -> list[str]:
    """The checks that actually RAN for this case, in order, from the tool calls the model made.

    Read from the messages rather than from anything the model asserted about itself: the audit row must
    record what happened, not what was claimed.
    """
    called: list[str] = []
    for m in messages:
        for call in (getattr(m, "tool_calls", None) or []):
            name = call.get("name") if isinstance(call, dict) else getattr(call, "name", None)
            if name:
                called.append(str(name).rsplit("__", 1)[-1])
    return called


@contextmanager
def _reviewed_case(*, session_id: str, customer_id: str, trigger_type: str, traced: bool):
    """Trace one review as a single span, tagged with its session and the case it belongs to.

    The tag has to be applied from INSIDE the span — ``update_current_trace`` needs a trace already
    running, and there is none until the graph is invoked. Opening the span here also gives every review a
    single named root, so a case's spans group under one entry instead of a bare ``LangGraph``.

    The session is unique per review, so re-running a batch never merges into an earlier session — traces
    from different runs collapsing into one is what made the Agent Ledger read a finished case as still in
    progress. ``customer_id`` and ``trigger_type`` ride as tags so a case stays findable across every run
    that reviewed it.
    """
    if not traced:
        yield
        return
    import mlflow
    with mlflow.start_span(name=f"cdd_review:{customer_id}"):
        try:
            mlflow.update_current_trace(
                metadata={"mlflow.trace.session": session_id},
                tags={"customer_id": customer_id, "trigger_type": trigger_type})
        except Exception as exc:
            logger.error("could not tag the trace for %s — it will not group in the Agent Ledger: %s",
                         customer_id, exc, exc_info=True)
        yield


def assess_cohort(roster: list[dict], *, trigger_type: str, max_workers: int = 2) -> dict:
    """Run the headless CDD agent for every cohort member, concurrently.

    Per customer the agent performs the whole review — reads the identity document, screens the party,
    resolves ownership for an entity, and reads the risk tier — then states
    its findings. Each step is an endpoint round-trip rather than Spark work, so cases overlap on the
    driver.

    Shared by all three headless paths: onboarding, the periodic/event-driven cohort refresh, and the
    single-customer re-CDD (a cohort of one). ``trigger_type`` reaches the agent, which judges a
    re-review against what is CURRENT rather than re-proving the original identity capture.

    Fails CLOSED per case: a case whose agent cannot run, or that left a mandatory requirement unmet, is
    non-compliant with a stated reason so it escalates to a human — never passes unevaluated.

    ``roster`` carries only who each customer is — identity, screening, and ownership are the agent's own
    work, so nothing about them is passed in.

    Returns ``{customer_id: (RequiredEvidenceResult, assessment)}``. The assessment carries the checks that ran,
    the agent's rationale, and the transcript the caller persists the screens and ownership from. The
    confidence figure is measured by the caller AFTER those writes land, since it is derived from what the
    evidence established.
    """
    from concurrent.futures import ThreadPoolExecutor

    from databricks_langchain import ChatDatabricks
    from langchain_core.rate_limiters import InMemoryRateLimiter

    from kyc.core.schemas import RequiredEvidenceResult

    _ensure_evidence_tools()
    traced = _setup_batch_tracing()
    endpoint = reviewing_endpoint()
    # A cohort is many concurrent reviews each making a dozen-plus calls, so the endpoint WILL throttle.
    # A 429 is transient — the review has lost nothing and can simply ask again — so it must not become an
    # escalation: a customer handed to a human because the endpoint was busy is a false escalation that
    # tells a reviewer nothing. Retry it, and pace requests across the pool so it happens less. Genuine
    # failures still propagate and still fail closed.
    llm = ChatDatabricks(endpoint=endpoint, max_retries=_MAX_ENDPOINT_RETRIES,
                         rate_limiter=InMemoryRateLimiter(
                             requests_per_second=_REQUESTS_PER_SECOND,
                             check_every_n_seconds=0.1,
                             max_bucket_size=max_workers))
    graph = build_batch_cdd_graph(llm).compile()

    def _one(f: dict):
        customer_id = f["customer_id"]
        # Unique per review: a session identifies ONE run of ONE case, so re-running the batch never
        # merges into an earlier session. customer_id rides as a trace tag instead.
        session_id = f"{trigger_type}:{customer_id}:{uuid.uuid4().hex[:12]}"
        try:
            with _reviewed_case(session_id=session_id, customer_id=customer_id,
                                trigger_type=trigger_type, traced=traced):
                final = graph.invoke({
                    "messages": [HumanMessage(content=_file_brief(f, trigger_type=trigger_type))],
                    "session_id": session_id,
                    "customer_id": customer_id,
                    "segment": f.get("segment"),
                    "client_name": f.get("display_name") or "",
                    # carried so a later resume can record a verdict — a headless session has no chat row
                    "customer_type": f.get("customer_type") or "individual",
                    "turns": 0,
                })
            messages = final.get("messages") or []
            analyst = final.get("analyst_findings") or {}
            # Which mandatory requirements the review actually established — read from its own tool
            # results, not judged from its prose. The one exception is the wealth lane's source-of-wealth
            # depth, which has no result to read and rides in from the assessment.
            all_present, missing = check_required_evidence(
                messages, segment=f.get("segment") or "retail_sme",
                customer_type=f.get("customer_type") or "individual",
                wealth_narrative_sufficient=wealth_depth_from_messages(messages))
            compliance = RequiredEvidenceResult(all_present=all_present, missing=missing)
            # The evidence check itself always runs: it is arithmetic over results already in hand, so
            # unlike a model call it cannot be unavailable. `fallback_used` covers the case that can —
            # the review not running at all.
            gate_evaluated = True
            verdict = {"checks": [{"requirement": r, "status": "unmet"} for r in missing]}
            if compliance.all_present and not final.get("conversation_complete"):
                # The gate passed but the agent never stated its findings — it ran out of turns mid-work.
                # Its own conclusion is missing, so the case is not finished: escalate rather than treat
                # an interrupted review as a clean one.
                logger.error("%s exhausted its turns without stating findings — FAILING CLOSED",
                             customer_id)
                compliance = RequiredEvidenceResult(
                    all_present=False,
                    missing=["the review did not conclude within its step budget — "
                             "escalated for a human to finish"])
                # An interrupted review reached no conclusion, so there is nothing for the gate to let
                # stand. Dropping it keeps a half-formed recommendation out of the audit row.
                analyst = {k: v for k, v in analyst.items() if k != "recommendation"}
            assessment = _assessment(customer_id, analyst=analyst, messages=messages, verdict=verdict,
                                     gate_evaluated=gate_evaluated, compliance=compliance,
                                     iterations=final.get("turns", 0),
                                     session_id=session_id if traced else None, model_name=endpoint)
            return customer_id, (compliance, assessment)
        except Exception as exc:
            # The review could not be performed, so the case escalates unreviewed. Name the failure in the
            # reason: "the endpoint was throttled" and "the customer's file is problematic" both escalate,
            # but a reviewer handed the first one learns nothing, and an operator reading a run of them
            # needs to see infrastructure rather than 40 suspicious customers.
            logger.error("CDD agent FAILED CLOSED for %s: %s", customer_id, exc, exc_info=True)
            reason = (f"the review could not be performed — {type(exc).__name__} while calling the model "
                      f"endpoint; escalated for a human because nothing was established, NOT because of "
                      f"anything in the customer's file")
            compliance = RequiredEvidenceResult(all_present=False, missing=[reason])
            return customer_id, (compliance, _assessment(
                customer_id, analyst={}, messages=[], verdict=None, gate_evaluated=False,
                compliance=compliance, iterations=0, session_id=session_id if traced else None,
                model_name=endpoint))

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        results = dict(pool.map(_one, roster))

    # A cohort where most reviews could not run is an infrastructure failure wearing the costume of a
    # cautious result: every case escalates with a stated reason, so nothing is silently wrong, and the run
    # reports SUCCESS. Say it loudly instead — the escalations are not findings.
    unreviewed = [cid for cid, (_c, a) in results.items() if a["fallback_used"]]
    if unreviewed:
        logger.error("%d of %d reviews COULD NOT RUN (%s...) — those cases escalated without evidence; "
                     "this is an infrastructure failure, not a diligence finding",
                     len(unreviewed), len(results), ", ".join(unreviewed[:5]))
    return results


def _assessment(customer_id: str, *, analyst: dict, messages: list, verdict: dict | None,
                gate_evaluated: bool, compliance, iterations: int, session_id: str | None,
                model_name: str) -> dict:
    """The audit record of one review: what ran, what the agent concluded, and the transcript.

    ``messages`` rides along because the caller reconstructs the screens and the resolved ownership from
    it — the tool results ARE the evidence, exactly as they are on the live path.

    ``model_name`` is the endpoint this review actually ran on, recorded here because this is where it is
    known. A writer resolving it from the environment afterwards would state what THAT process is configured
    for, which is the same answer only while nobody reconfigures anything in between.
    """
    return {
        "customer_id": customer_id,
        "model_name": model_name,
        "gate_evaluated": gate_evaluated,
        "checks": (verdict or {}).get("checks") or [],
        # the tier the agent scored with its OWN findings, which is what the decision depth follows
        "risk_tier": extract_risk_tier(messages),
        "fallback_used": not gate_evaluated,
        "fallback_reason": None if gate_evaluated else compliance.missing[0],
        "iterations": iterations,
        # What the review itself concluded. The gate checks it and may refuse an unsupported onboard; on a
        # straight-through case this is the decision that stands. None when the review could not run —
        # nothing was concluded, so there is nothing for the gate to let stand (fail-closed).
        "recommendation": analyst.get("recommendation"),
        "sufficiency": analyst.get("sufficiency"),
        "requested_tools": _tools_called(messages),
        "evidence_gaps": [str(g) for g in (analyst.get("evidence_gaps") or []) if str(g).strip()],
        "plan_rationale": str(analyst.get("rationale") or "").strip(),
        "nba_recommendation": str(analyst.get("escalation_note") or "").strip(),
        "mlflow_session_id": session_id,
        "messages": messages,
    }
