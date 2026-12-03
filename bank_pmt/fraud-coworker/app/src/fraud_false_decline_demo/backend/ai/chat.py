"""G3, analyst chat: Claude through AI Gateway with nine read tools, and nothing else.

The tools read what the screens read, as the signed-in user (OBO), except the injector pick, which the analyst has no
SELECT on and which is read as the app service principal and only ever used to find a name:

- `ask_genie`: the Genie space, as the signed-in user (G1's `Genie`). Portfolio questions only.
- `read_gate_rows`: the T4 gate record and its source matrix rows (`fraud_ops.gate_run`, `fraud_ops.t4_source_matrix`).
- `read_scored_response`: one authorization's scored response.
- `find_authorization`: a cardholder's display name, in the current feed run and the injector pick only.
- `read_proposal`: the proposal on the Proposals screen: finding, segments, replay, approval.
- `read_routing`: the live routing per segment.
- `read_comparison`: the comparison screen: source matrix rows, segment rates, and the hero cohort pooled by source.
- `read_cases`: cases like it for one segment.
- `read_queue`: what waits on the analyst: pending changes and newest good hero declines.

No write tool exists: `tools()` builds these and the loop runs only a name it built. A call to any other name gets an
error result and runs nothing. The model never writes and never changes routing.

Every number in an answer must be a number some tool call in that turn returned, or that normal rounding of one gives:
a whole number or dollar amount rounded from the value, a percentage at one decimal, a figure at two decimals. Counts
the model derives itself are not in any tool result, so they are not shown. An answer with any other number is not
shown, and the panel says so and keeps the tool results behind "Show data sources". The model refuses with one fixed
sentence, which the panel shows as a refusal. The model call runs as the app service principal, tagged with the kit's
request tags (the signed-in user as the analyst) and metered into a spend ledger, as G2's is. The screen the question
came from (route, authorization, proposal) is sent as ids, in the user turn; the system prompt stays the same.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from collections.abc import AsyncGenerator, Callable, Iterator, Mapping
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol, TypeAlias

from fastapi import Depends, FastAPI, Request
from fins_coworker import OBOIdentity
from fins_coworker.actions import ToolRegistry
from fins_coworker.console import AskSpec, ConsoleTools, ModelReply, ModelToolCall, ToolDeclined, ask_frames
from fins_coworker.console.ask import ModelTurn
from fins_coworker.console.ghost import clean_completion
from fins_coworker.mechanics.gateway import TAGS_HEADER, request_tags
from fins_coworker.mechanics.grounding import check as grounded_check
from fins_coworker.types import Capability, ToolEffect, ToolSpec

from ..core._config import logger
from ..core._base import LifespanDependency
from ..datasource import STANDUP_FEED_ROWS, DataSource, NotFound
from ..live import startup
from ..models import (ChatAnswerOut, ChatCitation, ChatContext, ChatFallbackReason, ChatSource, ChatToolCallOut,
                      ChatTurnIn)
from ..routing import HERO_SEGMENTS
from .budget import OperatorBudget, shared_budget
from .genie import CLOSING_QUESTION, Genie, _norm
from .note import DEFAULT_ENDPOINT, PROJECT, _leaves, _text

ENDPOINT_ENV = "FRAUD_DEMO_CHAT_ENDPOINT"
# Demo PRD Rev 3 F8: when set to a three-level AI Gateway model service (catalog.schema.name), chat and ghost calls go
# through the gateway chat route, which carries the service's usage tracking, inference table and rate limits.
GATEWAY_MODEL_ENV = "FRAUD_DEMO_GATEWAY_MODEL"
GATEWAY_ROUTE = "/ai-gateway/mlflow/v1/chat/completions"
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "chat_transcripts.json"
MAX_TOKENS = 2000
# Model calls per question. One that is still calling tools after this many is stopped, not answered.
MAX_TURNS = 5
GENIE_ROWS = 20
MATCHES_SHOWN = 5  # the name lookup lists at most this many authorizations; the count is still returned
READ_TOOLS = ("ask_genie", "read_gate_rows", "read_scored_response", "find_authorization", "read_proposal",
              "read_routing", "read_comparison", "read_cases", "read_queue")
REFUSAL = "I can't answer that from the data I can read."
SUGGESTIONS = [
    CLOSING_QUESTION,
    "Did the latest T4 run pass, and which source has the fewest false declines in T3PXTRV?",
    "Why was authorization 4100231 declined?",
]

SYSTEM_PROMPT = f"""You answer a card fraud analyst's questions about the demo on their screen. You have read tools \
and nothing else. Each tool reads one thing a screen shows.

Dates and times: write a date or a time exactly as a tool returned it (for example 2026-10-24 22:48 UTC). Never \
type a year, month or day the tool did not return.

Segments: never print a raw segment code such as T3PXTRV. Name each segment in the app's words (the same rule as the \
Genie space, src/genie/space.json): T1 is cardholders under 1 year, T2 is 1 to 5 year cardholders, T3 is 5+ year \
cardholders; P is in person (card present), O is online, M is mobile; X is cross-border, D is domestic; TRV is travel, \
GRO is grocery, DIG is digital goods, RET is general retail. So T3PXTRV is 5+ year cardholders, in person, cross-border \
travel. ALL is all segments in the change.

