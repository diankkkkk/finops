"""Scenario planning — levers + NL + live projections + sensitivity heatmap."""
import json

import plotly.graph_objects as go
from dash import html, dcc, Input, Output, State, ALL, ctx, no_update

import config
from utils import db, viz
from components.topbar import topbar
from components.scenario_levers import lever_panels, ALL_LEVERS, LEVER_DEFAULTS
from components.sensitivity_heatmap import sensitivity_heatmap
from components.save_scenario_modal import save_scenario_modal
from components import scenario_copilot
from agents.scenario_agent import ScenarioAgent, DEFAULT_LEVERS

C = config.COLORS
AGENT = ScenarioAgent()
LEVER_IDS = [l["id"] for l in ALL_LEVERS]


def _saved_scenarios():
    df = db.query(
        f"SELECT scenario_id, name, levers_json, projections_json FROM {config.FQ}.saved_scenarios "
        f"ORDER BY created_at")
    out = []
    for _, r in df.iterrows():
        try:
            levers = json.loads(r["levers_json"])
        except Exception:
            levers = {}
        try:
            proj = json.loads(r["projections_json"])
        except Exception:
            proj = {}
        out.append({"id": r["scenario_id"], "name": r["name"], "levers": levers,
                    "delta": proj.get("net_income_delta", 0)})
    return out


def _tabs(saved):
    tabs = []
    icons = {"sc-base": "ti-chart-line", "sc-growth": "ti-rocket", "sc-cost": "ti-scissors"}
    for i, s in enumerate(saved):
        d = s["delta"]
        delta_cls = "pos" if d >= 0 else "neg"
        tabs.append(html.Div([
            html.I(className=f"ti {icons.get(s['id'], 'ti-chart-dots')}", style={"fontSize": "13px"}),
            html.Span(s["name"]),
            html.Span(f"{'+' if d >= 0 else '−'}${abs(d):.1f}M", className=f"sc-tab-delta {delta_cls}"),
        ], className="sc-tab active" if i == 0 else "sc-tab",
            id={"type": "sc-tab", "id": s["id"]}))
    tabs.append(html.Div([html.I(className="ti ti-plus", style={"fontSize": "13px"}), html.Span("New scenario")],
                         className="sc-tab", id={"type": "sc-tab", "id": "__new__"}))
    return html.Div(tabs, className="sc-tabs")


def _forecast_chart(levers):
    """Baseline plan vs the active scenario, NOI projected over 8 quarters.

    Both lines start at today's NOI. The baseline uses the default assumptions; the
    scenario applies the current levers — its starting level reflects the level
    levers (occupancy, rent, maintenance, G&A, capex) and its slope reflects the
    growth-rate lever, so the lines genuinely diverge (and fan) as levers change.
    The shaded band is the cumulative forecast difference vs the base plan.
    """
    H = 8
    base_p = AGENT.calculate_projections(DEFAULT_LEVERS, monte_carlo=False)
    proj_p = AGENT.calculate_projections(levers, monte_carlo=False)
    base_lvl = base_p["projected_revenue"] - base_p["projected_expenses"]
    proj_lvl = proj_p["projected_revenue"] - proj_p["projected_expenses"]
    noi_now = config.BASE_NOI
    gq_base = (1 + DEFAULT_LEVERS["annual_growth_rate"] / 100) ** 0.25 - 1
    gq_proj = (1 + levers.get("annual_growth_rate", DEFAULT_LEVERS["annual_growth_rate"]) / 100) ** 0.25 - 1
    x = ["Now"] + [f"Q{t}" for t in range(1, H + 1)]
    base = [noi_now] + [base_lvl * (1 + gq_base) ** (t - 1) for t in range(1, H + 1)]
    proj = [noi_now] + [proj_lvl * (1 + gq_proj) ** (t - 1) for t in range(1, H + 1)]
    up = proj[-1] >= base[-1]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=x, y=base, name="Base plan", mode="lines+markers",
                             line=dict(color=C["navy"], width=2, dash="dash"), marker=dict(size=4)))
    fig.add_trace(go.Scatter(x=x, y=proj, name="Scenario", mode="lines+markers",
                             line=dict(color=C["coral"], width=3), marker=dict(size=6),
                             fill="tonexty",
                             fillcolor="rgba(42,122,85,0.13)" if up else "rgba(192,57,43,0.13)"))
    return dcc.Graph(figure=viz.styled(fig, height=232,
                                       yaxis=dict(tickprefix="$", ticksuffix="M", gridcolor="#EFEBE4")),
                     config={"displayModeBar": False, "responsive": True})


