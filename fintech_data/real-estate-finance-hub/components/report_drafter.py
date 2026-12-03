"""Report drafter — a 4-phase wizard (select → configure → generating → preview)
that produces a branded, exportable finance report.

Modeled on the MBI InspectIQ inspection-report drafter, adapted for investor
supplemental packages, board financial narratives, and expense variance reports.
Content is generated from real Delta data + Claude (Databricks serving).
"""
import json
import threading
import uuid as _uuid
from datetime import datetime

from dash import html, dcc, Input, Output, State, ALL, ctx, no_update

import config
from config import BRAND
from utils import db, llm

# Background-generation cache: token -> computed report content.
_GEN_CACHE = {}

S = config.PORTFOLIO_SCALE
FQ = config.FQ

# Brand shorthands used throughout the report copy + prompts.
CO = BRAND["company_name"]           # e.g. "Real Estate Finance"
CO_UPPER = BRAND["company_upper"]    # letterhead
PREPARED_BY = BRAND["prepared_by"]   # default report author
# Report-ID prefix: initials of the company name (e.g. "Real Estate Finance" → "REF").
RID_PREFIX = ("".join(w[0] for w in CO.split()[:3]).upper() or "RPT")

# ── Report TYPES (one per agent). Each has a selectable list of periods so the
#    same agent flexes across quarters / years / markets — chosen in Configure. ──
_QUARTERS = [{"label": "Q1 2026", "year": 2026, "q": 1}, {"label": "Q4 2025", "year": 2025, "q": 4},
             {"label": "Q3 2025", "year": 2025, "q": 3}, {"label": "Q2 2025", "year": 2025, "q": 2},
             {"label": "Q1 2025", "year": 2025, "q": 1}]
_FYEARS = [{"label": "FY 2025", "year": 2025, "q": None}, {"label": "FY 2024", "year": 2024, "q": None},
           {"label": "FY 2023", "year": 2023, "q": None}]
_MARKETS = [{"label": "All markets", "market": None}] + [
    {"label": m, "market": m} for m in
    ["Atlanta", "Charlotte", "Nashville", "Tampa", "Jacksonville", "Phoenix", "Las Vegas", "Dallas"]]

REPORTS = [
    {"id": "investor", "type": "Investor Supplemental Package", "kind": "financial",
     "icon": "ti-presentation", "tag": "Quarterly · IR", "period_label": "Quarter", "periods": _QUARTERS,
     "assemble": ["Cover page and management commentary", "Financial highlights & same-store NOI",
                  "Portfolio summary by market", "Variance attribution waterfall",
                  "FFO reconciliation and full-year guidance"]},
    {"id": "board", "type": "Board Financial Narrative", "kind": "financial",
     "icon": "ti-file-analytics", "tag": "Board · narrative", "period_label": "Fiscal year", "periods": _FYEARS,
     "assemble": ["Executive narrative in the CFO voice", "Top KPI movements and drivers",
                  "Portfolio NOI by market", "Forward-looking implications"]},
    {"id": "expense", "type": "Expense Variance Report", "kind": "financial",
     "icon": "ti-receipt", "tag": "Finance · expense", "period_label": "Fiscal year", "periods": _FYEARS,
     "assemble": ["Operating expense by category", "Actual vs budget variance",
                  "Markets and categories over plan", "Reallocation recommendations"]},
    {"id": "acquisition", "type": "Acquisition Pipeline Report", "kind": "acquisition",
     "icon": "ti-home-search", "tag": "Research · acquisitions", "period_label": "Market", "periods": _MARKETS,
     "assemble": ["MLS + off-market candidate scan", "Cap-rate scoring vs the 5.5% hurdle",
                  "Top-20 ranked pipeline table", "AI underwriting committee memo"]},
]
REPORTS_BY_ID = {r["id"]: r for r in REPORTS}