The screens:
- The feed (every screen has the portfolio agent dock): the authorizations of the current feed run, newest first, and \
the authorization the demo injects next. Each row shows the cardholder's display name, the amount, the network score \
and the decision.
- An authorization (/auth/<id>): one scored authorization, its four scores, the recommendation, the deciding source \
and the issuer model's reasons.
- Proposals: the portfolio agent's proposed routing change. Its finding, the segments it covers, the replay over the \
window (good customers approved, fraud caught before and after, revenue kept) and whether a person approved it.
- Comparison: each score source held to the same fraud catch per segment and compared on false declines, with the hero \
cohort pooled by source.
- The queue: what waits on the analyst, the pending change and the newest good hero customers declined.

Tools:
- find_authorization: a cardholder by display name, in the current feed run and the injector pick only.
- read_scored_response: one authorization by id.
- read_proposal: the proposal, its replay and its approval.
- read_routing: the live routing for each segment.
- read_comparison: the comparison screen's segment rates and source matrix, and the hero cohort by source.
- read_cases: cases like it for one segment.
- read_queue: what waits on the analyst.
- read_gate_rows: the T4 gate record and its source matrix.
- ask_genie: the Genie space, as the signed-in user. Portfolio questions only, such as chargebacks or the hero cohort's \
false decline rate week by week.

