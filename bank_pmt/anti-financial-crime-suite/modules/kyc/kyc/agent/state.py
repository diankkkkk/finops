"""CDD state — the channels a review carries, live or headless.

A single ReAct-style agent interleaves CDD tool calls with its work, so the state is small: the message
history (the real record of what happened — tool calls and results live here, not in structured
channels), the session/segment identifiers that select the lane, and the closing outcome. There is no
pipeline/guardrail bookkeeping — sign-off is modeled in ``cdd_records``, not a separate pipeline.

Shared by both graphs. The live conversational graph (``chat_graph.py``) parses its outcome from the agent's
``<decision>`` block; the headless graph (``headless_graph.py``) records ``analyst_findings`` on a fixed form
and leaves the gate to ``kyc.core.gate.apply_gate``. Each reads the channels it uses.
"""
from __future__ import annotations

from typing import Annotated, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages


class ConvCddState(TypedDict, total=False):
    """State flowing through a CDD graph."""

    # Message history — the source of truth; ``add_messages`` merges each turn's new messages.
    messages: Annotated[list[BaseMessage], add_messages]

    session_id: str
    conversation_complete: bool

    # Who the customer is — set once from the intake request (live) or the cohort roster (headless).
    segment: str          # retail_sme | wealth | corporate — selects the lane overlay
    customer_id: str      # the afc customer_id under review (for the risk-tier read + persist)
    client_name: str      # the person's / company's name (surfaced to the UI, passed to screening tools)
    # individual | legal_entity — whether the beneficial-ownership obligations apply at all (AMLR Arts. 51-68).
    # On the state because a HEADLESS review has no chat session to read it back from, and it must never be
    # inferred from whether an ownership block happened to be emitted: a company whose block was absent would
    # be recorded as a private individual and the ownership requirements would not run for it.
    customer_type: str

    # The closing decision, parsed from the agent's <decision> block (the live path's KYC verdict).
    recommendation: str | None      # onboard | escalate | reject
    confidence_score: float
    risk_rating: str | None         # the Risk Engine tier the agent read (low|medium|substantial|high)
    evidence_summary: str | None

    # Headless review bookkeeping: the model-turn count against the step ceiling, the closing findings on
    # their fixed form, and whether each mandatory stage has already been demanded once (demanded from the
    # transcript, so a review cannot reason its way past the screening floor or the compliance gate).
    turns: int
    analyst_findings: dict
    floor_reminded: bool
    gate_reminded: bool

    # ── human review, as a step INSIDE the graph ────────────────────────────────────────────────
    # A case the compliance gate will not let stand suspends the graph at the ``human_review`` node
    # (LangGraph ``interrupt``) and resumes when a reviewer decides. Modelling it as a graph step rather
    # than only as a row in gold.cdd_dispositions is what puts the human's judgement in the SAME MLflow
    # session as the agent's work: the resumed run traces under the original thread_id, so the Agent Ledger
    # shows one continuous journey — the agent's steps, the escalation, the person's decision — instead of a
    # story that stops at "escalated to a human".
    #
    # ``human_decision`` is what the reviewer SUBMITTED. The graph never derives an outcome from it: the
    # verdict that stands is resolved by kyc.core.disposition, which refuses an override that states no
    # verdict and refuses to lift a statutory prohibition at all.
    awaiting_human_review: bool
    human_review_reasons: list[str]     # the gate's own reasons, so the review pack is not re-derived
    human_decision: dict                # {outcome, reviewer, rationale, human_decision?} as submitted
    cdd_id: str                         # the governed verdict this review is about

    # The briefing the agent writes for the reviewer before the pause (PRD ``assemble_case_pack``), and
    # whether writing it succeeded. The status is carried BESIDE the text rather than inferred from an empty
    # string: a reviewer seeing no summary cannot otherwise tell an unremarkable case from a failed one, and
    # those call for opposite reactions. The narrative is a reading aid — the facts a decision rests on are
    # always read from the governed tables.
    case_narrative: str
    case_narrative_status: str
    # The tool calls the PASS that wrote the briefing actually made, counted from the transcript. A re-review
    # can only be judged against what it did, and prose is not that: a briefing claimed six beneficial owners
    # had been re-screened on a pass that made two calls, so the reviewer's request read as answered by a
    # restatement of the first pass. Carried beside the narrative so the claim is checkable.
    case_pack_tool_calls: list[str]

    # How many times a reviewer has sent this case back to the agent for more evidence. Bounded
    # (``review.MAX_REVIEW_ROUNDS``): the loop is reviewer-driven, and a compliance path must terminate.
    review_rounds: int