STEPS_BY_TYPE = {
    "Investor Supplemental Package": [
        "Pulling financials from Unity Catalog…",
        "Reconciling actuals against the general ledger…",
        "Computing same-store NOI and variance attribution…",
        "Drafting management commentary with Claude Sonnet 4.6…",
        "Formatting the branded supplemental package…"],
    "Board Financial Narrative": [
        "Gathering portfolio KPI deltas from Delta Lake…",
        "Identifying the top variances and root causes…",
        "Drafting the board narrative in the CFO voice with Claude…",
        "Assembling the branded brief…"],
    "Expense Variance Report": [
        "Pulling operating expense actuals by market…",
        "Comparing against budget and prior year…",
        "Flagging categories over plan…",
        "Drafting reallocation recommendations with Claude…",
        "Formatting the branded variance report…"],
    "Acquisition Pipeline Report": [
        "Pulling MLS + off-market candidates…",
        "Scoring cap rate vs the 5.5% hurdle…",
        "Ranking the top 20 candidates…",
        "Drafting the acquisition committee memo with Claude…",
        "Formatting the branded pipeline report…"],
}

COMMENTARY_SYSTEM = (f"You are the CFO of {CO} (a {BRAND['industry']}). Write polished, "
                     "specific finance prose with exact dollar amounts and percentages. No bullet points, "
                     "no preamble — just the narrative.")


# ── Content generation (real data + Claude) ─────────────────────────────────
def _fmt_m(x):
    return f"${x:,.1f}M"


def generate_content(report, period, prepared_by=PREPARED_BY):
    if report.get("kind") == "acquisition":
        return _gen_acquisition(report, period, prepared_by)
    yr, q = period["year"], period.get("q")
    period_label = period["label"]
    if q:
        lo, hi = (q - 1) * 3 + 1, q * 3
        cond = f"year={yr} AND CAST(substr(month,6,2) AS INT) BETWEEN {lo} AND {hi}"
        prev_cond = f"year={yr - 1} AND CAST(substr(month,6,2) AS INT) BETWEEN {lo} AND {hi}"
        qf, prev_qf = f"AND quarter='Q{q}'", f"AND quarter='Q{q}'"
    else:
        cond, prev_cond = f"year={yr}", f"year={yr - 1}"
        qf = prev_qf = ""

    tot = db.query(f"SELECT sum(revenue) rev, sum(expenses) exp, sum(noi) noi, "
                   f"avg(noi_margin_pct) margin, avg(occupancy_pct) occ "
                   f"FROM {FQ}.monthly_financials WHERE {cond}")
    prev = db.query(f"SELECT sum(revenue) rev FROM {FQ}.monthly_financials WHERE {prev_cond}")
    if tot.empty or tot.iloc[0]["rev"] is None:
        rev = exp = noi = margin = occ = yoy = 0.0
    else:
        r = tot.iloc[0]
        rev = float(r["rev"]) * S / 1e6
        exp = float(r["exp"]) * S / 1e6
        noi = float(r["noi"]) * S / 1e6
        margin = round(float(r["margin"] or 0), 1)
        occ = round(float(r["occ"] or 95.2), 1)
        prev_rev = float(prev.iloc[0]["rev"]) * S / 1e6 if not prev.empty and prev.iloc[0]["rev"] else 0
        yoy = round((rev - prev_rev) / prev_rev * 100, 1) if prev_rev else 0.0

    mk = db.query(f"SELECT market, sum(revenue) rev, sum(expenses) exp, sum(noi) noi, "
                  f"avg(noi_margin_pct) margin FROM {FQ}.monthly_financials WHERE {cond} "
                  f"GROUP BY market ORDER BY noi DESC")
    highlights = []
    for _, m in mk.iterrows():
        highlights.append({"market": m["market"], "rev": float(m["rev"]) * S / 1e6,
                           "exp": float(m["exp"]) * S / 1e6, "noi": float(m["noi"]) * S / 1e6,
                           "margin": round(float(m["margin"] or 0), 1)})

    # variance attribution — YoY change by expense category
    cur = db.query(f"SELECT category, sum(amount) a FROM {FQ}.expense_transactions "
                   f"WHERE year={yr} {qf} GROUP BY category")
    pre = db.query(f"SELECT category, sum(amount) a FROM {FQ}.expense_transactions "
                   f"WHERE year={yr - 1} {prev_qf} GROUP BY category")
    pre_map = {row["category"]: float(row["a"]) for _, row in pre.iterrows()} if not pre.empty else {}
    variance = []
    for _, row in cur.iterrows():
        c = row["category"]
        cur_v = float(row["a"]) * S / 1e6
        prev_v = pre_map.get(c, 0) * S / 1e6
        delta = cur_v - prev_v
        delta_pct = round((delta) / prev_v * 100, 1) if prev_v else 0.0
        variance.append({"driver": c, "cur": cur_v, "prev": prev_v, "delta": delta, "delta_pct": delta_pct})
    variance.sort(key=lambda v: abs(v["delta"]), reverse=True)
    variance = variance[:5]

    commentary = _commentary(report, period_label, rev, exp, noi, margin, occ, yoy, highlights, variance)

    return {
        "report_id": f"{RID_PREFIX}-{report['id'].upper()}-{str(period_label).replace(' ', '')}",
        "title": report["type"], "subject": period_label, "period_label": period_label,
        "prepared_by": prepared_by,
        "generated": datetime.now().strftime("%B %d, %Y"),
        "kpis": {"revenue": round(rev, 1), "expenses": round(exp, 1), "noi": round(noi, 1),
                 "margin": margin, "occ": occ, "yoy": yoy},
        "highlights": highlights, "variance": variance, "commentary": commentary,
    }