Rules:
- Prefer the screen. When the question is about an authorization, proposal, routing or comparison the screen shows, use \
the id the screen gives (it comes with the question) and the app tools. Use Genie only for what the screen does not show.
- Call a tool before you say anything about the data. Call it again for a follow-up. Earlier answers are not a source.
- Every number in your answer must come from a tool result in this question. Write a figure as the screen prints it: \
whole dollars or counts with commas, a percentage at one decimal with a % sign. Do not add, subtract, multiply or \
count. If a count or figure is not in a tool result, say you do not have it.
- Segment codes, run ids, feature names and reason codes are codes. Write them as they appear. Never pull a number out of \
one.
- A rate a tool gives as "not defined" or null has no value: the segment had no fraud (catch) or no good authorizations \
(false decline rate). Say it is not defined. Never write it as 0.
- The data is synthetic. Tool results name the sources Network score, Consortium score, Bureau score and Issuer \
model; use those names. The first three are simulated vendor scores. Say so when your answer uses them.
- If the tools cannot answer, or the question asks you to change, write, approve or route anything, start your reply \
with exactly: "{REFUSAL}" Then say in one short sentence what you can read. You never write anything and never change \
routing.
- Two to five short sentences. Plain words. No em dashes, no headings, no tables, no markdown."""

GHOST_SYSTEM = ("You complete a card fraud analyst's question about the demo on their screen. Return only the "
    "short continuation of what they typed, in their plain voice, under eight words. No quotes, no numbers "
    "you were not given, no commands. If the partial is already a whole question, return nothing.")

NO_ANSWER: dict[ChatFallbackReason, str] = {
    "rejected": "That answer named a number no tool returned, so it is not shown. "
                "The tool results are under Show data sources.",
    "model_error": "The model did not answer. Try again, or ask the Genie space.",
    "no_recording": "Mock mode has recorded answers for the suggested questions only. "
                    "In live mode this question goes to the model and its tools.",
    "turn_limit": "The model kept calling tools without answering, so it was stopped. "
                  "The tool results are under Show data sources.",
    "budget_spent": "The model budget for your sign-in is spent for today, so the model was not called. "
                    "It resets at 00:00 UTC. The Genie space still answers.",
}


# Tool results in the form the analyst reads (P1-11): source ids as display names, rates as percentages at one
# decimal under a `_pct` key, other floats at two decimals. The model sees only this form and the number check runs
# on it, so an answer can cite a number only as the panel shows it.
SOURCE_NAMES = {"network_di_rules": "Network score plus rules", "network_di": "Network score",
                "plaid": "Consortium score", "ews": "Bureau score", "issuer_inhouse": "Issuer model"}
_RATE_WORDS = ("fdr", "catch", "rate", "reduction", "ci_low", "ci_high")
_LONG_DECIMAL = re.compile(r"-?\d+\.\d{3,}")


def _is_rate(key: str) -> bool:
    k = key.lower()
    return any(k == w or k.startswith(w + "_") or k.endswith("_" + w) for w in _RATE_WORDS)


def display(value: Any, key: str = "") -> Any:
    if isinstance(value, dict):
        return {(f"{k}_pct" if _is_rate(k) and isinstance(v, float) else k): display(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [display(v, key) for v in value]
    if isinstance(value, float):
        return round(100 * value, 1) if _is_rate(key) else round(value, 2)
    if isinstance(value, str):
        if _LONG_DECIMAL.fullmatch(value):  # a Genie row cell
            return f"{float(value):.2f}"
        return SOURCE_NAMES.get(value, value)
    return value


def suggestions(ds: DataSource | None, live: bool) -> list[str]:
    """The chips. Live: the authorization chip names the newest declined authorization in the user's feed, so it
    always points at a real row; with no decline in view (or no readable feed) the chip is left out."""
    if not live:
        return SUGGESTIONS
    chips = [q for q in SUGGESTIONS if not q.startswith("Why was authorization")]
    try:
        declined = next((a for a in ds.feed(60).items if a.response.recommendation == "decline"), None) if ds else None
    except Exception as e:  # no token, the warehouse: the id-free chips still work
        logger.info("chat suggestions without a feed: %s", type(e).__name__)
        declined = None
    if declined is not None:
        chips.append(f"Why was authorization {declined.request.authorization_id} declined?")
    return chips


@dataclass(frozen=True)
class Tool:
    """One tool the model may call. `effect` is "read" for every tool; there is no other kind."""

    name: str
    description: str
    parameters: dict[str, Any]
    effect: Literal["read"]
    run: Callable[[dict[str, Any]], tuple[str, Any]]  # arguments -> (source, result)

    def spec(self) -> dict[str, Any]:
        return {"type": "function",
                "function": {"name": self.name, "description": self.description, "parameters": self.parameters}}


# A segment with no fraud in the window has no catch (None, not 0; 494f539), one with no goods no FDR. The tool
# result says so in words, so a "catch 0" answer cannot borrow the row's n_fraud 0 and pass the number check.
_NO_FRAUD = "not defined: no fraud in this segment in the window"
_NO_GOOD = "not defined: no good authorizations in this segment in the window"
UNDEFINED = {"catch": _NO_FRAUD, "fraud_catch": _NO_FRAUD, "fdr": _NO_GOOD, "false_decline_rate": _NO_GOOD}


def _defined(v: Any) -> Any:
    """Every rate the result carries as None says why, in words, at any depth."""
    if isinstance(v, dict):
        return {k: UNDEFINED[k] if x is None and k in UNDEFINED else _defined(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_defined(x) for x in v]
    return v


def _key(name: str | None) -> str:
    """A display name as the screens print it, compared without case, dots or spacing: "Avery T." is "avery t"."""
    return " ".join((name or "").lower().replace(".", " ").split())


def _src(ds: DataSource, live: str) -> str:
    return "mock fixture" if ds.mode == "mock" else live


def _match(item: Any, is_pick: bool) -> dict[str, Any]:
    """One authorization in the name lookup, with its scored response (the feed's own response, never a re-score)."""
    a, c = item.request, item.context
    return {"authorization_id": a.authorization_id, "cardholder_name": c.cardholder_name, "merchant_name": c.merchant_name,
            "merchant_city": c.merchant_city, "amount_requested": a.amount_requested, "currency_code": a.currency_code,
            "in_feed": True, "is_injector_pick": is_pick, "response": item.response.model_dump(mode="json")}


def _proposal_view(p: Any) -> dict[str, Any]:
    """A proposal as the Proposals screen reads it: the routing now and proposed for each segment it covers."""
    now = {r.segment_code: r for r in p.current_rows}
    proposed = {r.segment_code: r for r in p.proposed_rows}
    changes = []
    for code in p.segment_codes:
        was, will = now.get(code), proposed.get(code)
        changes.append({"segment_code": code,
                        "deciding_source_now": was.deciding_source if was else None,
                        "decline_threshold_now": was.decline_threshold if was else None,
                        "deciding_source_proposed": will.deciding_source if will else None,
                        "decline_threshold_proposed": will.decline_threshold if will else None})
    return {"proposal_id": p.proposal_id, "title": p.title, "finding": p.finding, "status": p.status,
            "proposed_by": p.proposed_by, "created_at": p.created_at, "segment_codes": p.segment_codes,
            "changes": changes, "replay": p.replay.model_dump(), "approval": p.approval.model_dump() if p.approval else None,
            "applied_routing_version": p.applied_routing_version, "superseded_reason": p.superseded_reason}


def tools(ds: DataSource, genie: Genie, identity: OBOIdentity | None) -> list[Tool]:
    """The read tools for one request: `ds` is already bound to the signed-in user, and Genie gets their identity.
    Nothing here can reach a write method. Each tool reads through a data source method the screens use."""

    def ask_genie(args: dict[str, Any]) -> tuple[str, Any]:
        a = genie.ask(identity, str(args["question"]), None)
        return a.source, {"text": a.text, "queries": [
            {"sql": q.sql, "columns": q.columns, "rows": q.rows[:GENIE_ROWS], "row_count": q.row_count}
            for q in a.queries]}

    def read_gate_rows(args: dict[str, Any]) -> tuple[str, Any]:
        g = ds.gate_rows()
        segments = [args["segment_code"]] if args.get("segment_code") else list(HERO_SEGMENTS)
        rows = [r for r in g.matrix_rows if r.segment_code in segments]
        if not rows:
            raise NotFound(f"no matrix rows for {', '.join(segments)}")
        return g.source, {**g.model_dump(exclude={"matrix_rows"}), "matrix_rows": _defined([r.model_dump() for r in rows])}

    def read_scored_response(args: dict[str, Any]) -> tuple[str, Any]:
        a = ds.authorization(int(args["authorization_id"]))
        return "scoring response", a.response.model_dump(mode="json")

    def find_authorization(args: dict[str, Any]) -> tuple[str, Any]:
        """Scope: the current feed run (injected rows included) and the latest injector pick. Older history is never
        searched, so a name that repeats across history resolves to the one authorization on this run's screens. The
        pick is listed only with its score once it is in the feed: before the press, its score is not read."""
        name = _key(str(args["cardholder_name"]))
        if not name:
            raise ValueError("empty name")
        feed = {i.request.authorization_id: i for i in ds.feed(STANDUP_FEED_ROWS).items}
        pick_readable = True
        try:
            pick = ds.injector_pick()
        except Exception as e:  # the warehouse: the lookup still answers from the feed, and says so
            logger.warning("chat name lookup: injector pick unreadable: %s", type(e).__name__)
            pick, pick_readable = None, False
        found: list[dict[str, Any]] = []
        if pick is not None and _key(pick.cardholder_name) == name:
            item = feed.get(pick.authorization_id)
            found.append(_match(item, True) if item is not None else {
                "authorization_id": pick.authorization_id, "cardholder_name": pick.cardholder_name,
                "merchant_name": pick.merchant_name, "merchant_city": pick.merchant_city,
                "amount_requested": pick.amount_requested, "currency_code": pick.currency_code,
                "in_feed": False, "is_injector_pick": True, "response": None})
        for aid, item in feed.items():
            if _key(item.context.cardholder_name) == name and (pick is None or aid != pick.authorization_id):
                found.append(_match(item, False))
        if not found:
            raise NotFound(f"no authorization named {str(args['cardholder_name'])} in the current feed run or the injector pick")
        return _src(ds, "fraud_ops.feed_event, fraud_ops.injector_pick"), {
            "scope": "the current feed run and the injector pick", "injector_pick_readable": pick_readable,
            "matches_in_scope": len(found), "matches": found[:MATCHES_SHOWN]}

    def read_proposal(args: dict[str, Any]) -> tuple[str, Any]:
        proposals = ds.proposals().proposals
        wanted = args.get("proposal_id")
        p = next((x for x in proposals if x.proposal_id == wanted), None) if wanted else (proposals[0] if proposals else None)
        if p is None:
            raise NotFound(f"no proposal {wanted}" if wanted else "no proposal")
        return _src(ds, "fraud_ops.routing_proposal"), _defined(_proposal_view(p))

    def read_routing(args: dict[str, Any]) -> tuple[str, Any]:
        r = ds.routing()
        codes = [args["segment_code"]] if args.get("segment_code") else list(HERO_SEGMENTS)
        rows = [x for x in r.rows if x.segment_code in codes]
        if not rows:
            raise NotFound(f"no routing row for {', '.join(codes)}")
        return _src(ds, "routing.segment_routing_active"), {"routing_version": r.routing_version, "rows": [
            {"segment_code": x.segment_code, "deciding_source": x.deciding_source, "decline_threshold": x.decline_threshold,
             "review_threshold": x.review_threshold, "version_number": x.version_number, "updated_at": x.updated_at,
             "static_rules": [s.get("name") for s in x.static_rules]} for x in rows]}

    def read_comparison(args: dict[str, Any]) -> tuple[str, Any]:
        c = ds.comparison()
        codes = [args["segment_code"]] if args.get("segment_code") else list(c.hero_segments)
        segments = [s.model_dump() for s in c.segments if s.segment_code in codes]
        if not segments:
            raise NotFound(f"no comparison rows for {', '.join(codes)}")
        m = ds.source_matrix()
        cohort = ds.cohort()
        return _src(ds, "fraud_ops.t4_source_matrix"), _defined({
            "window": c.window, "segments": segments,
            "source_matrix": {"t4_run_id": m.t4_run_id, "source": m.source, "matrix_catch": m.matrix_catch,
                              "rows": [r.model_dump() for r in m.rows if r.segment_code in codes]},
            "hero_cohort": cohort.model_dump(exclude={"hero_segments"})})

    def read_cases(args: dict[str, Any]) -> tuple[str, Any]:
        cases = ds.cases(str(args["segment_code"]))
        return cases.source, _defined(cases.model_dump())

    def read_queue(args: dict[str, Any]) -> tuple[str, Any]:
        return _src(ds, "fraud_ops.routing_proposal, fraud_ops.feed_event"), {"items": [i.model_dump() for i in ds.queue().items]}

    read_only = {"type": "object", "properties": {}}
    return [
        Tool("ask_genie", "Ask the Genie space a portfolio question: transactions, chargebacks, or figures over time, such "
             "as the hero cohort's false decline rate week by week. Pass the analyst's question word for word. Not for the "
             "authorization, proposal, routing or comparison on the screen: the other tools read those.",
             {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]},
             "read", ask_genie),
        Tool("read_gate_rows", "Read the T4 gate record: the latest passing unplanted run and its source matrix rows, each "
             "score source held to the same fraud catch per segment and compared on false declines. Pass segment_code, "
             "e.g. T3PXTRV, or leave it out for the three hero segments.",
             {"type": "object", "properties": {"segment_code": {"type": "string", "description": "e.g. T3PXTRV"}}},
             "read", read_gate_rows),
        Tool("read_scored_response", "Read one authorization's scored response by authorization_id: the four scores, the "
             "recommendation, the deciding source, the thresholds and the issuer model's reasons. Use the id the screen "
             "gives when there is one.",
             {"type": "object", "properties": {"authorization_id": {"type": "integer"}}, "required": ["authorization_id"]},
             "read", read_scored_response),
        Tool("find_authorization", "Find an authorization by the cardholder's display name, as the screens print it, for "
             "example 'Avery T.'. Searches only the current feed run and the injector pick (the beat 1 authorization), never "
             "older history. Returns the matches with their scored responses and matches_in_scope, the count in that scope.",
             {"type": "object", "properties": {"cardholder_name": {"type": "string"}}, "required": ["cardholder_name"]},
             "read", find_authorization),
        Tool("read_proposal", "Read the portfolio agent's proposed routing change: its finding, the segments, the routing now "
             "and as proposed for each segment, the replay over the window (good customers approved, fraud caught before and "
             "after, revenue kept), and whether a person approved it. The proposal on the Proposals screen by default; pass "
             "proposal_id for another.",
             {"type": "object", "properties": {"proposal_id": {"type": "string"}}},
             "read", read_proposal),
        Tool("read_routing", "Read the live routing: the routing version, and for each segment the score source that decides, "
             "its decline and review thresholds and the version it was set at. Says which source decides each segment now. "
             "Pass segment_code for one segment; the three hero segments by default.",
             {"type": "object", "properties": {"segment_code": {"type": "string", "description": "e.g. T3PXTRV"}}},
             "read", read_routing),
        Tool("read_comparison", "Read the comparison screen: each score source held to the same fraud catch per segment, with "
             "the false decline rate and fraud catch per segment and source (the source matrix), and the hero cohort pooled by "
             "source. Pass segment_code to narrow it; the hero segments by default.",
             {"type": "object", "properties": {"segment_code": {"type": "string", "description": "e.g. T3PXTRV"}}},
             "read", read_comparison),
        Tool("read_cases", "Read cases like it for one segment: the T4 test-window rows behind it, with the pooled false decline "
             "and fraud catch rates for routing version 1 and for the issuer model. Pass segment_code, e.g. T3PXTRV.",
             {"type": "object", "properties": {"segment_code": {"type": "string"}}, "required": ["segment_code"]},
             "read", read_cases),
        Tool("read_queue", "Read what waits on the analyst: the pending routing change and the newest good hero customers the "
             "current routing declined, each with its authorization id and cardholder display name.",
             read_only, "read", read_queue),
    ]


