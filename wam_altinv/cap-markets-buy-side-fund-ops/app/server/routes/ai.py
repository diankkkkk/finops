"""AI endpoints: Claude-powered fund-operations narratives via the Databricks
Foundation Model API. Covers the floating assistant (portfolio-summary), break
root-cause explanations, attribution narratives, and NAV-pack narratives.
"""

import logging
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional
from server.routes._shared import (
    stream_llm_chat, stream_llm_response, run_query, FQ,
    BRAND_NAME, BRAND_PARENT, AI_MODELS,
)

logger = logging.getLogger(__name__)

router = APIRouter()

SSE_HEADERS = {"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"}

SYSTEM_PREAMBLE = (
    f"You are the AI Fund Operations Assistant at {BRAND_NAME}, a multi-strategy "
    "alternative asset manager (~$85B AUM across 12 funds spanning global equity, "
    "long/short, private credit, distressed debt, real estate, infrastructure, buyout, "
    "growth equity, EM debt, investment grade, multi-strategy, and event-driven).\n\n"
    "You support the CFO and Head of Fund Operations. Your domain is NAV integrity: "
    "daily NAV calculation and its lineage to source systems (pricing vendors, custodians, "
    "accounting systems), reconciliation between the firm's internal NAV and the custodian's "
    "independent NAV, AI-driven break detection/classification/resolution, performance "
    "attribution (allocation/selection/interaction effects vs benchmark), and audit-ready "
    "NAV pack generation with four-eyes approval. Custodians: State Street, BNY Mellon, "
    "Northern Trust, Citco. Accounting systems: Geneva, SimCorp, Charles River.\n\n"
)

RESPONSE_STYLE = (
    "Give concise, data-backed answers. Use ## for headers and - for bullets. "
    "Reference specific fund names, basis-point figures, break types, and dollar amounts. "
    "Keep initial responses to 3-5 bullets; expand only if asked."
)


@router.get("/ai-models")
async def get_ai_models():
    return [{"id": k, **v} for k, v in AI_MODELS.items()]


# ---------------------------------------------------------------------------
# Floating portfolio assistant (used by CockpitChatBar)
# ---------------------------------------------------------------------------

class PortfolioChatRequest(BaseModel):
    kpis: Optional[dict] = None
    funds: Optional[list] = None
    risk_alerts: Optional[list] = None   # reused by CockpitChatBar as the break list
    messages: Optional[list] = None


def _format_ops_context(kpis: dict, funds: list, breaks: list) -> str:
    parts = []
    if kpis:
        parts.append("Fund Operations KPIs:")
        if kpis.get("total_nav") is not None:
            parts.append(f"  Total NAV: ${kpis['total_nav']/1e9:.1f}B across {kpis.get('fund_count', 0)} funds")
        if kpis.get("nav_reconciled_pct") is not None:
            parts.append(f"  NAV reconciled (clean): {kpis['nav_reconciled_pct']:.0f}%")
        if kpis.get("open_breaks") is not None:
            parts.append(f"  Open breaks: {kpis['open_breaks']} ({kpis.get('escalated_breaks', 0)} escalated, {kpis.get('material_open', 0)} material)")
        if kpis.get("machine_resolution_pct") is not None:
            parts.append(f"  Machine-driven resolution rate: {kpis['machine_resolution_pct']:.0f}%")
    if funds:
        parts.append(f"\nFunds ({len(funds)}):")
        for f in funds[:12]:
            parts.append(
                f"  - {f.get('fund_name','')} ({f.get('strategy','')}): "
                f"NAV ${f.get('nav_usd',0)/1e9:.2f}B, "
                f"custodian diff {f.get('nav_diff_bps',0):+.1f}bps, "
                f"{f.get('open_breaks',0)} open breaks, status={f.get('recon_status','')}"
            )
    if breaks:
        parts.append("\nNotable breaks:")
        for b in breaks[:8]:
            parts.append(
                f"  - {b.get('fund_name','')}: {b.get('break_type','')} "
                f"${b.get('amount_usd',0):,.0f} ({b.get('status','')}, {b.get('severity','')})"
            )
    return "\n".join(parts)