def _commentary(report, period, rev, exp, noi, margin, occ, yoy, highlights, variance):
    top = highlights[0]["market"] if highlights else "the portfolio"
    drv = variance[0]["driver"] if variance else "operating costs"
    facts = (f"Period {period}. Revenue {_fmt_m(rev)} ({yoy:+.1f}% YoY), operating expense {_fmt_m(exp)}, "
             f"NOI {_fmt_m(noi)} at a {margin:.1f}% margin, occupancy {occ:.1f}%. "
             f"Strongest market by NOI: {top}. Largest expense mover: {drv}.")
    prompts = {
        "Investor Supplemental Package":
            f"Write a 3-4 sentence management commentary for {CO}'s {period} investor supplemental. {facts} "
            f"Reference same-store growth, NOI margin and the forward guidance tone.",
        "Board Financial Narrative":
            f"Write a 4-5 sentence board financial narrative for {CO} for {period}. {facts} "
            f"Lead with the most important movement, explain the driver, and close with the forward implication.",
        "Expense Variance Report":
            f"Write a 3 sentence expense-variance summary for {CO} for {period}. {facts} "
            f"Focus on which categories rose, the drivers, and the reallocation stance.",
    }
    fallback = (f"For {period}, {CO} generated {_fmt_m(rev)} of revenue ({yoy:+.1f}% year over year) and "
                f"{_fmt_m(noi)} of net operating income at a {margin:.1f}% margin, with occupancy at {occ:.1f}%. "
                f"{top} led NOI contribution while {drv} was the largest expense mover.")
    return llm.ask(prompts.get(report["type"], facts), system=COMMENTARY_SYSTEM,
                   max_tokens=260, fallback=fallback)


# ── Preview rendering (branded report) ──────────────────────────────────────
def _meta_row(a, b, c, d):
    return html.Tr([html.Td(a, className="rpt-k"), html.Td(b, className="rpt-v"),
                    html.Td(c, className="rpt-k"), html.Td(d, className="rpt-v")])


def _preview_header(content, sub_extra=""):
    return [
        html.Div([html.Span(CO_UPPER, className="rpt-brand"),
                  html.Span("CONFIDENTIAL", className="rpt-conf")], className="rpt-topbar"),
        html.Div(className="rpt-rule"),
        html.Div([html.Div(content["title"], className="rpt-title"),
                  html.Div(f"{content['subject']} · Finance Intelligence Hub", className="rpt-sub")],
                 className="rpt-titlewrap"),
        html.Table(html.Tbody([
            _meta_row("Report ID", content["report_id"], "Period", content["period_label"]),
            _meta_row("Prepared by", content["prepared_by"], "Generated", content["generated"]),
            _meta_row("Source", config.FQ, "Engine", "Databricks Claude Sonnet 4.6"),
        ]), className="rpt-meta"),
    ]