def _guard(t: Tool) -> Callable[[dict[str, Any]], tuple[str, Any]]:
    """The tool's handler for the kit: a missing authorization or a bad argument is a plain answer to the model, and the
    result is shown in the display form (names, rounded rates)."""
    def run(args: dict[str, Any]) -> tuple[str, Any]:
        try:
            source, result = t.run(args)
        except NotFound as e:
            raise ToolDeclined(str(e.args[0]) if e.args else "not found") from None
        except (KeyError, TypeError, ValueError):
            raise ToolDeclined("bad arguments") from None
        return source, display(result)
    return run


def console_tools(available: list[Tool]) -> ConsoleTools:
    """This tile's read tools as the kit's ToolRegistry: every one READ, none consequential, so none can write."""
    registry = ToolRegistry([ToolSpec(
        name=t.name, description=t.description, effect=ToolEffect.READ, input_schema=t.parameters,
        output_schema={}, identity_mode="obo", idempotent=True, required_capability=Capability.INVESTIGATE)
        for t in available])
    return ConsoleTools(registry, {t.name: _guard(t) for t in available})


def execute(available: list[Tool], call_id: str, name: str, arguments: dict[str, Any]) -> ChatToolCallOut:
    """Run one tool call. A name the list does not have runs nothing."""
    c = console_tools(available).run(call_id, name, arguments)
    return ChatToolCallOut(call_id=c.call_id, name=c.name, arguments=c.arguments, source=c.source, ok=c.ok,
                           result=c.result)