def _results(levers):
    p = AGENT.calculate_projections(levers)
    grid = AGENT.sensitivity_grid(base_levers=levers)
    base_rev, base_exp = config.BASE_REVENUE, config.BASE_EXPENSES
    d_rev = p["projected_revenue"] - base_rev
    d_exp = p["projected_expenses"] - base_exp
    d_ni = p["net_income_delta"]
    margin = p["noi_margin_pct"]

    def card(label, val, delta, cls, icon="ti-arrow-up-right"):
        return html.Div([
            html.Div(label, className="kpi-label"),
            html.Div(val, className="kpi-val"),
            html.Div([html.I(className=f"ti {icon}", style={"fontSize": "11px"}), html.Span(delta)],
                     className=f"kpi-d {cls}"),
        ], className="kpi")

    kpis = html.Div([
        card("Projected revenue", f"${p['projected_revenue']:.1f}M",
             f"{'+' if d_rev >= 0 else ''}{d_rev:.1f}M vs base", "pos" if d_rev >= 0 else "neg"),
        card("Projected expenses", f"${p['projected_expenses']:.1f}M",
             f"{'+' if d_exp >= 0 else ''}{d_exp:.1f}M vs base", "warn" if d_exp >= 0 else "pos"),
        card("Net income impact", f"{'+' if d_ni >= 0 else ''}${d_ni:.1f}M",
             f"{margin:.1f}% margin", "pos" if d_ni >= 0 else "neg"),
    ], className="kpi-row three")

    comparison = html.Div([
        html.Div([html.Div(html.I(className="ti ti-chart-line"), className="ph-icon",
                           style={"background": "var(--coral-light)", "color": "var(--coral)"}),
                  html.Div([html.Div("Base vs projected NOI forecast", className="ph-title"),
                            html.Div("8-quarter trajectory · shaded band = scenario impact",
                                     className="ph-sub")])], className="ph"),
        _forecast_chart(levers),
    ], className="panel")

    heatmap = html.Div([
        html.Div([html.Div(html.I(className="ti ti-grid-dots"), className="ph-icon",
                           style={"background": "var(--gold-light)", "color": "var(--gold)"}),
                  html.Span("Sensitivity — net income impact ($M)", className="ph-title")], className="ph"),
        sensitivity_heatmap(grid),
    ], className="panel")

    return html.Div([kpis, comparison, heatmap], className="col-right")


def _insight_banner(levers):
    """The live 'scenario improvement' banner — shown at the top of the page."""
    p = AGENT.calculate_projections(levers)
    d_ni = p["net_income_delta"]; margin = p["noi_margin_pct"]
    if d_ni > 0:
        ins_cls, ico = "pos", "ti-circle-check"
        main = f"This scenario improves net income by ${d_ni:.1f}M — agent confidence {p['confidence_pct']}%"
        sub = (f"Projected NOI margin {margin:.1f}% vs current 24.5% · Monte Carlo P10/P90 "
               f"${p['monte_carlo_p10']:.1f}M / ${p['monte_carlo_p90']:.1f}M")
    elif d_ni < -0.5:
        ins_cls, ico = "neg", "ti-alert-triangle"
        main = f"This scenario reduces net income by ${abs(d_ni):.1f}M"
        sub = f"Projected NOI margin {margin:.1f}% — review expense levers to recover margin"
    else:
        ins_cls, ico = "warn", "ti-info-circle"
        main = f"Scenario near breakeven — net income delta ${d_ni:.1f}M"
        sub = f"Projected NOI margin {margin:.1f}% — adjust growth or cost levers to differentiate"
    return html.Div([html.I(className=f"ti {ico} insight-ico {ins_cls}"),
                     html.Div([html.Div(main, className="insight-main"),
                               html.Div(sub, className="insight-sub")])],
                    className=f"insight {ins_cls}", style={"padding": "14px 16px"})


