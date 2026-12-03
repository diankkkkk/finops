"""Agent Tools — InspectIQ-style tool grid for finance workflows.

Live tools (report drafter + acquisition screener) route through the report
drafter, which produces a branded, exportable PDF. Other tools open a
design-prototype modal. Every modal closes via its X or the backdrop.
"""
from dash import html, dcc, Input, Output, State, ALL, ctx, no_update

from config import BRAND
from components.topbar import topbar
from components.report_drafter import drafter_components

# kind: 'drafter' (opens report drafter → PDF), 'link' (navigate), 'proto' (prototype)
TOOLS = [
    {"name": "Investor Report Drafter", "tag": "Documents", "icon": "ti-presentation",
     "kind": "drafter", "report": "investor", "live": True,
     "desc": "Draft the investor supplemental for any quarter — management commentary, same-store NOI, "
             "variance attribution and guidance — from live Unity Catalog data, as an exportable PDF."},
    {"name": "Board Narrative Drafter", "tag": "Documents", "icon": "ti-file-analytics",
     "kind": "drafter", "report": "board", "live": True,
     "desc": "Generate a board-ready financial narrative in the CFO voice from Delta Lake KPIs for any "
             "fiscal year, as an exportable PDF."},
    {"name": "Expense Variance Report", "tag": "Analysis", "icon": "ti-receipt",
     "kind": "drafter", "report": "expense", "live": True,
     "desc": "Operating expense by category and market, actual vs budget and prior year, with "
             "AI-drafted reallocation recommendations — as an exportable PDF."},
    {"name": "Acquisition Screener", "tag": "Research", "icon": "ti-home-search",
     "kind": "drafter", "report": "acquisition", "live": True,
     "desc": "Scan candidates across target markets, score each against the 5.5% cap-rate hurdle, "
             "rank the top 20, and draft an AI underwriting committee memo — as an exportable PDF."},
    {"name": "Scenario Planner", "tag": "Intelligence", "icon": "ti-adjustments-horizontal",
     "kind": "link", "route": "/scenarios", "live": True,
     "desc": "Model portfolio outcomes with revenue and expense levers or plain-English inputs. "
             "Reprojects NOI and runs a 1,000-path Monte Carlo sensitivity sweep instantly."},
    # ── Design prototypes ───────────────────────────────────────────────────
    {"name": "Anomaly Detector", "tag": "Analysis", "icon": "ti-wave-sine", "kind": "proto", "live": False,
     "desc": "Stream the transaction feed and flag unusual spikes by market and category using "
             "z-score plus an isolation forest, auto-resolving low-confidence flags."},
    {"name": "Budget Watchdog", "tag": "Analysis", "icon": "ti-alarm", "kind": "proto", "live": False,
     "desc": "Pull actuals vs budget across all 12 markets, compute run-rate burn, flag breaches "
             "over 5%, and draft a reallocation proposal memo."},
    {"name": "Property Data Sync", "tag": "Productivity", "icon": "ti-database", "kind": "proto", "live": False,
     "desc": "Sync the property ERP and the rent-roll system property data, rent rolls and occupancy into Delta Lake, "
             "reconcile the unified ledger and refresh dashboard caches."},
    {"name": "Rent Roll Optimizer", "tag": "Intelligence", "icon": "ti-cash", "kind": "proto", "live": False,
     "desc": "Recommend renewal pricing per unit by blending market rent, renewal probability and "
             "loss-to-lease, maximizing revenue while protecting occupancy."},
    {"name": "Capital Allocation Planner", "tag": "Intelligence", "icon": "ti-wallet", "kind": "proto", "live": False,
     "desc": "Balance acquisitions, development and buybacks against the cap-rate hurdle and "
             "cost of capital to recommend the highest risk-adjusted use of capital."},
    {"name": "Lease Renewal Forecaster", "tag": "Intelligence", "icon": "ti-calendar-stats", "kind": "proto", "live": False,
     "desc": "Project renewal rates and turnover cost by market using lease terms, seasonality "
             "and historical renewal behavior."},
    {"name": "Tax Appeal Generator", "tag": "Documents", "icon": "ti-gavel", "kind": "proto", "live": False,
     "desc": "Draft property-tax appeal packages with comparable assessments, valuation analysis "
             "and supporting documentation routed by jurisdiction."},
]
TOOLS_BY_NAME = {t["name"]: t for t in TOOLS}
TAGS = ["Analysis", "Documents", "Intelligence", "Productivity", "Research"]
TAG_COLORS = {
    "Analysis": ("#EEF1FA", "#1B2A47"), "Documents": ("#FBF0FA", "#9D2A8A"),
    "Intelligence": ("#FDF0EB", "#993C1D"), "Productivity": ("#E6F2FA", "#15607A"),
    "Research": ("#FBF4E3", "#633806"),
}
CAPABILITIES = ["Natural-language input", "AI-powered", "Live Delta data", "Instant results"]


