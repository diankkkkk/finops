"""The human review path, as steps inside the agent's own graph — shared by both CDD graphs.

The PRD models human review as part of the journey rather than as something that happens after it
(``docs/diagrams/04_kyc_module_detail.mmd``, HUMAN REVIEW PATH): a case pack carrying an AI-written
narrative is assembled, the reviewer reads it alongside the trace, and their decision either ends the case
or **sends it back to the agent for more diligence**. That last branch is why this lives in the graph at
all. A decision that only ever ended the case could be recorded as a row and traced as a span; one that can
reopen the review is a resumed workflow, and only a suspended graph can be resumed.

Three nodes, in order:

* :func:`make_assemble_case_pack` — the agent writes the reviewer's briefing from its own transcript. The
  narrative is a READING AID, never evidence: every fact a decision rests on is read from the governed
  tables by :mod:`kyc.review_queue`, and the reviewer screen leads with the gate's own block reason. If the
  model cannot produce a narrative the review still happens, with an explicit marker saying so.
* :func:`human_review` — suspends the graph (LangGraph ``interrupt``) until a person decides. The pause is
  free: the state is checkpointed, so a case can wait days and survive an app restart.
* :func:`make_apply_human_decision` — reads what was submitted and routes on it. It holds NO authority over
  the outcome; :mod:`kyc.core.disposition` decides what a disposition means and the governed writer has
  already recorded it.

Because both graphs import these, a live walk-in and a batch-reviewed customer pause, present and resume
identically — the property that makes the Agent Ledger's story the same shape whichever path produced it.
"""
from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END
from langgraph.types import interrupt

from kyc.agent.state import ConvCddState

logger = logging.getLogger(__name__)

# How many times a case may be sent back to the agent for more evidence before the graph stops looping.
# Bounded because the loop is reviewer-driven and a compliance path must terminate: two rounds is enough for
# "you missed the ownership chain, go and resolve it" and its answer, and a third request is a sign the file
# genuinely cannot be settled by more automated diligence — which is itself a finding for the reviewer rather
# than a reason to run the agent again.
MAX_REVIEW_ROUNDS = 2

# What the reviewer is asked to conclude. The same vocabulary the governed disposition uses
# (kyc.core.disposition), so a decision recorded in Unity Catalog and the same decision handed to the graph
# cannot mean two different things.
_CONCLUDING = ("concur", "override", "senior_approval")

_RE_REVIEW_BRIEF = """\
THE CONVERSATION IS OVER. The applicant was told their application had been referred for review and they
left — that was days ago, as far as you should assume. Nobody is reading what you write now except the
compliance reviewer who asked for this work.

So for the rest of this case:
  - Do NOT use `<say>` tags, and do not address the applicant. There is nobody on the line, and anything
    written to them is discarded.
  - Do NOT ask the applicant for anything. You cannot obtain a new document, a clarification, or a
    correction — if something can only be settled by asking them, that IS your finding: say plainly that it
    needs the applicant to be contacted, and let the reviewer arrange it.
  - Write for the reviewer: plain, direct, naming tools and findings. The customer-facing rules about
    keeping screening invisible do not apply — the reviewer is entitled to all of it.
  - Work only with the tools you have. Re-run what the reviewer named, follow it where it leads, and then
    state what you established and what remains open.
  - Say which work is NEW. Separate what you ran on THIS pass from what was already on the file, and never
    restate an earlier check as though you had just performed it. A reviewer asked for more diligence and is
    entitled to know exactly how much of it happened — "already screened on the first pass, nothing has
    changed" is a perfectly good answer where re-running was unnecessary or impossible. Presenting old work
    as new answers their request without doing it.

Close as you did before, with the `<decision>` block. Your recommendation may well be the same one as last
time — a pass that could not resolve the gap should say so rather than manufacturing a different verdict."""

_NARRATIVE_PROMPT = """\
You are briefing a compliance reviewer who has NOT seen this case. Write the short narrative that opens
their case pack.

They will read the underlying facts themselves — every screen, the risk decomposition, the documents, the
ownership chain — from the record. Your job is to tell them the STORY those facts add up to, so they know
what they are looking at before they start.

Write 4-8 sentences of plain prose, no headings and no bullet lists, covering:
  - who the customer is and what they are applying for;
  - what your checks established, naming the specific findings;
  - what is UNRESOLVED, and why it needs a person rather than another check;
  - what you would want the reviewer to look at first.

Rules:
  - State only what your own checks established. If something was not established, say that plainly — never
    fill a gap with a likely-sounding fact, because the reviewer will act on this.
  - "No records found" is a POSITIVE finding: it means the customer is clean on that check.
  - Do not state a verdict as though it were settled. The reviewer decides; you are handing them the file.
  - No customer-facing wording. This is an internal briefing.
"""