def _run_output(levers=None, ran=False):
    """The scenario-agent panel. Static steps until 'Run agents' executes it,
    then shows the reprojection, Monte Carlo band and a narrative."""
    levers = {**LEVER_DEFAULTS, **(levers or {})}
    step_labels = ["Apply lever deltas to base model", "Reproject NOI, cashflow & margin",
                   "Monte Carlo sensitivity (1,000 paths)", "Publish narrative summary"]
    if ran:
        p = AGENT.calculate_projections(levers)
        d_ni = p["net_income_delta"]; margin = p["noi_margin_pct"]
        steps = [("sd", lbl) for lbl in step_labels]
        badge = ("Complete", "badge-live")
        verb = "improves" if d_ni >= 0 else "reduces"
        narrative = (f"The scenario agent reprojected the portfolio: revenue ${p['projected_revenue']:.1f}M, "
                     f"expenses ${p['projected_expenses']:.1f}M — net income {verb} by ${abs(d_ni):.1f}M at a "
                     f"{margin:.1f}% NOI margin. Across 1,000 Monte Carlo paths the net-income delta spans "
                     f"${p['monte_carlo_p10']:.1f}M (P10) to ${p['monte_carlo_p90']:.1f}M (P90), median "
                     f"${p['monte_carlo_p50']:.1f}M, at {p['confidence_pct']}% confidence.")
        ins_cls = "pos" if d_ni >= 0 else ("neg" if d_ni < -0.5 else "warn")
        ico = {"pos": "ti-circle-check", "neg": "ti-alert-triangle", "warn": "ti-info-circle"}[ins_cls]

        def stat(lbl, val):
            return html.Div([html.Div(lbl, className="kpi-label"), html.Div(f"${val:.1f}M", className="kpi-val")],
                            className="kpi")
        body = [
            html.Div([html.I(className=f"ti {ico} insight-ico {ins_cls}"),
                      html.Div(html.Div(narrative, className="insight-main"))],
                     className=f"insight {ins_cls}", style={"marginTop": "10px"}),
            html.Div([stat("Monte Carlo P10", p["monte_carlo_p10"]),
                      stat("Median (P50)", p["monte_carlo_p50"]),
                      stat("P90", p["monte_carlo_p90"])], className="kpi-row three", style={"marginTop": "10px"}),
        ]
    else:
        steps = [("sd", step_labels[0]), ("sd", step_labels[1]), ("sd", step_labels[2]), ("sp", step_labels[3])]
        badge = ("Idle", "badge-idle")
        body = [html.Div("Click “Run agents” to execute the scenario agent on the current levers — it reprojects "
                         "NOI, runs a 1,000-path Monte Carlo, and publishes a narrative summary.",
                         className="ldesc", style={"marginTop": "8px"})]
    return html.Div([
        html.Div([html.Div(html.I(className="ti ti-git-branch"), className="ph-icon",
                           style={"background": "var(--coral-light)", "color": "var(--coral)"}),
                  html.Span("Scenario agent", className="ph-title"),
                  html.Span(badge[0], className=f"ph-badge {badge[1]}")], className="ph"),
        html.Div([html.Div([html.Div(className=f"sdot {cls}"), html.Span(lbl)], className="srow")
                  for cls, lbl in steps], className="step-list"),
        *body,
    ], className="panel")


def view():
    saved = _saved_scenarios() or [{"id": "sc-base", "name": "Base case",
                                    "levers": LEVER_DEFAULTS, "delta": 4.2}]
    init = saved[0]["levers"]
    return html.Div([
        topbar("Scenario planning",
               f"Adjust levers to model portfolio outcomes · {config.PROPERTY_COUNT} properties",
               actions=[
                   html.Button([html.I(className="ti ti-device-floppy"), " Save"], id="sc-save-open", className="tbtn"),
                   html.Button([html.I(className="ti ti-player-play"), " Run agents"], id="sc-run", className="tbtn primary"),
               ]),
        html.Div([
            dcc.Store(id="saved-scenarios-store", data=saved),
            _tabs(saved),
            # ── Full-width scenario copilot (model in plain English) ──
            scenario_copilot.panel(),
            # ── Improvement banner: empty until a lever adjustment is made ──
            html.Div(id="sc-insight"),
            # ── Scenario-agent output (visible near the top) ──
            html.Div(_run_output(init), id="sc-run-output"),
            # ── Levers (left) + projected KPIs / comparison / heatmap (right) ──
            html.Div([
                lever_panels(init),
                html.Div(_results(init), id="scenario-results", style={"display": "contents"}),
            ], className="grid2"),
            save_scenario_modal(),
            html.Div(id="sc-save-status", className="ldesc"),
        ], className="content"),
    ], className="main")