@router.post("/portfolio-summary")
async def portfolio_summary(req: PortfolioChatRequest):
    """Stream a fund-operations summary or follow-up chat response."""
    messages = req.messages or []
    ctx = _format_ops_context(req.kpis or {}, req.funds or [], req.risk_alerts or [])
    system_prompt = SYSTEM_PREAMBLE + RESPONSE_STYLE + "\n\nFund Operations Data:\n" + ctx

    if not messages:
        messages_to_send = [{"role": "user", "content": (
            "Summarize the state of fund operations this morning. Use "
            "## NAV Integrity, ## Reconciliation Breaks, ## Attention Required, ## Recommended Actions."
        )}]
    else:
        messages_to_send = [{"role": m.get("role", "user"), "content": m.get("content", "")} for m in messages]

    llm_messages = [{"role": "system", "content": system_prompt}] + messages_to_send
    return StreamingResponse(stream_llm_chat(llm_messages, max_tokens=800),
                             media_type="text/event-stream", headers=SSE_HEADERS)


# ---------------------------------------------------------------------------
# Morning Brief — tight executive summary for the start of the day
# ---------------------------------------------------------------------------

class MorningBriefRequest(BaseModel):
    kpis: Optional[dict] = None
    funds: Optional[list] = None
    breaks: Optional[list] = None   # most material open/escalated breaks to action


@router.post("/morning-brief")
async def morning_brief(req: MorningBriefRequest):
    """Stream a tight, action-oriented morning brief for the CFO / Head of Ops."""
    ctx = _format_ops_context(req.kpis or {}, req.funds or [], req.breaks or [])
    system_prompt = (
        SYSTEM_PREAMBLE
        + "It is the start of the business day. Produce a TIGHT morning brief — an "
        "executive at-a-glance the CFO reads in under a minute. Be specific and "
        "action-oriented; lead with what is most material.\n\n"
        "Format exactly two sections and nothing else:\n"
        "## What's happening\n"
        "2-3 crisp sentences on NAV integrity, reconciliation health, and the overall "
        "state of the book this morning (cite total NAV, variance in bps, and the open/"
        "escalated break counts).\n"
        "## Needs action today\n"
        "3-5 bullets, most material or escalated first. For each, name the fund, the "
        "break type, the dollar amount, and the single next step. Keep each bullet to one line.\n\n"
        "Do not add other sections, preamble, or a closing. Keep the whole brief short."
        + "\n\nFund Operations Data:\n" + ctx
    )
    messages_to_send = [{"role": "user", "content": "Give me my morning brief."}]
    llm_messages = [{"role": "system", "content": system_prompt}] + messages_to_send
    # Budget is generous so reasoning models (e.g. GPT-OSS) have room for their
    # chain-of-thought before the answer; the prompt keeps the visible brief tight.
    return StreamingResponse(stream_llm_chat(llm_messages, max_tokens=1500),
                             media_type="text/event-stream", headers=SSE_HEADERS)


# ---------------------------------------------------------------------------
# NAV calculation explanation (Scene 1 — NAV Calculation tab)
# ---------------------------------------------------------------------------

class NavExplainRequest(BaseModel):
    fund_name: Optional[str] = None
    as_of_date: Optional[str] = None
    nav_usd: Optional[float] = None
    custodian_nav_usd: Optional[float] = None
    nav_diff_bps: Optional[float] = None
    nav_per_share: Optional[float] = None
    components: Optional[list] = None  # [{component_name, component_type, value_usd, source_name, source_kind}]


