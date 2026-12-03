"""Gate 3, the coworker shell (prd_gate2.md CS-3 to CS-8): what the agent dock and the waiting queue say.

The agent's brief is built from queried facts, never from free model text. Each sentence carries the facts it
rests on and where they came from: the current feed run (`fraud_ops.feed_event`), the champion T4 row (`fraud_ops.gate_run`)
and the pending proposal (`fraud_ops.routing_proposal`). A model may rephrase the brief; its text is kept only when
every number in it is one the brief already states (the case note's number check, `ai/note.py`), otherwise the
template stands and the rejected numbers are reported.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal
from .ai.note import DECIDER
from .contract import ScoringResponse
from .models import (AgentStep, CasesOut, AgentStepsOut, AuthorizationOut, FeedOut, GateRowsOut, GateRunRowOut, ProposalOut, QueueItem, QueueOut, StandupOut,
                     StandupSentence, TrailCheck)

HERO = "5+ year cardholders on cross-border travel"
HERO_ONE = "5+ year cardholder on cross-border travel"
# The figures a sentence states, as written ("3,540", "11.7%", "$47,299.80"); the number check itself compares
# texts with note.numbers on both sides, so the split is the same for the template and a phrasing.
FIGURE = re.compile(r"\$?\d[\d,]*(?:\.\d+)?%?")


def _pct(x: float) -> str:
    return f"{100 * float(x):.1f}%"


def _money(x: float) -> str:
    """Whole dollars, as the proposal card prints the revenue kept."""
    return f"${round(float(x)):,}"


def _count(n: int) -> str:
    return f"{int(n):,}"


def _sentence(text: str, source: str) -> StandupSentence:
    return StandupSentence(text=text, source=source, numbers=FIGURE.findall(text))






def champion_row(gates: GateRowsOut | None) -> GateRunRowOut | None:
    """The champion T4 row: the newest passing unplanted run (gate rows are newest first)."""
    return next((r for r in gates.gate_rows if r.passed), None) if gates else None


def who_is_hurt(population: CasesOut | None) -> StandupSentence:
    """Demo PRD Rev 3 §4: the three routing segments on the 15-day test window, from `fraud_ops.t4_offline_result` (the
    population every screen leads with). T4's tier-filtered cohort is the gate and stays behind Show data sources."""
    if population is None:
        return _sentence("No passing T4 run is on record yet, so I cannot size who is being declined.", "fraud_ops.t4_offline_result")
    n_good, fdr_b, fdr_i = population.n_good, population.fdr_baseline, population.fdr_inhouse
    declined = round(n_good * fdr_b)
    return _sentence(
        f"Good {HERO} are getting hurt: today's routing declines {_pct(fdr_b)} of them "
        f"({_count(declined)} of {_count(n_good)}); the issuer model would decline {_pct(fdr_i)}.",
        f"fraud_ops.t4_offline_result (the three routing segments, {population.window}; T4 {population.t4_run_id})")


def cases_or_none(read: Callable[[], CasesOut]) -> CasesOut | None:
    """The routing-segment population, or None when no passing T4 run has segment rows yet (`NotReady`)."""
    from .datasource import NotReady

    try:
        return read()
    except NotReady:
        return None


def pending(proposals: list[ProposalOut]) -> ProposalOut | None:
    return next((p for p in proposals if p.status == "pending_approval"), None)


def proposes(p: ProposalOut | None) -> StandupSentence:
    if p is None:
        return _sentence("I have no change waiting: there is no pending proposal.", "fraud_ops.routing_proposal")
    n = len(p.segment_codes)
    # The card's own word form (src/agent/card.py COUNT_WORD), so the dock and the card say the same thing.
    word = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}.get(n, str(n))
    return _sentence(f"I drafted one change for {word} segment{'' if n == 1 else 's'}: {p.title}.",
                     f"fraud_ops.routing_proposal {p.proposal_id}")