def register(app):
    from components.scenario_levers import fmt_value
    lever_by_id = {l["id"]: l for l in ALL_LEVERS}

    # A) lever move → recompute results AND the per-lever readouts (single writer
    #    of both outputs, so there are no duplicate-output conflicts).
    @app.callback(
        Output("scenario-results", "children"),
        Output("sc-insight", "children"),
        Output({"type": "lever-val", "id": ALL}, "children"),
        Input({"type": "lever", "id": ALL}, "value"),
        prevent_initial_call=True,
    )
    def recompute(values):
        levers = {lid: v for lid, v in zip(LEVER_IDS, values)}
        labels = [fmt_value(lever_by_id[lid], v) for lid, v in zip(LEVER_IDS, values)]
        return _results(levers), _insight_banner(levers), labels

    # B) external lever changes (NL / saved tab / chat) → set slider values.
    #    Sliders are the ONLY writer/reader pair, so changing them cascades to (A).
    @app.callback(
        Output({"type": "lever", "id": ALL}, "value"),
        Input("scenario-levers-store", "data"),
        State({"type": "lever", "id": ALL}, "value"),
        prevent_initial_call=True,
    )
    def apply_external(store, current):
        if not store:
            return no_update
        merged = {lid: v for lid, v in zip(LEVER_IDS, current)}
        for k, v in store.items():
            if k in merged and isinstance(v, (int, float)):
                merged[k] = v
        return [merged[lid] for lid in LEVER_IDS]

    # C) Run agents → execute the scenario agent on the current levers
    @app.callback(
        Output("sc-run-output", "children"),
        Input("sc-run", "n_clicks"),
        State({"type": "lever", "id": ALL}, "value"),
        prevent_initial_call=True,
    )
    def run_agents(n, values):
        if not n:
            return no_update
        levers = {lid: v for lid, v in zip(LEVER_IDS, values)}
        return _run_output(levers, ran=True)

    # saved scenario tab → store
    @app.callback(
        Output("scenario-levers-store", "data", allow_duplicate=True),
        Input({"type": "sc-tab", "id": ALL}, "n_clicks"),
        State("saved-scenarios-store", "data"),
        prevent_initial_call=True,
    )
    def load_tab(clicks, saved):
        trig = ctx.triggered_id
        if not trig or not any(clicks or []):
            return no_update
        sid = trig["id"]
        if sid == "__new__":
            return {**LEVER_DEFAULTS, "_src": "new"}
        for s in saved or []:
            if s["id"] == sid:
                return {**s["levers"], "_src": "tab"}
        return no_update

    # save modal open/close + confirm
    @app.callback(
        Output("save-modal", "style"),
        Input("sc-save-open", "n_clicks"),
        Input("save-cancel", "n_clicks"),
        Input("save-confirm", "n_clicks"),
        prevent_initial_call=True,
    )
    def toggle_modal(open_c, cancel_c, confirm_c):
        if ctx.triggered_id == "sc-save-open":
            return {"display": "block"}
        return {"display": "none"}

    @app.callback(
        Output("sc-save-status", "children"),
        Input("save-confirm", "n_clicks"),
        State("save-name", "value"),
        State("save-desc", "value"),
        State({"type": "lever", "id": ALL}, "value"),
        prevent_initial_call=True,
    )
    def save_scenario(n, name, desc, values):
        if not n or not name:
            return no_update
        levers = {lid: v for lid, v in zip(LEVER_IDS, values)}
        proj = AGENT.calculate_projections(levers)
        sid = f"sc-{abs(hash(name)) % 100000}"
        lj = json.dumps(levers).replace("'", "''")
        pj = json.dumps(proj).replace("'", "''")
        nm = name.replace("'", "''")
        dsc = (desc or "").replace("'", "''")
        ok = db.execute(
            f"INSERT INTO {config.FQ}.saved_scenarios VALUES ('{sid}', '{nm}', '{dsc}', 'custom', "
            f"'jordan.avery@vantage.example.com', current_timestamp(), '{lj}', '{pj}', 'custom', 'shared')")
        db.log_audit_event("jordan.avery@vantage.example.com", "save_scenario", "scenario", sid, "", lj)
        return f"Saved '{name}'." if ok else "Save failed (warehouse offline)."