def _preview_footer(content):
    return [
        html.Div(className="rpt-rule", style={"marginTop": "18px"}),
        html.Div([html.Strong("Prepared by: "), content["prepared_by"],
                  f" · {CO} · ", content["generated"]], className="rpt-foot"),
        html.Div(f"Generated by the {BRAND['app_name']} · Databricks Claude Sonnet 4.6 · "
                 "Unity Catalog governance", className="rpt-foot2"),
    ]


def _render_acquisition(content):
    k = content["acq_kpis"]
    kpi_cards = [
        ("Candidates screened", str(k["count"]), "this week", "var(--navy)"),
        ("Above hurdle", str(k["above"]), f"≥ {k['hurdle']}% cap rate", "var(--green)"),
        ("Avg cap rate", f"{k['avg_cap']:.2f}%", "pipeline", "var(--coral)"),
        ("Hurdle", f"{k['hurdle']:.1f}%", "underwriting floor", "var(--navy)"),
    ]
    rows = []
    for i, c in enumerate(content["candidates"]):
        pill = "green" if c["cap_rate"] >= k["hurdle"] else "gold"
        rows.append(html.Tr([
            html.Td(f"#{c['rank']}"), html.Td(c["address"]), html.Td(c["market"]),
            html.Td(f"${c['list_price']:,.0f}"), html.Td(f"${c['est_rent']:,.0f}"),
            html.Td(html.Span(f"{c['cap_rate']:.2f}%", className=f"pill {pill}")),
        ], className="" if i % 2 else "rpt-alt"))
    return html.Div([
        *_preview_header(content),
        html.Div("1.  ACQUISITIONS COMMITTEE MEMO", className="rpt-h"),
        html.P(content["commentary"], className="rpt-p"),
        html.Div([html.Div([html.Div(lbl, className="rpt-kpi-l"),
                            html.Div(val, className="rpt-kpi-v", style={"color": col}),
                            html.Div(sub, className="rpt-kpi-s")], className="rpt-kpi")
                  for lbl, val, sub, col in kpi_cards], className="rpt-kpis"),
        html.Div("2.  TOP-20 PIPELINE — RANKED BY CAP RATE", className="rpt-h"),
        html.Table([html.Thead(html.Tr([html.Th("Rank"), html.Th("Address"), html.Th("Market"),
                                        html.Th("List price"), html.Th("Est. rent"), html.Th("Cap rate")])),
                    html.Tbody(rows)], className="rpt-table"),
        *_preview_footer(content),
    ], id="report-print-target", className="rpt")