def the_case(p: ProposalOut | None) -> StandupSentence:
    """The change, its money and the ask in one sentence group (Spencer 10/26: the brief in two lines)."""
    if p is None:
        return proposes(None)
    n = len(p.segment_codes)
    word = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five"}.get(n, str(n))
    r = p.replay
    return _sentence(
        f"I drafted one change for {word} segment{'' if n == 1 else 's'}. Replayed over {r.window}, it approves "
        f"{_count(r.approvals_recovered)} more good customers, keeps {_money(r.revenue_kept)} in interchange, and fraud "
        f"caught goes from {_count(r.fraud_caught_baseline)} to {_count(r.fraud_caught_proposed)}. It waits for your "
        f"approval.", f"fraud_ops.routing_proposal {p.proposal_id} and its replay")




# Gate-3 review L1: whole figures, so "540" is not taken from "3,540", and spelled-out numbers count as numbers.
_FIGURE = re.compile(r"(?<![\w.,$])\$?\d{1,3}(?:,\d{3})+(?:\.\d+)?%?(?![\w,])|(?<![\w.,$])\$?\d+(?:\.\d+)?%?(?![\w,])")
_SPELLED = re.compile(r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|"
                      r"fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|"
                      r"ninety|hundred|thousand|million|billion|dozen|half|twice|double|triple)\b", re.IGNORECASE)


def figures(text: str) -> list[str]:
    """Every figure in the text, whole ("3,540", "$65,602.42", "12.8%"), plus spelled-out number words."""
    return _FIGURE.findall(text) + [w.lower() for w in _SPELLED.findall(text)]


def checked(text: str | None, template: str) -> tuple[str | None, list[str]]:
    """A model phrasing kept only if every figure in it, whole or spelled out, is one the template states."""
    if not text:
        return None, []
    allowed = set(figures(template))
    bad = [n for n in figures(text) if n not in allowed]
    return (None, bad) if bad else (text, [])


def standup(*, user: str, feed: FeedOut, gates: GateRowsOut | None, proposals: list[ProposalOut],
            data_mode: Literal["mock", "live"], phrase: Callable[[str], str | None] | None = None,
            population: CasesOut | None = None) -> StandupOut:
    p = pending(proposals)
    # Two lines: who is hurt, then the change with its money and the ask (Spencer 10/26, "the UI is still quite dense").
    sentences = [who_is_hurt(population), the_case(p)]
    template = " ".join(s.text for s in sentences)
    text, rejected = checked(phrase(template) if phrase else None, template)
    return StandupOut(for_user=user, sentences=sentences, text=text or template, source="model" if text else "template",
                      rejected_numbers=rejected, waiting_on_you=1 if p else 0, data_mode=data_mode)


def gate_rows_or_none(read: Callable[[], GateRowsOut]) -> GateRowsOut | None:
    """The T4 record, or None when none passed yet (`NotReady`)."""
    from .datasource import NotReady

    try:
        return read()
    except NotReady:
        return None



QUEUE_DECLINES = 3  # the hero false declines the queue lists: the pinned pick first, then newest first
# The issuer model's score under this reads as "scored it low risk". The frontend's flaggedDeclines (ui/lib/shell-api.ts)
# draws the same line, so the queue and the derived fallback flag the same rows.
ISSUER_LOW = 1.0


def issuer_score(r: ScoringResponse) -> float | None:
    return next((s.score for s in r.scores if s.source == "issuer_inhouse"), None)


def flagged_decline(i: AuthorizationOut) -> bool:
    """A hero customer the network declined while the issuer model scored it low risk: what the host saw at swipe time.
    The simulator's ground-truth label is not an input (it stays under Show data sources)."""
    score = issuer_score(i.response)
    return i.context.is_hero_cohort and i.response.recommendation == "decline" and score is not None and score < ISSUER_LOW