def make_assemble_case_pack(llm):
    """Build the node that writes the reviewer's briefing (PRD: ``assemble_case_pack``).

    An agent step rather than an app-side read, for two reasons. It belongs to the JOURNEY: the Agent Ledger
    should show the pack being assembled between the escalation and the human's decision, because that is
    the order in which it happened. And it is the agent's own work — it summarises the review the agent just
    performed, from the transcript, which no other component has.

    Degrades LOUDLY rather than failing: a case with no narrative is still fully reviewable, since the facts
    come from the governed tables and the screen leads with the gate's block reason. A case that never
    reached a reviewer because a summary could not be written would be a far worse outcome, so the failure
    is recorded in the narrative itself — where the reviewer sees it — and logged at ERROR.
    """
    def assemble_case_pack(state: ConvCddState) -> dict:
        messages = list(state.get("messages") or [])
        if not messages:
            logger.error("no transcript to brief the reviewer from for %s — the case pack will carry no "
                         "narrative", state.get("customer_id"))
            return {"case_narrative": "",
                    "case_narrative_status": "unavailable: the review left no transcript to summarise"}
        try:
            result = llm.invoke([SystemMessage(content=_NARRATIVE_PROMPT)] + messages + [
                HumanMessage(content=_briefing_request(state))])
            text = _plain_text(getattr(result, "content", "")).strip()
            if not text:
                raise ValueError("the model returned an empty briefing")
            return {"case_narrative": text, "case_narrative_status": "generated",
                    # The tool calls THIS pass made, counted from the transcript rather than described by the
                    # model. A re-review's briefing claimed it had re-screened six beneficial owners when the
                    # pass had called two tools, so the reviewer's request read as answered by a restatement
                    # of the first pass. Recorded beside the prose so the claim can be checked against it.
                    "case_pack_tool_calls": _tool_calls_made(messages)}
        except Exception as exc:
            # Named in the narrative field, not left blank: a reviewer seeing an empty summary cannot tell
            # whether the case was unremarkable or the summary failed, and those call for opposite reactions.
            logger.error("could not write the case-pack narrative for %s (%s) — the case is still reviewable "
                         "from the governed record: %s", state.get("customer_id"), type(exc).__name__, exc,
                         exc_info=True)
            return {"case_narrative": "",
                    "case_narrative_status": f"unavailable: {type(exc).__name__} while writing the briefing"}

    return assemble_case_pack


def human_review(state: ConvCddState) -> dict:
    """Suspend the graph until a person decides this case (LangGraph ``interrupt``).

    Reached only for a verdict the compliance gate will not let stand. The pause costs nothing: LangGraph
    checkpoints the state, so a case can wait hours or days and survives an app restart — a reviewer resumes
    it with ``Command(resume={...})``.

    WHY a graph step, when the decision is also written to ``gold.cdd_dispositions``: MLflow traces the
    RESUMED run under the same ``thread_id``, so the human's judgement and everything the agent does
    afterwards land in the same session as the work before it, and the Agent Ledger shows one continuous
    journey. A disposition row alone leaves the ledger's story ending at "escalated to a human", which is the
    part an auditor most wants to follow.

    This node has NO authority over the outcome. It records what the reviewer submitted; the governed writer
    has already applied :mod:`kyc.core.disposition`, which refuses an override that names no verdict and
    refuses to lift a statutory prohibition at all. The prior art this pattern comes from turned
    ``approved=False`` into ``reject`` by default — an unstated intention deciding a customer's outcome.
    """
    reasons = list(state.get("human_review_reasons") or [])
    payload = {
        "cdd_id": state.get("cdd_id"),
        "customer_id": state.get("customer_id"),
        "client_name": state.get("client_name"),
        "segment": state.get("segment"),
        # what the agent concluded and how sure it was — the reviewer is judging THIS, so it is stated rather
        # than left for them to reconstruct
        "agent_recommendation": state.get("recommendation"),
        "confidence_score": state.get("confidence_score"),
        "risk_rating": state.get("risk_rating"),
        "evidence_summary": state.get("evidence_summary"),
        # the briefing the agent just wrote, and whether writing it succeeded — carried together so a reader
        # can never mistake a failed summary for an unremarkable case
        "case_narrative": state.get("case_narrative"),
        "case_narrative_status": state.get("case_narrative_status"),
        # the gate's own reasons, carried rather than re-derived: one authority for why a human is needed
        "review_reasons": reasons,
        "review_question": ("The compliance gate will not let this conclusion stand: " + "; ".join(reasons))
                           if reasons else "This lane requires a human decision on every case.",
        # which round this is, so a reviewer picking up a case that has already been sent back once knows it
        "review_round": int(state.get("review_rounds") or 0) + 1,
    }
    decision = interrupt(payload)

    # Recorded as submitted, including a shape this node does not understand — the router refuses what it
    # cannot act on, and refusing loudly there beats normalising here into something that looks decidable.
    return {"human_decision": decision if isinstance(decision, dict) else {"raw": decision},
            "awaiting_human_review": False,
            "review_rounds": int(state.get("review_rounds") or 0) + 1}


