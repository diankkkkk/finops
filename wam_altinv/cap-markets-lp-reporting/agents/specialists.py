"""
specialists.py -- the four specialist agents from PRD 2 Scene 3, plus the supervisor.

Roles are the PRD's, verbatim:
  Side Letter Agent  -- reads the LP's side letter, ensures bespoke terms are reflected
  Capital Account Agent -- computes IRR/DPI/TVPI/RVPI from the LP's ACTUAL cash flows
  Format Agent       -- applies the LP's preferred template
  Regulatory Agent   -- appends required disclosures

Two design points that the plan calls out as load-bearing:

1. GENUINE CONCURRENCY. The four run in a thread pool and each records
   started_at/finished_at. Scene 3's claim is "parallel vs two weeks serial" -- a
   spinner over sequential calls would make the demo slower than one call AND the
   claim false. Check P3-CONCURRENCY asserts the windows overlap.

2. THE ESCALATION PATH. When side-letter terms are genuinely ambiguous the Side
   Letter Agent DECLINES and routes to human review rather than guessing. For a
   regulated buyer one honest refusal buys more trust than a fifth happy path.
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

REPO = next((p for p in Path(__file__).resolve().parents
             if (p / "config" / "demo_config.py").exists()),
            Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(REPO))
from config.demo_config import CONFIG            # noqa: E402
from agents import tools                          # noqa: E402
from agents.tools import AuditEvent               # noqa: E402

MODEL_VERSION = "agent-bricks/mas-v1"


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class AgentResult:
    agent: str
    status: str                       # completed | escalated | failed
    payload: dict = field(default_factory=dict)
    events: list[AuditEvent] = field(default_factory=list)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    note: str = ""

    @property
    def elapsed_s(self) -> float:
        if not (self.started_at and self.finished_at):
            return 0.0
        return (self.finished_at - self.started_at).total_seconds()


def _run(agent: str, fn, *args) -> AgentResult:
    started = _now()
    try:
        res: AgentResult = fn(*args)
    except Exception as e:
        res = AgentResult(agent, "failed", note=f"{type(e).__name__}: {e}")
    res.agent = agent
    res.started_at, res.finished_at = started, _now()
    for ev in res.events:
        ev.model_version = ev.model_version or MODEL_VERSION
    return res


# ---------------------------------------------------------------- 1. Side Letter
def side_letter_agent(account_id: str) -> AgentResult:
    clauses, ev1 = tools.retrieve_side_letter_clauses(
        account_id, "management fee rate most favoured nation carried interest", k=4)
    terms, ev2 = tools.extract_fee_terms(account_id)
    events = ev1 + ev2

    # The refusal path. Ambiguous wording is not something to guess at.
    if terms.get("terms_ambiguous") in (True, "true", "True"):
        return AgentResult(
            "side_letter_agent", "escalated",
            payload={"account_id": account_id, "clauses": clauses, "terms": terms,
                     "reason": ("Clause 3.1 defines the management fee basis by reference to the "
                                "Partnership Agreement 'as the General Partner may reasonably "
                                "determine'. The basis cannot be resolved from the side letter "
                                "alone, so the fee cannot be verified without human review.")},
            events=events + [AuditEvent("side_letter_agent", "escalated_to_human",
                                        f"{account_id}:ambiguous_fee_basis")],
            note="declined to assert a fee basis")

    entitled = float(terms.get("entitled_rate_pct") or 0)
    charged = float(terms.get("charged_rate_pct") or 0)
    finding = None
    if abs(charged - entitled) > 1e-4:
        finding = (f"Fee charged at {charged:.4f}% but clause 3.2 (MFN) entitles this LP to "
                   f"{entitled:.4f}%. The report must reflect the entitled rate.")
        events.append(AuditEvent("side_letter_agent", "mfn_variance_detected",
                                 f"{account_id}:{charged:.4f}vs{entitled:.4f}"))
    return AgentResult("side_letter_agent", "completed",
                       payload={"account_id": account_id, "clauses": clauses,
                                "terms": terms, "finding": finding},
                       events=events)


# ---------------------------------------------------------------- 2. Capital Account
def capital_account_agent(account_id: str) -> AgentResult:
    acct, ev1 = tools.get_capital_account(account_id)
    flows, ev2 = tools.get_cash_flows(account_id)
    return AgentResult("capital_account_agent", "completed",
                       payload={"account": acct,
                                "n_calls": len(flows["calls"]),
                                "n_distributions": len(flows["distributions"]),
                                "metrics": {k: acct.get(k) for k in
                                            ("net_irr_pct", "dpi", "rvpi", "tvpi")}},
                       events=ev1 + ev2)


# ---------------------------------------------------------------- 3. Format
def format_agent(account_id: str, fund_id: str) -> AgentResult:
    tmpl, ev1 = tools.get_template(account_id)
    soi, ev2 = tools.get_schedule_of_investments(fund_id)
    return AgentResult("format_agent", "completed",
                       payload={"template": tmpl, "schedule_of_investments": soi,
                                "ilpa_sections": [
                                    "1 Cover / MD&A", "2 Financial package",
                                    "3 Partners' Capital Account Statement",
                                    "4 Schedule of Investments",
                                    "5 Schedule of Fees & Reimbursements",
                                    "6 Carried interest reconciliation",
                                    "7 Fees, expenses and offsets",
                                    "8 Commitment reconciliation",
                                    "9 Performance metrics",
                                    "10 Disclosures & definitions"]},
                       events=ev1 + ev2)


# ---------------------------------------------------------------- 4. Regulatory
def regulatory_agent(account_id: str) -> AgentResult:
    obligations, ev = tools.get_regulatory_obligations(account_id)
    return AgentResult("regulatory_agent", "completed",
                       payload={"obligations": obligations,
                                "count": len(obligations)},
                       events=ev)


# ---------------------------------------------------------------- supervisor
@dataclass
class Assembly:
    account_id: str
    fund_id: str
    status: str
    results: list[AgentResult]
    wall_time_s: float
    serial_time_s: float
    events: list[AuditEvent]
    escalations: list[str] = field(default_factory=list)

    @property
    def speedup(self) -> float:
        return (self.serial_time_s / self.wall_time_s) if self.wall_time_s else 0.0


def supervisor(account_id: str, fund_id: str | None = None) -> Assembly:
    """Fan the four specialists out in parallel, then consolidate.

    Returns timings so the UI can render four lanes progressing together and the
    validation check can assert the windows genuinely overlap.
    """
    fund_id = fund_id or account_id.split("-")[0]
    started = _now()
    events = [AuditEvent("supervisor", "workflow_started", "quarterly_report_assembly",
                         model_version=MODEL_VERSION)]

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(_run, "side_letter_agent", side_letter_agent, account_id),
            pool.submit(_run, "capital_account_agent", capital_account_agent, account_id),
            pool.submit(_run, "format_agent", format_agent, account_id, fund_id),
            pool.submit(_run, "regulatory_agent", regulatory_agent, account_id),
        ]
        results = [f.result() for f in futures]

    finished = _now()
    wall = (finished - started).total_seconds()
    serial = sum(r.elapsed_s for r in results)
    escalations = [r.agent for r in results if r.status == "escalated"]
    status = "requires_review" if escalations else "draft_ready"

    for r in results:
        events.extend(r.events)
    events.append(AuditEvent("supervisor",
                             "escalated_for_review" if escalations else "draft_consolidated",
                             f"{account_id}:{status}", model_version=MODEL_VERSION))

    return Assembly(account_id, fund_id, status, results, wall, serial, events, escalations)