def _pinnable(i: AuthorizationOut, live_version: str) -> bool:
    """The beat 1 hero stays listed while her current detail is a hero decline at the live routing version."""
    return i.context.is_hero_cohort and i.response.recommendation == "decline" and i.response.routing_version == live_version


def queue(*, feed: FeedOut, proposals: list[ProposalOut], data_mode: Literal["mock", "live"],
          pinned: AuthorizationOut | None = None) -> QueueOut:
    """CS-4: each pending proposal, then the newest flagged hero declines in the feed, one action each. `pinned` is the
    beat 1 hero (the injector pick's current detail): listed first while it still reads a decline at the live routing
    version, and listed once even when it is also in the newest rows. Nothing here writes."""
    items = [QueueItem(kind="proposal", id=p.proposal_id, title=p.title,
                       detail=f"{_count(p.replay.approvals_recovered)} more good customers approved over {p.replay.window}; "
                              f"fraud caught {_count(p.replay.fraud_caught_baseline)} to {_count(p.replay.fraud_caught_proposed)}",
                       source=f"fraud_ops.routing_proposal {p.proposal_id}", action_label="Review the change",
                       action_href="/proposals")
             for p in proposals if p.status == "pending_approval"]
    # The feed lists newest first: the first row per authorization is its current state (an injected row beats the
    # stream row it follows), so a row the feed has since moved past is not flagged again.
    current: dict[int, AuthorizationOut] = {}
    for i in feed.items:
        current.setdefault(i.request.authorization_id, i)
    pin = pinned if pinned is not None and _pinnable(pinned, feed.routing_version) else None
    declines = ([pin] if pin is not None else []) + [
        i for i in current.values() if flagged_decline(i) and (pin is None or i.request.authorization_id != pin.request.authorization_id)]
    for i in declines[:QUEUE_DECLINES]:
        a, c = i.request, i.context
        who = c.cardholder_name or "A good cardholder"
        where = ", ".join(x for x in (c.merchant_name, c.merchant_city) if x) or "cross-border travel"
        issuer = issuer_score(i.response) or 0.0
        said = "scored it low risk" if issuer < ISSUER_LOW else "scored it"  # the pinned hero is not always a disagreement
        items.append(QueueItem(kind="false_decline", id=str(a.authorization_id),
                               title=f"{who} declined: {a.currency_code} {a.amount_requested:,.2f} at {where}",
                               detail=f"Network score {round(a.network_di_score)} declined it; the issuer model {said} ({issuer:.2f}).",
                               source=("fraud_ops.injector_pick, current decision from fraud_ops.feed_event (simulator label not used)"
                                       if pin is not None and a.authorization_id == pin.request.authorization_id
                                       else "fraud_ops.feed_event (latest rows; the flag uses the scores at swipe time, not the simulator label)"),
                               action_label="Open", action_href=f"/auth/{a.authorization_id}"))
    return QueueOut(items=items, data_mode=data_mode)


# --- CS-6: real checks on each decision-record row ---

# The agent's last step, which the proposal digest covers: "proposal_recorded" live, "proposal_drafted" in the mock.
DIGEST_EVENTS = ("proposal_recorded", "proposal_drafted")
TRAIL_HASH_FIELDS = ("seq", "event", "source", "time", "is_agent", "actor_identity")


def trail_hash(row: Mapping[str, Any]) -> str:
    """The app-written row's hash, the way the app wrote it (datasource `_trail_hash`, mock `_append_trail`)."""
    body = {k: row.get(k) for k in TRAIL_HASH_FIELDS}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:12]


@dataclass(frozen=True)
class ApprovalBinding:
    """The audit's approval checked against an independent record (review H1): the kit's Lakebase execution record,
    read on the viewer's own approvers-group credential, and the approver's identity resolved from its subject.
    `matched`: every binding held; `mismatch`: a binding broke (`detail` says which); `unreadable`: this viewer
    cannot read the approval record (not in the approvers group) or the identity could not be resolved."""

    status: str
    detail: str = ""
    approver_email: str | None = None
    executed_hms: str | None = None