def _requested_information(decision: dict) -> str:
    """What the reviewer asked the agent to go and establish, as the agent will be told it.

    Read from the rationale, which the governed writer requires on every disposition — so a request for
    information always carries its ask, and there is no second field that could be left empty.
    """
    return str(decision.get("rationale") or "").strip()


def make_apply_human_decision(llm=None):
    """Build the node that acts on what the reviewer submitted, after the graph resumes.

    Only two things happen here, and neither is a judgement. A CONCLUDING disposition ends the run: the
    verdict that stands is already in ``gold.cdd_records`` and ``gold.cdd_dispositions``, and this node's
    contribution is that the trace shows the case ending WITH the human's decision rather than at the
    escalation. A REQUEST FOR INFORMATION turns the reviewer's rationale into an instruction and hands the
    case back to the analyst for another pass — the branch the PRD calls "Request More Info".

    A reroute is neither: the case has moved to a different person and is still owed a decision, so the run
    ends here and the next reviewer resumes from a fresh pause when they act.
    """
    def apply_human_decision(state: ConvCddState) -> dict:
        decision = dict(state.get("human_decision") or {})
        outcome = str(decision.get("outcome") or "").strip()
        reviewer = str(decision.get("reviewer") or "unknown").strip()

        if outcome == "request_info":
            ask = _requested_information(decision)
            rounds = int(state.get("review_rounds") or 0)
            if rounds >= MAX_REVIEW_ROUNDS:
                # Refused rather than looped: the reviewer's request is already recorded as a governed
                # disposition, so nothing is lost — what stops is the agent running again, which after this
                # many rounds is not what the file needs.
                logger.error("%s has been sent back for more evidence %d times — not re-running the review; "
                             "the case stays with the reviewer", state.get("cdd_id"), rounds)
                return {"messages": [HumanMessage(content=(
                    f"A reviewer has asked for more evidence again ({ask}), but this case has already been "
                    f"re-reviewed {rounds} times. No further automated diligence will be attempted — the "
                    f"remaining gaps need to be resolved by a person."))],
                    "conversation_complete": True}
            logger.info("%s sent back to the agent for more evidence by %s (round %d)",
                        state.get("cdd_id"), reviewer, rounds)
            # Reopened deliberately: the previous pass concluded, and the flags that closed it have to be
            # cleared or the analyst would run once and fall straight back out through the same closing edge.
            return {"messages": [SystemMessage(content=_RE_REVIEW_BRIEF),
                                 HumanMessage(content=(
                "A compliance reviewer has read your review and asked for more evidence before they will "
                f"decide. What they want established:\n\n{ask}\n\n"
                "Run the checks that would settle it, then state your findings again. If a check cannot "
                "settle it — because no tool you have would answer the question — say so plainly rather "
                "than repeating your previous conclusion."))],
                "conversation_complete": False,
                "analyst_findings": {},
                "awaiting_human_review": False}

        logger.info("%s concluded by %s: %s", state.get("cdd_id"), reviewer, outcome or "unknown outcome")
        # The human's judgement, stated in the transcript so the trace carries it as the closing act of the
        # journey rather than only in a table beside it.
        return {"messages": [HumanMessage(content=(
            f"A compliance reviewer ({reviewer}) has disposed of this case: {outcome or 'unknown outcome'}. "
            f"Their reasoning: {_requested_information(decision) or 'none recorded'}. "
            f"The verdict that stands is "
            f"{decision.get('verdict') or decision.get('human_decision') or 'unchanged'}."))],
            "conversation_complete": True}

    return apply_human_decision