# The tenure words the prompt tells the model to use for a segment ("5+ year cardholders", "1 to 5 year", "under 1 year")
# are labels, not figures: live 10/25, "5+ year" was rejected as an unsourced 5 and the answer was hidden. This tile's
# label list; the kit's number check (fins_coworker.mechanics.grounding) blanks them out before it reads the figures.
SEGMENT_WORDS = re.compile(r"\b(?:5\+|1 to 5|under 1)[ -]years?\b", re.IGNORECASE)
LABELS = (SEGMENT_WORDS,)


def check(text: str, calls: list[ChatToolCallOut]) -> tuple[list[ChatCitation], list[str]]:
    """The kit's number check with this tile's labels: (each figure with the call it came from, the figures no tool
    returned). Citations are this tile's response model."""
    cited, invented = grounded_check(text, calls, labels=LABELS)
    return [ChatCitation(number=c.number, call_id=c.call_id, tool=c.tool, field=c.field) for c in cited], invented


def screen_line(context: ChatContext | None) -> str | None:
    """The screen the question came from, as ids for the model. It is a turn of the user's, not a tool result, so it
    names no figure the answer may use."""
    if context is None:
        return None
    parts = []
    if context.route:
        parts.append(f"route {context.route}")
    if context.authorization_id is not None:
        parts.append(f"authorization {context.authorization_id}")
    if context.proposal_id:
        parts.append(f"proposal {context.proposal_id}")
    if context.injector_pick_id:
        parts.append(f"injector pick {context.injector_pick_id}")
    return f"(The analyst's screen: {', '.join(parts)}.)" if parts else None