APPROVERS_ONLY = "Verified by approvers only: the kit's approval record is readable by the approvers group."


@dataclass(frozen=True)
class RecordFacts:
    """What the checks read for one proposal: the recomputed digest result, its audit rows, the UC rule versions
    that exist for them, and active routing per segment, plus every audit row so a later approval explains a
    superseded one."""

    content_ok: bool
    audit: Sequence[Mapping[str, Any]]
    uc_rule_version_ids: set[int]
    active: Mapping[str, int]
    all_audit: Sequence[Mapping[str, Any]]
    # None: no approval record was consulted (read as unreadable, never as passed).
    approval: ApprovalBinding | None = None


def _routing_check(f: RecordFacts) -> TrailCheck:
    if not f.audit:
        return TrailCheck(status="failed", kind="routing_write", detail="No audit row records this write.")
    missing = sorted({int(a["rule_version_id"]) for a in f.audit} - f.uc_rule_version_ids)
    if missing:
        return TrailCheck(status="failed", kind="routing_write",
                          detail=f"The rule-version table has no row for audited id(s) {', '.join(map(str, missing))}.")
    stale = []
    for a in f.audit:
        seg, rid, ver = str(a["segment_code"]), int(a["rule_version_id"]), int(a["version_number"])
        if f.active.get(seg) == rid:
            continue
        later = [x for x in f.all_audit if str(x["segment_code"]) == seg and int(x["version_number"]) > ver
                 and f.active.get(seg) == int(x["rule_version_id"])]
        if not later:
            stale.append(seg)
    if stale:
        return TrailCheck(status="failed", kind="routing_write",
                          detail=f"Active routing does not match the audit for {', '.join(stale)}, and no later approval explains it.")
    return TrailCheck(status="passed", kind="routing_write",
                      detail="The audited rule versions exist in the rule-version table, and active routing serves them or a later approved version.")


def check_row(row: Mapping[str, Any], f: RecordFacts) -> TrailCheck:
    if row.get("is_agent", True):
        if row["event"] in DIGEST_EVENTS:
            return TrailCheck(status="passed" if f.content_ok else "failed", kind="digest",
                              detail="The proposal digest recomputes from the stored rows, replay and evidence." if f.content_ok
                              else "The stored proposal no longer matches its digest.")
        return TrailCheck(status="not_checked", kind="agent_step",
                          detail="The agent hashed this step's payload, which is not stored; the proposal digest covers what it produced.")
    if row.get("content_hash") != trail_hash(row):
        return TrailCheck(status="failed", kind="row_hash", detail="This row's hash does not match its content.")
    if row["event"] == "analyst_approved":
        if not (f.content_ok and f.audit):
            return TrailCheck(status="failed", kind="approval_audit",
                              detail="The approval's audit row is missing, or the proposal changed after approval.")
        b = f.approval
        if b is None or b.status == "unreadable":
            return TrailCheck(status="not_checked", kind="approval_audit", detail=(b.detail if b and b.detail else APPROVERS_ONLY))
        if b.status != "matched":
            return TrailCheck(status="failed", kind="approval_audit", detail=f"The audit does not match the kit's approval record: {b.detail}.")
        broken = [name for name, ok in (
            ("approver", (row.get("actor_identity") or "").lower() == (b.approver_email or "").lower()),
            ("time", b.executed_hms is None or row.get("time") == b.executed_hms)) if not ok]
        if broken:
            return TrailCheck(status="failed", kind="approval_audit",
                              detail=f"This row's {' and '.join(broken)} do not match the kit's approval record.")
        return TrailCheck(status="passed", kind="approval_audit",
                          detail="The audit matches the kit's approval record: approver, time, envelope digest and the proposal as stored.")
    if row["event"].startswith("routing_v") and row["event"].endswith("_written"):
        b = f.approval
        if b is None or b.status == "unreadable":
            return TrailCheck(status="not_checked", kind="routing_write", detail=APPROVERS_ONLY)
        if b.status != "matched":
            return TrailCheck(status="failed", kind="routing_write", detail=f"The audit does not match the kit's approval record: {b.detail}.")
        return _routing_check(f)
    return TrailCheck(status="not_checked", kind="row_hash", detail="No check is defined for this event.")