def route_after_human_decision(state: ConvCddState) -> str:
    """Whether the resumed graph goes back to work or ends.

    Reads the reviewer's OUTCOME, which is the one thing on this state a person authored. Everything a
    request for information implies — clearing the closing flags, telling the analyst what to establish — has
    already been applied by the node above; this only chooses the edge.

    Anything that is not an explicit, in-vocabulary request for more diligence ends the run. That direction
    is deliberate: an unrecognised outcome must not re-run the review, because a submission the graph does
    not understand is a reason to stop and let a person look, not to spend another round of model calls on it.

    WHAT HAPPENS AFTER a re-review pass: the graph ends again at ``conclude``, and the CALLER gates the fresh
    findings and writes a new verdict, exactly as it does for a first review. It has to be that way round —
    the gate is the authority on whether a case needs a person, and it reads the governed record rather than
    the graph's state, so the second pause belongs to the second verdict. The re-review still traces inside
    this session, which is the point: one thread holds the whole story.
    """
    decision = dict(state.get("human_decision") or {})
    if str(decision.get("outcome") or "").strip() != "request_info":
        return END
    # The same ceiling the node applies, so the refusal it recorded is not contradicted by the edge taken.
    if int(state.get("review_rounds") or 0) >= MAX_REVIEW_ROUNDS:
        return END
    return "analyst"


def _tool_calls_made(messages: list) -> list[str]:
    """The tool calls in this transcript, as ``"tool(subject)"`` in the order they were made.

    Counted from the transcript, because what a pass DID is a fact and what a briefing says about it is a
    claim. A re-review's briefing stated that six beneficial owners had been individually re-screened on a
    pass that made two calls — the reviewer's request for more diligence read as answered, by a restatement
    of the first pass's work. Recording the calls lets the claim be checked rather than trusted.

    The subject travels with the call because a screening tool is performed once per party, so "sanctions
    check ran" and "sanctions check ran on Sofia Costa" are different facts, and only the second answers a
    reviewer who asked about a specific owner.
    """
    from kyc.core.required_evidence import tool_argument_calls

    out = []
    for name, args in tool_argument_calls(messages):
        subject = next((str(args[k]) for k in ("search_name", "search_country", "customer_id", "country_code")
                        if args.get(k)), "")
        out.append(f"{name}({subject})" if subject else name)
    return out


def _briefing_request(state: ConvCddState) -> str:
    """The instruction that closes the briefing prompt, naming what THIS pass actually ran.

    A re-review is judged on the work it added, so its briefing is asked for against the calls it made rather
    than against its own recollection — which is where a pass that re-screened nothing came to claim it had
    re-screened everybody. A first pass has nothing to separate, so it is simply asked for the briefing.
    """
    if not state.get("review_rounds"):
        return "Write the reviewer's briefing for this case now."
    calls = _tool_calls_made(state.get("messages") or [])
    ran = "; ".join(calls) or "no tools at all"
    return (f"Write the reviewer's briefing for this case now. This is re-review round "
            f"{state['review_rounds']}: the reviewer sent the case back and is judging what THIS pass added. "
            f"The whole transcript ran: {ran}. Be exact about which of that work belongs to this pass and "
            f"which was already on the file — and if this pass could not add to what was there, say so "
            f"plainly rather than restating the earlier findings as new ones.")


def _plain_text(content) -> str:
    """Plain text from a model message, dropping extended-thinking blocks.

    Sonnet/Opus return content as a block list and ChatDatabricks may serialise it; a briefing assembled
    without this would open with the model's reasoning about how to write a briefing.
    """
    if isinstance(content, list):
        parts = []
        for b in content:
            if isinstance(b, dict) and b.get("type") not in ("reasoning", "thinking", "redacted_thinking"):
                t = b.get("text") or (b.get("content") if isinstance(b.get("content"), str) else "")
                if t:
                    parts.append(t)
        return " ".join(parts)
    return "" if content is None else str(content)