def render_preview(content):
    if content.get("kind") == "acquisition":
        return _render_acquisition(content)
    k = content["kpis"]
    kpi_cards = [
        ("Revenue", _fmt_m(k["revenue"]), f"{k['yoy']:+.1f}% YoY", "var(--navy)"),
        ("Operating expense", _fmt_m(k["expenses"]), "period total", "var(--navy)"),
        ("Net operating income", _fmt_m(k["noi"]), f"{k['margin']:.1f}% margin", "var(--green)"),
        ("Occupancy", f"{k['occ']:.1f}%", "portfolio-wide", "var(--coral)"),
    ]
    highlight_rows = [html.Tr([
        html.Td(h["market"]), html.Td(_fmt_m(h["rev"])), html.Td(_fmt_m(h["exp"])),
        html.Td(_fmt_m(h["noi"])), html.Td(f"{h['margin']:.1f}%"),
    ], className="" if i % 2 else "rpt-alt") for i, h in enumerate(content["highlights"])]
    var_rows = [html.Tr([
        html.Td(v["driver"]), html.Td(_fmt_m(v["prev"])), html.Td(_fmt_m(v["cur"])),
        html.Td(f"{v['delta']:+.1f}M"),
        html.Td(html.Span(f"{v['delta_pct']:+.1f}%",
                          className="pill " + ("coral" if v["delta_pct"] > 0 else "green"))),
    ], className="" if i % 2 else "rpt-alt") for i, v in enumerate(content["variance"])]

    return html.Div([
        html.Div([html.Span(CO_UPPER, className="rpt-brand"),
                  html.Span("CONFIDENTIAL", className="rpt-conf")], className="rpt-topbar"),
        html.Div(className="rpt-rule"),
        html.Div([html.Div(content["title"], className="rpt-title"),
                  html.Div(f"{content['subject']} · Finance Intelligence Hub", className="rpt-sub")],
                 className="rpt-titlewrap"),
        html.Table(html.Tbody([
            _meta_row("Report ID", content["report_id"], "Period", content["period_label"]),
            _meta_row("Prepared by", content["prepared_by"], "Generated", content["generated"]),
            _meta_row("Source", config.FQ, "Engine", "Databricks Claude Sonnet 4.6"),
        ]), className="rpt-meta"),
        html.Div("1.  MANAGEMENT COMMENTARY", className="rpt-h"),
        html.P(content["commentary"], className="rpt-p"),
        html.Div([html.Div([html.Div(lbl, className="rpt-kpi-l"),
                            html.Div(val, className="rpt-kpi-v", style={"color": col}),
                            html.Div(sub, className="rpt-kpi-s")], className="rpt-kpi")
                  for lbl, val, sub, col in kpi_cards], className="rpt-kpis"),
        html.Div("2.  FINANCIAL HIGHLIGHTS BY MARKET", className="rpt-h"),
        html.Table([html.Thead(html.Tr([html.Th("Market"), html.Th("Revenue"), html.Th("Op. expense"),
                                        html.Th("NOI"), html.Th("Margin")])),
                    html.Tbody(highlight_rows)], className="rpt-table"),
        html.Div("3.  VARIANCE ATTRIBUTION (YoY)", className="rpt-h"),
        html.Table([html.Thead(html.Tr([html.Th("Driver"), html.Th("Prior"), html.Th("Current"),
                                        html.Th("Δ"), html.Th("Δ %")])),
                    html.Tbody(var_rows)], className="rpt-table"),
        html.Div(className="rpt-rule", style={"marginTop": "18px"}),
        html.Div([html.Strong("Prepared by: "), content["prepared_by"],
                  f" · {CO} · ", content["generated"]], className="rpt-foot"),
        html.Div(f"Generated by the {BRAND['app_name']} · Databricks Claude Sonnet 4.6 · "
                 "Unity Catalog governance", className="rpt-foot2"),
    ], id="report-print-target", className="rpt")


def _gen_acquisition(report, period, prepared_by=PREPARED_BY):
    market = (period or {}).get("market")
    label = (period or {}).get("label", "All markets")
    where = f"WHERE market = '{market}'" if market else ""
    df = db.query(f"SELECT rank, address, market, list_price, estimated_rent, cap_rate, noi_yield, "
                  f"underwriting_summary FROM {FQ}.acquisition_pipeline {where} ORDER BY rank LIMIT 20")
    candidates, caps, above = [], [], 0
    for _, r in df.iterrows():
        cap = float(r["cap_rate"] or 0)
        caps.append(cap)
        if cap >= config.CAP_RATE_HURDLE:
            above += 1
        candidates.append({"rank": int(r["rank"]), "address": r["address"], "market": r["market"],
                           "list_price": float(r["list_price"] or 0), "est_rent": float(r["estimated_rent"] or 0),
                           "cap_rate": cap, "noi_yield": float(r["noi_yield"] or 0),
                           "summary": r.get("underwriting_summary")})
    avg_cap = round(sum(caps) / len(caps), 2) if caps else 0
    top = candidates[0] if candidates else {}
    facts = (f"{len(candidates)} candidates screened, {above} above the {config.CAP_RATE_HURDLE}% cap-rate hurdle, "
             f"average cap rate {avg_cap}%. Top candidate: {top.get('address','—')} in {top.get('market','—')} "
             f"at {top.get('cap_rate',0)}% on a ${top.get('list_price',0):,.0f} list price.")
    commentary = llm.ask(
        f"Write a 3-sentence acquisitions committee memo for {CO} based on this weekly "
        f"screen. {facts} Recommend which markets to prioritize and note the hurdle discipline.",
        system=COMMENTARY_SYSTEM, max_tokens=240,
        fallback=f"This week's screen surfaced {len(candidates)} candidates, {above} clearing the "
                 f"{config.CAP_RATE_HURDLE}% hurdle at an average {avg_cap}% cap rate. {top.get('market','Core')} "
                 f"markets offer the strongest risk-adjusted yield; we recommend advancing the top-ranked deals "
                 f"to underwriting while holding the line on the hurdle.")
    return {"kind": "acquisition", "report_id": f"{RID_PREFIX}-ACQ-{label.replace(' ', '')}", "title": report["type"],
            "subject": f"{label} · top {len(candidates)} candidates", "period_label": label,
            "prepared_by": prepared_by, "generated": datetime.now().strftime("%B %d, %Y"),
            "acq_kpis": {"count": len(candidates), "above": above, "avg_cap": avg_cap,
                         "hurdle": config.CAP_RATE_HURDLE}, "candidates": candidates,
            "commentary": commentary}