# ── Card grid ───────────────────────────────────────────────────────────────
def _card(tool):
    bg, fg = TAG_COLORS.get(tool["tag"], ("#EEF1FA", "#1B2A47"))
    foot = (html.Div([html.Span(className="dot"), "Live · connected to endpoint"], className="tool-live")
            if tool["live"] else html.Div("Design prototype", className="tool-proto"))
    return html.Div([
        html.Div([
            html.Div([html.Div(html.I(className=f"ti {tool['icon']}"), className="tool-ico"),
                      html.Div(tool["name"], className="tool-name")], className="tool-icowrap"),
            html.Span(tool["tag"], className="tool-tag", style={"background": bg, "color": fg}),
        ], className="tool-top"),
        html.Div(tool["desc"], className="tool-desc"),
        foot,
    ], className="tool-card", id={"type": "tool-open", "name": tool["name"]})


def _grid(search="", active_tags=None):
    active_tags = active_tags or []
    items = TOOLS
    if active_tags:
        items = [t for t in items if t["tag"] in active_tags]
    if search:
        q = search.lower()
        items = [t for t in items if q in t["name"].lower() or q in t["desc"].lower()]
    return html.Div([
        html.Div(f"{len(items)} agent{'s' if len(items) != 1 else ''}", className="tools-count"),
        html.Div([_card(t) for t in items], className="tools-grid"),
    ])


def _pills(active_tags=None):
    active_tags = active_tags or []
    pills = [html.Button("All", id="tool-tag-all",
                         className="tag-pill" + (" active" if not active_tags else ""))]
    for tag in TAGS:
        bg, fg = TAG_COLORS[tag]
        active = tag in active_tags
        style = {"background": bg, "color": fg, "borderColor": fg} if active else {}
        pills.append(html.Button(tag, id={"type": "tool-tag", "tag": tag},
                                 className="tag-pill" + (" active" if active else ""), style=style))
    return pills


def _toolbar(active_tags=None):
    return html.Div([
        dcc.Input(id="tool-search", placeholder="Search agents…", className="tools-search", value=""),
        html.Div(_pills(active_tags), id="tool-pills", style={"display": "flex", "gap": "8px", "flexWrap": "wrap"}),
    ], className="tools-toolbar")


def view():
    return html.Div([
        topbar("Agent Tools",
               "Specialized AI agents for finance workflows · click any tool to launch it"),
        html.Div([
            dcc.Store(id="tool-tags", data=[]),
            dcc.Store(id="tool-modal-state", data={"open": False}),
            _toolbar(),
            html.Div(_grid(), id="tools-grid-wrap"),
            html.Div(id="tool-modal"),
            drafter_components(),
        ], className="content"),
    ], className="main")