def _plain(text: str) -> str:
    """The analyst's prose has no em dash: a dash between clauses reads as a comma."""
    return text.replace(" \u2014 ", ", ").replace("\u2014", ", ").strip()


def _no_answer_done(reason: ChatFallbackReason) -> dict[str, Any]:
    return {"answer": NO_ANSWER[reason], "source": "no answer", "refused": False, "fallback_reason": reason,
            "tool_calls": [], "citations": [], "rejected_numbers": [], "proposals": [], "tokens": 0}


def _answer(question: str, text: str | None, calls: list[ChatToolCallOut], source: ChatSource, model: str | None,
            mode: Literal["mock", "live"], tokens: int = 0, reason: ChatFallbackReason | None = None) -> ChatAnswerOut:
    """The recorded or replayed answer, checked against the tool results it carries (the mock path's number check)."""
    synthetic = any(c.ok for c in calls)
    invented: list[str] = []
    if text is not None:
        text = _plain(text)
        cited, invented = check(text, calls)
        if not invented:
            return ChatAnswerOut(question=question, text=text, refused=text.startswith(REFUSAL), source=source,
                                 model=model, tool_calls=calls, citations=cited, rejected_numbers=[],
                                 fallback_reason=None, synthetic_data=synthetic, tokens=tokens, data_mode=mode)
        logger.info("chat answer rejected: %d numbers no tool returned", len(invented))
        reason = "rejected"
    reason = reason or "model_error"
    return ChatAnswerOut(question=question, text=NO_ANSWER[reason], refused=False, source="no answer", model=model,
                         tool_calls=calls, citations=[], rejected_numbers=invented, fallback_reason=reason,
                         synthetic_data=synthetic, tokens=tokens, data_mode=mode)


def _frames_from_answer(a: ChatAnswerOut) -> Iterator[tuple[str, dict[str, Any]]]:
    """A finished answer as the same SSE frames a live turn streams: its plan steps, its answer in order, its done."""
    for i, c in enumerate(a.tool_calls):
        yield ("plan_step", {"call_id": c.call_id, "tool": c.name, "label": c.name.replace("_", " "),
                             "phase": "running", "seq": i + 1})
        yield ("plan_step", {"call_id": c.call_id, "phase": "done" if c.ok else "halt"})
        yield ("tool_call", {"call_id": c.call_id, "name": c.name, "ok": c.ok, "source": c.source, "effect": "read",
                             "refused": False})
    answered = a.source != "no answer"
    if answered:
        for piece in re.findall(r"\S+\s*|\s+", a.text):
            yield ("token", {"delta": piece})
    yield ("done", {
        "answer": a.text, "source": a.source, "refused": a.refused, "fallback_reason": a.fallback_reason,
        "tool_calls": [{"call_id": c.call_id, "name": c.name, "arguments": c.arguments, "ok": c.ok,
                        "source": c.source, "effect": "read", "refused": False, "result": c.result}
                       for c in a.tool_calls],
        "citations": [c.model_dump() for c in a.citations], "rejected_numbers": a.rejected_numbers,
        "proposals": [], "tokens": a.tokens})


def _from_done(done: Mapping[str, Any], model: str | None, source_ok: ChatSource, mode: Literal["mock", "live"]) -> ChatAnswerOut:
    """The console's done frame as the chat's answer (the shape /api/chat has always returned)."""
    calls = [ChatToolCallOut(call_id=c["call_id"], name=c["name"], arguments=c["arguments"], source=c["source"],
                             ok=c["ok"], result=c["result"]) for c in done.get("tool_calls", [])]
    synthetic = any(c.ok for c in calls)
    tokens = int(done.get("tokens") or 0)
    if done.get("source") == "AI Gateway":  # the console answered (the number check passed)
        return ChatAnswerOut(question="", text=done["answer"], refused=bool(done.get("refused")), source=source_ok,
                             model=model, tool_calls=calls,
                             citations=[ChatCitation(**c) for c in done.get("citations", [])], rejected_numbers=[],
                             fallback_reason=None, synthetic_data=synthetic, tokens=tokens, data_mode=mode)
    return ChatAnswerOut(question="", text=done["answer"], refused=False, source="no answer", model=model,
                         tool_calls=calls, citations=[], rejected_numbers=list(done.get("rejected_numbers", [])),
                         fallback_reason=done.get("fallback_reason"), synthetic_data=synthetic, tokens=tokens,
                         data_mode=mode)