def record_checks(trail: Sequence[Mapping[str, Any]], f: RecordFacts) -> list[dict[str, Any]]:
    return [{**r, "check": check_row(r, f).model_dump()} for r in trail]


# --- CS-5: the portfolio agent's steps, from its own record ---

PLAN = (
    ("metrics_read", "Read the segment results"),
    ("candidate_selected", "Picked the segments that qualify"),
    ("replay_run", "Replayed the change over the window"),
    ("card_drafted", "Drafted the card"),
    ("number_check", "Checked every number on the card"),
    ("proposal_recorded", "Recorded the proposal for your approval"),
)
HALT_LABEL = {
    "no_change": "Stopped: nothing new to propose",
    "no_candidate": "Stopped: no segment qualifies",
    "metrics_not_read": "Stopped: the segment results could not be read",
    "segment_no_gain": "Stopped: a segment would not gain",
    "budget_spent": "Stopped: the model budget is spent",
    "copy_check_failed": "Stopped: a number on the card did not check",
}
# The mock fixture's trail names the same steps differently.
MOCK_EVENT = {"segment_metrics_read": "metrics_read", "replay_computed": "replay_run", "proposal_drafted": "proposal_recorded"}


RunState = Literal["queued", "running", "pending_approval", "no_change", "failed"]
StepsSource = Literal["portfolio_agent run output", "portfolio_agent run state", "mock fixture"]


def agent_steps(*, run_id: int, state: RunState, events: Sequence[Mapping[str, Any]] | None, outcome: str | None,
                proposal_id: str | None, source: StepsSource, failure: str | None = None) -> AgentStepsOut:
    """The plan with this run's progress. `events` are the agent's recorded steps (name, and source/time when the
    stored trail has them); None while the run has not ended, so every step reads waiting, not invented."""
    if events is None:
        steps = [AgentStep(key=k, label=lbl, status="running" if state == "running" and i == 0 else "waiting")
                 for i, (k, lbl) in enumerate(PLAN)]
        return AgentStepsOut(run_id=run_id, state=state, outcome=None, steps=steps, halted=False, halt_reason=None,
                             proposal_id=None, source=source)
    seen = {MOCK_EVENT.get(str(e["event"]), str(e["event"])): e for e in events}
    if "proposal_recorded" in seen and "copy_check_failed" not in seen:
        seen.setdefault("number_check", {"event": "number_check"})
    halt = next((k for k in seen if k in HALT_LABEL), None)
    # A recorded proposal means every step ran; a step the record does not name reads done, with no time or source.
    finished = "proposal_recorded" in seen and not halt
    steps: list[AgentStep] = []
    stopped = False
    for key, label in PLAN:
        e = seen.get(key) or ({"event": key} if finished else None)
        if e is not None and not stopped:
            steps.append(AgentStep(key=key, label=label, status="done", source=e.get("source"), time=e.get("time")))
        else:
            if not stopped and halt:
                h = seen[halt]
                steps.append(AgentStep(key=halt, label=HALT_LABEL[halt], status="halted", source=h.get("source"),
                                       time=h.get("time")))
                stopped = True
            steps.append(AgentStep(key=key, label=label, status="skipped"))
    if state == "failed" and not halt:
        halt = "failed"
    return AgentStepsOut(run_id=run_id, state=state, outcome=outcome, steps=steps, halted=bool(halt),
                         halt_reason=failure if halt == "failed" else halt, proposal_id=proposal_id, source=source)