@router.post("/nav-calc/explain")
async def explain_nav(req: NavExplainRequest):
    """Stream an explanation of how a fund's NAV builds up + the custodian variance."""
    lines = [f"Fund: {req.fund_name or ''}"]
    if req.as_of_date:
        lines.append(f"As-of business date (point-in-time reconstruction): {req.as_of_date}")
    if req.nav_usd is not None:
        lines.append(f"Preliminary internal NAV: ${req.nav_usd/1e9:.3f}B")
    if req.custodian_nav_usd is not None:
        lines.append(f"Custodian independent NAV: ${req.custodian_nav_usd/1e9:.3f}B")
    if req.nav_diff_bps is not None:
        lines.append(f"Reconciliation variance: {req.nav_diff_bps:+.1f} bps")
    if req.nav_per_share is not None:
        lines.append(f"NAV per share: {req.nav_per_share:.4f}")
    if req.components:
        lines.append("Components (each valued from its source system):")
        for c in req.components:
            lines.append(
                f"  - {c.get('component_name','')} [{c.get('component_type','')}]: "
                f"${c.get('value_usd',0)/1e6:,.1f}M via {c.get('source_name','')} ({c.get('source_kind','')})"
            )
    ctx = "\n".join(lines)
    when = f"as of {req.as_of_date}" if req.as_of_date else "today"
    system_prompt = (
        SYSTEM_PREAMBLE
        + f"Explain, for the CFO, how this fund's NAV is built up {when} and why it differs from the "
        "custodian's independent NAV. Be specific and educational but concise. "
        "This is a point-in-time reconstruction from governed history (SEC 17a-4 / FINRA recordkeeping).\n\n"
        "Format with these sections and nothing else:\n"
        "## How the NAV builds up\n walk through the components (positions marked to market, accruals, "
        "cash) and how they sum to the preliminary NAV, naming the source system and valuation basis for each.\n"
        "## Reconciliation vs custodian\n explain the variance in bps, what typically drives a gap of this size, "
        "and whether it is within tolerance.\n"
        "Keep it tight — a few sentences per section.\n\n"
        "NAV data:\n" + ctx
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": "Explain this NAV calculation."},
    ]
    return StreamingResponse(stream_llm_chat(messages, max_tokens=900),
                             media_type="text/event-stream", headers=SSE_HEADERS)


# ---------------------------------------------------------------------------
# Break root-cause narrative (Scene 2)
# ---------------------------------------------------------------------------

class BreakChatRequest(BaseModel):
    break_data: Optional[dict] = None
    messages: Optional[list] = None


@router.post("/breaks/explain")
async def explain_break(req: BreakChatRequest):
    """Stream an AI explanation of a reconciliation break + resolution rationale."""
    b = req.break_data or {}
    messages = req.messages or []
    ctx = (
        f"\nBreak:\n"
        f"  Fund: {b.get('fund_name','')}\n"
        f"  Custodian: {b.get('custodian','')}\n"
        f"  Type: {b.get('break_type','')} (AI predicted: {b.get('predicted_type','')} @ {b.get('confidence',0):.0%} confidence)\n"
        f"  Amount: ${b.get('amount_usd',0):,.0f} ({'material' if b.get('is_material') else 'within tolerance'}, severity {b.get('severity','')})\n"
        f"  Status: {b.get('status','')}\n"
        f"  Root cause: {b.get('root_cause','')}\n"
        f"  Proposed resolution: {b.get('proposed_resolution','')}\n"
    )
    system_prompt = (
        SYSTEM_PREAMBLE + RESPONSE_STYLE + "\n\n"
        "The user is reviewing a specific reconciliation break. Explain in plain language "
        "what caused it, why the AI classification is (or isn't) trustworthy, the NAV impact, "
        "and whether the proposed resolution is sound.\n" + ctx
    )
    if not messages:
        messages_to_send = [{"role": "user", "content": "Explain this break and whether I should accept the proposed resolution."}]
    else:
        messages_to_send = [{"role": m.get("role", "user"), "content": m.get("content", "")} for m in messages]
    llm_messages = [{"role": "system", "content": system_prompt}] + messages_to_send
    return StreamingResponse(stream_llm_chat(llm_messages, max_tokens=600),
                             media_type="text/event-stream", headers=SSE_HEADERS)


# ---------------------------------------------------------------------------
# Attribution narrative (Scene 3)
# ---------------------------------------------------------------------------