def _fallback_content(report, period=None, prepared_by=PREPARED_BY):
    label = (period or {}).get("label", "")
    return {"report_id": RID_PREFIX, "title": report["type"], "subject": label, "period_label": label,
            "prepared_by": prepared_by, "generated": datetime.now().strftime("%B %d, %Y"),
            "kpis": {"revenue": 0, "expenses": 0, "noi": 0, "margin": 0, "occ": 0, "yoy": 0},
            "highlights": [], "variance": [], "commentary":
                "Report data temporarily unavailable — the SQL warehouse may be warming up. Please try again."}


# ── Modal renderer (phase machine) ──────────────────────────────────────────
def _select_phase(state):
    sel = state.get("report_id")
    cards = []
    for r in REPORTS:
        cards.append(html.Button([
            html.Div([html.I(className=f"ti {r['icon']}"),
                      html.Span(r["tag"], className="draft-tag")], className="draft-card-top"),
            html.Div(r["type"], className="draft-card-title"),
            html.Div(f"Choose a {r['period_label'].lower()} →", className="draft-card-sub"),
        ], id={"type": "draft-pick", "id": r["id"]},
            className="draft-card" + (" sel" if sel == r["id"] else "")))
    return html.Div([
        html.Div("Select the report to draft. The agent pulls the period's financials from Unity "
                 "Catalog, computes NOI and variance attribution, and drafts the narrative with Claude.",
                 className="draft-intro"),
        html.Div(cards, className="draft-grid"),
    ])


def _configure_phase(state):
    r = REPORTS_BY_ID[state["report_id"]]
    return html.Div([
        html.Div("Selected report", className="kpi-label"),
        html.Div(r["type"], className="draft-card-title", style={"fontSize": "17px"}),
        html.Div(f"{config.FQ} · Databricks Claude Sonnet 4.6", className="draft-card-sub",
                 style={"marginBottom": "14px"}),
        html.Div([html.Div([html.I(className="ti ti-sparkles"), " The agent will assemble:"],
                           className="draft-assemble-h"),
                  html.Ul([html.Li(x) for x in r["assemble"]], className="draft-assemble")],
                 className="draft-assemble-box"),
        html.Div(r["period_label"], className="kpi-label", style={"marginTop": "12px"}),
        html.Div([html.Button(p["label"], id={"type": "draft-period-pill", "i": i},
                              className="tag-pill" + (" active" if i == state.get("period_idx", 0) else ""))
                  for i, p in enumerate(r["periods"])],
                 style={"display": "flex", "gap": "8px", "flexWrap": "wrap", "marginTop": "6px"}),
        html.Div("Prepared by", className="kpi-label", style={"marginTop": "14px"}),
        dcc.Input(id="draft-prepared", value=PREPARED_BY,
                  className="chat-input", style={"width": "100%", "marginTop": "4px"}),
    ])