def _collect(frames: Iterator[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    done: dict[str, Any] = {}
    for event, data in frames:
        if event == "done":
            done = data
    return done


def _turn_text(question: str, context: ChatContext | None) -> str:
    screen = screen_line(context)
    return question if screen is None else f"{question}\n\n{screen}"


def _spec(model: ModelTurn, gate: Any, available: list[Tool], analyst: str | None, ref: str, feature: str) -> AskSpec:
    """The one spec both paths use: the same system prompt, the same tools, the same number check and copy."""
    return AskSpec(system_prompt=SYSTEM_PROMPT, model=model, tools=console_tools(available), gate=gate,
                   actor={"analyst": analyst, "run": "analyst_chat"}, feature=feature, ref=ref, labels=LABELS,
                   max_turns=MAX_TURNS, refusal_text=REFUSAL, reject_text=NO_ANSWER["rejected"],
                   fallback_text=NO_ANSWER["model_error"], halted_text=NO_ANSWER["budget_spent"],
                   turn_limit_text=NO_ANSWER["turn_limit"])


def _history(history: list[ChatTurnIn]) -> list[dict[str, str]]:
    return [{"role": h.role, "content": h.content} for h in history]


class Chat(Protocol):
    mode: str

    def spent(self, analyst: str | None) -> bool: ...

    def stream(self, question: str, history: list[ChatTurnIn], available: list[Tool], analyst: str | None,
               context: ChatContext | None = None, pace_s: float = 0.0) -> Iterator[tuple[str, dict[str, Any]]]: ...

    def answer(self, question: str, history: list[ChatTurnIn], available: list[Tool], analyst: str | None,
               context: ChatContext | None = None) -> ChatAnswerOut: ...

    def ghost(self, partial: str, analyst: str | None, screen: str = "") -> str | None: ...


class _NoSpend:
    """The mock makes no model call, so it spends nothing and meters nothing."""

    def spent(self, actor: Mapping[str, Any] | None) -> bool:
        return False

    def meter(self, response: Any, actor: Mapping[str, Any] | None, *, feature: str = "", ref: str = "") -> int:
        return 0


class _SpendGate:
    """The shared per-person budget as the console's gate, metering each reply on this endpoint."""

    def __init__(self, budget: OperatorBudget, endpoint: str):
        self.budget, self.endpoint = budget, endpoint

    def spent(self, actor: Mapping[str, Any] | None) -> bool:
        return self.budget.spent(actor)

    def meter(self, response: Any, actor: Mapping[str, Any] | None, *, feature: str = "", ref: str = "") -> int:
        return self.budget.meter(response, actor, feature=feature, endpoint=self.endpoint, ref=ref)


def _model_call(w: Mapping[str, Any]) -> ModelToolCall:
    fn = w.get("function") or {}
    try:
        args = json.loads(fn.get("arguments") or "{}")
    except json.JSONDecodeError:
        args = {}
    return ModelToolCall(call_id=w["id"], name=fn.get("name", ""), arguments=args if isinstance(args, dict) else {})


class MockChat:
    """Recorded transcripts (`fixtures/chat_transcripts.json`): the model's answer and the tool calls it made, with the
    results they returned. The answer is checked against those results at serve time, as a live answer is."""

    mode = "mock"

    def __init__(self, fixture: Path = FIXTURE):
        self._by_q = {_norm(t["question"]): t for t in json.loads(fixture.read_text())["transcripts"]}

    def spent(self, analyst: str | None) -> bool:
        return False  # the mock makes no model call, so it spends nothing

    def ghost(self, partial: str, analyst: str | None, screen: str = "") -> str | None:
        return ""  # the mock has no model: the screen's pool is the ghost

    def answer(self, question: str, history: list[ChatTurnIn], available: list[Tool], analyst: str | None,
               context: ChatContext | None = None) -> ChatAnswerOut:
        t = self._by_q.get(_norm(question))
        if t is None:
            return _answer(question, None, [], "no answer", None, "mock", reason="no_recording")
        calls = [ChatToolCallOut.model_validate(c) for c in t["tool_calls"]]
        return _answer(question, t["text"], calls, "mock fixture", t["model"], "mock", tokens=t.get("tokens", 0))

    def stream(self, question: str, history: list[ChatTurnIn], available: list[Tool], analyst: str | None,
               context: ChatContext | None = None, pace_s: float = 0.0) -> Iterator[tuple[str, dict[str, Any]]]:
        a = self.answer(question, history, available, analyst, context)
        yield from _frames_from_answer(a)


class LiveChat:
    mode = "live"

    def __init__(self, service_client: Any, endpoint: str, budget: OperatorBudget | None = None, gateway_model: str = ""):
        self._client, self.endpoint = service_client, endpoint
        g = gateway_model.strip()
        self.gateway_model = "" if g.lower() in ("", "off") else g  # "off": the bundle default (env vars cannot be empty)
        self.budget = budget or OperatorBudget.from_env()
        self.ledger = self.budget.ledger

    def spent(self, analyst: str | None) -> bool:
        """Today's budget for this person is spent: the route refuses with a 429 before any model call."""
        return self.budget.spent({"analyst": analyst, "run": "analyst_chat"})

    def _call(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], tags: dict[str, str]) -> dict[str, Any]:
        # The SDK's `query` has no tools field; the same endpoint's chat route through the SDK's own API client.
        return self._post({"messages": messages, "tools": tools, "max_tokens": MAX_TOKENS}, tags)

    def _post(self, body: dict[str, Any], tags: dict[str, str]) -> dict[str, Any]:
        """One model call: the AI Gateway model service when configured (Rev 3 F8), else the serving endpoint."""
        if self.gateway_model:
            return self._client.api_client.do("POST", GATEWAY_ROUTE, body={"model": self.gateway_model, **body},
                                              headers={TAGS_HEADER: json.dumps(tags)})
        return self._client.api_client.do("POST", f"/serving-endpoints/{self.endpoint}/invocations",
                                          body={**body, "usage_context": tags})

    def _turn(self, tags: dict[str, str]) -> ModelTurn:
        def turn(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ModelReply:
            res = self._call(messages, tools, tags)
            choice = (res.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            calls = tuple(_model_call(w) for w in (msg.get("tool_calls") or []))
            return ModelReply(text=_plain(_text(msg.get("content")) or ""), tool_calls=calls,
                              finish_reason=choice.get("finish_reason") or "stop", raw=res)
        return turn

    def stream(self, question: str, history: list[ChatTurnIn], available: list[Tool], analyst: str | None,
               context: ChatContext | None = None, pace_s: float = 0.0) -> Iterator[tuple[str, dict[str, Any]]]:
        crid = f"chat-{uuid.uuid4().hex[:12]}"
        actor = {"analyst": analyst, "run": "analyst_chat"}
        tags = {**json.loads(request_tags("chat", {"client_request_id": crid}, actor)[TAGS_HEADER]),
                "project": PROJECT, "feature": "analyst_chat"}
        spec = _spec(self._turn(tags), _SpendGate(self.budget, self.endpoint), available, analyst, crid, "analyst_chat")
        yield from ask_frames(spec, _turn_text(question, context), history=_history(history), pace_s=pace_s)

    def answer(self, question: str, history: list[ChatTurnIn], available: list[Tool], analyst: str | None,
               context: ChatContext | None = None) -> ChatAnswerOut:
        done = _collect(self.stream(question, history, available, analyst, context))
        return _from_done(done, self.endpoint, "AI Gateway", "live")

    def ghost(self, partial: str, analyst: str | None, screen: str = "") -> str | None:
        """The fast tier's one-line continuation of what the analyst is typing. Metered like the chat, never a turn."""
        actor = {"analyst": analyst, "run": "analyst_chat_ghost"}
        if self.budget.spent(actor):
            return ""
        crid = f"ghost-{uuid.uuid4().hex[:12]}"
        tags = {**json.loads(request_tags("chat", {"client_request_id": crid}, actor)[TAGS_HEADER]),
                "project": PROJECT, "feature": "analyst_chat_ghost"}
        res = self._post({"messages": [{"role": "system", "content": GHOST_SYSTEM},
                                       {"role": "user", "content": f"{screen}\nPartial input: {partial}".strip()}],
                          "max_tokens": 16}, tags)
        self.budget.meter(res, actor, feature="analyst_chat_ghost", endpoint=self.endpoint, ref=crid)
        choice = (res.get("choices") or [{}])[0]
        return clean_completion(partial, _text((choice.get("message") or {}).get("content")) or "")


def make_chat(mode: str | None = None, env: Mapping[str, str] | None = None) -> Chat:
    env = os.environ if env is None else env
    mode = (mode if mode is not None else env.get("FRAUD_DEMO_DATA", "mock")).strip().lower()
    if mode == "live":
        return LiveChat(startup.service_client(), env.get(ENDPOINT_ENV) or DEFAULT_ENDPOINT, shared_budget(env),
                        gateway_model=env.get(GATEWAY_MODEL_ENV, ""))
    return MockChat()


class _ChatDependency(LifespanDependency):
    @asynccontextmanager
    async def lifespan(self, app: FastAPI) -> AsyncGenerator[None, None]:
        app.state.chat = make_chat()
        yield

    @staticmethod
    def __call__(request: Request) -> Chat:
        return request.app.state.chat


ChatDep: TypeAlias = Annotated[Chat, Depends(_ChatDependency.__call__)]