class AttributionNarrativeRequest(BaseModel):
    attribution_data: Optional[dict] = None
    messages: Optional[list] = None


@router.post("/attribution/narrative")
async def attribution_narrative(req: AttributionNarrativeRequest):
    """Stream a plain-language explanation of a fund's performance attribution."""
    a = req.attribution_data or {}
    messages = req.messages or []
    sectors = a.get("sectors", [])
    sector_lines = "\n".join(
        f"  - {s.get('sector','')}: allocation {s.get('allocation_bps',0):+.1f}bps, "
        f"selection {s.get('selection_bps',0):+.1f}bps, total {s.get('total_bps',0):+.1f}bps"
        for s in sectors[:10]
    )
    ctx = (
        f"\nAttribution — {a.get('fund_name','')} vs {a.get('benchmark_name','')} ({a.get('period','')}):\n"
        f"  Portfolio return: {a.get('portfolio_return_pct',0):+.2f}%\n"
        f"  Benchmark return: {a.get('benchmark_return_pct',0):+.2f}%\n"
        f"  Active return: {a.get('active_bps',0):+.1f} bps\n"
        f"Sector effects:\n{sector_lines}\n"
    )
    system_prompt = (
        SYSTEM_PREAMBLE + RESPONSE_STYLE + "\n\n"
        "The user is an LP-facing CFO who needs to explain this fund's performance vs its "
        "benchmark in plain language. Lead with the headline active return, then the top 2-3 "
        "drivers (allocation vs selection), and note that attribution runs on the same governed "
        "dataset as NAV so there is no reconciliation gap.\n" + ctx
    )
    if not messages:
        messages_to_send = [{"role": "user", "content": "Explain this period's performance in plain language, as if answering an LP."}]
    else:
        messages_to_send = [{"role": m.get("role", "user"), "content": m.get("content", "")} for m in messages]
    llm_messages = [{"role": "system", "content": system_prompt}] + messages_to_send
    return StreamingResponse(stream_llm_chat(llm_messages, max_tokens=700),
                             media_type="text/event-stream", headers=SSE_HEADERS)


# ---------------------------------------------------------------------------
# NAV pack narrative (Scene 4)
# ---------------------------------------------------------------------------

class PackNarrativeRequest(BaseModel):
    pack_data: Optional[dict] = None


@router.post("/nav-pack/narrative")
async def nav_pack_narrative(req: PackNarrativeRequest):
    """Stream an executive narrative for a NAV pack (Scene 4 auto-generated summary)."""
    p = req.pack_data or {}
    change = float(p.get("final_nav_usd", 0)) - float(p.get("prior_nav_usd", 0))
    ctx = (
        f"\nNAV Pack — {p.get('fund_name','')} ({p.get('period','')}):\n"
        f"  Final NAV: ${float(p.get('final_nav_usd',0))/1e9:.3f}B (prior ${float(p.get('prior_nav_usd',0))/1e9:.3f}B, change ${change/1e6:+,.1f}M)\n"
        f"  NAV per share: {p.get('nav_per_share',0)}\n"
        f"  Breaks resolved this period: {p.get('breaks_resolved',0)}; open: {p.get('breaks_open',0)}\n"
        f"  Lineage sources: {p.get('lineage_source_count',0)}; NAV model: {p.get('model_version','')}\n"
        f"  Distribution: {', '.join(p.get('distribution_targets', []))}\n"
    )
    system_prompt = (
        SYSTEM_PREAMBLE +
        "Generate a concise, audit-ready executive summary for this month-end NAV pack. "
        "Cover: the NAV figure and month-over-month change, that every component is traceable "
        "to source, the reconciliation break disposition, and readiness for four-eyes sign-off "
        "and distribution. Keep it to 4-6 sentences, formal tone.\n" + ctx
    )
    return StreamingResponse(
        stream_llm_response(system_prompt, "Write the NAV pack executive summary.", max_tokens=500),
        media_type="text/event-stream", headers=SSE_HEADERS,
    )