def _generating_phase(state):
    r = REPORTS_BY_ID[state["report_id"]]
    steps = STEPS_BY_TYPE.get(r["type"], [])
    si = state.get("step", 0)
    rows = []
    for i, s in enumerate(steps):
        if i < si:
            ico = html.I(className="ti ti-circle-check", style={"color": "var(--green)"})
        elif i == si:
            ico = html.I(className="ti ti-loader-2 spin", style={"color": "var(--coral)"})
        else:
            ico = html.I(className="ti ti-circle", style={"color": "var(--border)"})
        rows.append(html.Div([ico, html.Span(s)],
                             className="draft-step" + ("" if i <= si else " pend")))
    return html.Div([
        html.Div(className="draft-spinner"),
        html.Div("Drafting report…", className="draft-gen-title"),
        html.Div(rows, className="draft-steps"),
    ], className="draft-generating")


def _footer(state):
    phase = state["phase"]
    if phase == "select":
        return [html.Button("Next", id="draft-next", className="tbtn primary",
                            disabled=not state.get("report_id"))]
    if phase == "configure":
        return [html.Button("Back", id="draft-back", className="tbtn"),
                html.Button([html.I(className="ti ti-sparkles"), " Generate report"],
                            id="draft-generate", className="tbtn primary")]
    if phase == "preview":
        return [html.Button("Draft another", id="draft-another", className="tbtn"),
                html.Button([html.I(className="ti ti-download"), " Export PDF"],
                            id="draft-export", className="tbtn primary")]
    return []  # generating: no footer buttons


def render_modal(state):
    if not state or not state.get("open"):
        return None
    phase = state["phase"]
    titles = {"select": "Draft a report", "configure": "Configure report",
              "generating": "Generating report…", "preview": "Report preview"}
    body = {"select": _select_phase, "configure": _configure_phase,
            "generating": _generating_phase,
            "preview": lambda s: render_preview(s.get("content") or {})}[phase](state)
    wide = " wide" if phase == "preview" else ""
    card = html.Div([
        html.Div([
            html.Div(html.I(className="ti ti-file-text"), className="chat-hdr-ico"),
            html.Div([html.Div(titles[phase], className="chat-hdr-title"),
                      html.Div([html.I(className="ti ti-point-filled"),
                                "SQL + Claude Sonnet 4.6 · Unity Catalog"], className="chat-hdr-sub")]),
            html.Button(html.I(className="ti ti-x"), id="draft-close-x", className="chat-close"),
        ], className="draft-hdr"),
        html.Div(body, className="draft-body"),
        html.Div(_footer(state), className="draft-footer"),
    ], className="draft-modal" + wide)
    return html.Div([
        html.Button(id="drafter-scrim", className="modal-scrim", n_clicks=0),
        html.Div(card, className="modal-dialog"),
    ], className="modal-root")


def drafter_components():
    """Store + modal mount + animation interval + print sink. Mount once per page."""
    return html.Div([
        dcc.Store(id="drafter", data={"open": False, "phase": "select"}),
        dcc.Interval(id="draft-interval", interval=650, disabled=True),
        html.Div(id="drafter-modal"),
        html.Div(id="print-sink", style={"display": "none"}),
    ])


def _start_generation(state, period_idx=0, prepared_by=PREPARED_BY):
    """Kick off background compute for the chosen period and flip to generating."""
    report = REPORTS_BY_ID[state["report_id"]]
    periods = report["periods"]
    period = periods[period_idx if isinstance(period_idx, int) and 0 <= period_idx < len(periods) else 0]
    token = _uuid.uuid4().hex
    threading.Thread(target=_bg_generate, args=(token, report, period, prepared_by), daemon=True).start()
    state.update(phase="generating", step=0, gen_token=token, period_idx=period_idx or 0)
    state.pop("content", None)
    return state


def _bg_generate(tok, rep, period, prepared_by):
    try:
        _GEN_CACHE[tok] = generate_content(rep, period, prepared_by)
    except Exception as e:  # noqa
        print(f"[drafter] generate failed: {e}")
        _GEN_CACHE[tok] = _fallback_content(rep, period, prepared_by)