# ── Prototype tool modal ────────────────────────────────────────────────────
def _proto_modal(tool_name):
    tool = TOOLS_BY_NAME.get(tool_name)
    if not tool:
        return None
    bg, fg = TAG_COLORS.get(tool["tag"], ("#EEF1FA", "#1B2A47"))
    card = html.Div([
        html.Div([
            html.Div(html.I(className=f"ti {tool['icon']}"), className="tool-ico",
                     style={"width": "40px", "height": "40px", "fontSize": "20px"}),
            html.Div([html.Div(tool["name"], className="chat-hdr-title", style={"fontSize": "16px", "color": "var(--text)"}),
                      html.Span(tool["tag"], className="tool-tag", style={"background": bg, "color": fg})]),
            html.Button(html.I(className="ti ti-x"), id="tool-close", className="chat-close",
                        style={"marginLeft": "auto", "color": "var(--text3)"}, n_clicks=0),
        ], className="tool-modal-hdr"),
        html.Div([
            html.Div(tool["desc"], className="tool-modal-desc"),
            html.Div("Capabilities", className="kpi-label", style={"marginTop": "6px"}),
            html.Div([html.Span(c, className="cap-pill") for c in CAPABILITIES], className="cap-row"),
            html.Div([html.I(className="ti ti-sparkles"),
                      html.Span(f" Design prototype. In production this wires to {BRAND['company_name']} systems "
                                "(the property ERP, the rent-roll system, the IR portal) and Databricks endpoints.")],
                     className="proto-note"),
        ], className="tool-modal-body"),
        html.Div([html.Button([html.I(className="ti ti-tools"), " Launch agent"], className="tbtn", disabled=True)],
                 className="tool-modal-foot"),
    ], className="tool-modal")
    return html.Div([
        html.Button(id="tool-scrim", className="modal-scrim", n_clicks=0),
        html.Div(card, className="modal-dialog"),
    ], className="modal-root")


# ── Callbacks ───────────────────────────────────────────────────────────────
def register(app):
    @app.callback(
        Output("tools-grid-wrap", "children"),
        Output("tool-pills", "children"),
        Output("tool-tags", "data"),
        Input("tool-search", "value"),
        Input("tool-tag-all", "n_clicks"),
        Input({"type": "tool-tag", "tag": ALL}, "n_clicks"),
        State("tool-tags", "data"),
        prevent_initial_call=True,
    )
    def filter_grid(search, _all, _tagclicks, active):
        active = list(active or [])
        t = ctx.triggered_id
        if t == "tool-tag-all":
            active = []
        elif isinstance(t, dict) and t.get("type") == "tool-tag":
            tag = t["tag"]
            active = [x for x in active if x != tag] if tag in active else active + [tag]
        return _grid(search or "", active), _pills(active), active

    @app.callback(
        Output("tool-modal-state", "data"),
        Output("drafter", "data", allow_duplicate=True),
        Output("url", "pathname", allow_duplicate=True),
        Input({"type": "tool-open", "name": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )
    def open_tool(clicks):
        t = ctx.triggered_id
        if not isinstance(t, dict) or not any(clicks or []):
            return no_update, no_update, no_update
        tool = TOOLS_BY_NAME.get(t["name"])
        if not tool:
            return no_update, no_update, no_update
        if tool["kind"] == "drafter":
            return {"open": False}, {"open": True, "phase": "configure",
                                     "report_id": tool["report"], "period_idx": 0}, no_update
        if tool["kind"] == "link":
            return {"open": False}, {"open": False}, tool["route"]
        return {"open": True, "tool": tool["name"]}, {"open": False}, no_update

    @app.callback(Output("tool-modal-state", "data", allow_duplicate=True),
                  Input("tool-close", "n_clicks"), Input("tool-scrim", "n_clicks"),
                  prevent_initial_call=True)
    def close_tool(x, bg):
        if not (x or bg):
            return no_update
        return {"open": False}

    @app.callback(Output("tool-modal", "children"), Input("tool-modal-state", "data"))
    def render_tool_modal(state):
        if not state or not state.get("open"):
            return None
        return _proto_modal(state.get("tool"))