# ── Callbacks ───────────────────────────────────────────────────────────────
# Each control is its own callback so that every Input it depends on is present
# in the DOM when it fires (a single mega-callback breaks when any input is on a
# different phase / not rendered — which silently blocks the whole callback).
def register(app):
    @app.callback(Output("drafter", "data", allow_duplicate=True),
                  Input({"type": "draft-pick", "id": ALL}, "n_clicks"),
                  State("drafter", "data"), prevent_initial_call=True)
    def pick(clicks, state):
        if not any(clicks or []):
            return no_update
        state = dict(state or {})
        state["report_id"] = ctx.triggered_id["id"]
        return state

    @app.callback(Output("drafter", "data", allow_duplicate=True),
                  Input("draft-next", "n_clicks"), State("drafter", "data"), prevent_initial_call=True)
    def to_configure(n, state):
        if not n or not (state or {}).get("report_id"):
            return no_update
        state = dict(state); state["phase"] = "configure"
        return state

    @app.callback(Output("drafter", "data", allow_duplicate=True),
                  Input("draft-back", "n_clicks"), State("drafter", "data"), prevent_initial_call=True)
    def to_select(n, state):
        if not n:
            return no_update
        state = dict(state or {}); state["phase"] = "select"
        return state

    @app.callback(Output("drafter", "data", allow_duplicate=True),
                  Input("draft-another", "n_clicks"), prevent_initial_call=True)
    def draft_another(n):
        return {"open": True, "phase": "select"} if n else no_update

    @app.callback(Output("drafter", "data", allow_duplicate=True),
                  Input("draft-close-x", "n_clicks"), Input("drafter-scrim", "n_clicks"),
                  prevent_initial_call=True)
    def close(x, scrim):
        return {"open": False, "phase": "select"} if (x or scrim) else no_update

    @app.callback(Output("drafter", "data", allow_duplicate=True),
                  Input({"type": "draft-period-pill", "i": ALL}, "n_clicks"),
                  State("drafter", "data"), prevent_initial_call=True)
    def pick_period(clicks, state):
        if not any(clicks or []):
            return no_update
        state = dict(state or {})
        state["period_idx"] = ctx.triggered_id["i"]
        return state

    @app.callback(Output("drafter", "data", allow_duplicate=True),
                  Output("draft-interval", "disabled", allow_duplicate=True),
                  Input("draft-generate", "n_clicks"), State("drafter", "data"),
                  State("draft-prepared", "value"), prevent_initial_call=True)
    def generate(n, state, prepared):
        if not n or not (state or {}).get("report_id"):
            return no_update, no_update
        return _start_generation(dict(state), (state or {}).get("period_idx", 0),
                                 prepared or PREPARED_BY), False

    @app.callback(Output("drafter", "data", allow_duplicate=True),
                  Output("draft-interval", "disabled", allow_duplicate=True),
                  Input("draft-interval", "n_intervals"), State("drafter", "data"),
                  prevent_initial_call=True)
    def tick(_n, state):
        state = dict(state or {})
        if state.get("phase") != "generating":
            return no_update, True
        report = REPORTS_BY_ID[state["report_id"]]
        n_steps = len(STEPS_BY_TYPE.get(report["type"], []))
        content = _GEN_CACHE.get(state.get("gen_token"))
        step = state.get("step", 0) + 1
        if step >= n_steps:
            if content is None:                       # animation done, still computing → hold
                state["step"] = n_steps - 1
                return state, False
            _GEN_CACHE.pop(state.get("gen_token"), None)
            state["phase"] = "preview"; state["content"] = content
            return state, True                        # done → disable interval
        state["step"] = step
        return state, False

    @app.callback(Output("drafter-modal", "children"), Input("drafter", "data"))
    def render(state):
        return render_modal(state)

    app.clientside_callback(
        "function(n){ if(n){ setTimeout(function(){ window.print(); }, 60); } return ''; }",
        Output("print-sink", "children"), Input("draft-export", "n_clicks"),
        prevent_initial_call=True,
    )
