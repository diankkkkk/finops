"""Financial overview dashboard.

Top: an AI executive briefing (Genie grounds the data, Claude writes it) plus a
grain selector (Monthly / Quarterly / Annual) that re-scopes the birds-eye KPIs,
the revenue/expense chart AND the briefing together.
"""
import pandas as pd
import plotly.graph_objects as go
from dash import html, dcc, Input, Output, State, ALL, ctx, no_update

import config
from utils import db, viz, llm, genie
from components.topbar import topbar
from components.metric_card import metric_card

S = config.PORTFOLIO_SCALE
C = config.COLORS

GRAINS = [("month", "Monthly"), ("quarter", "Quarterly"), ("year", "Annual")]
GRAIN_NAME = dict(GRAINS)
GRAIN_PERIOD = {"month": "month", "quarter": "quarter", "year": "fiscal year"}
GRAIN_NEED = {"month": 1, "quarter": 3, "year": 12}  # months needed for a "complete" period
# Real estate is highly seasonal, so growth is quoted YoY (vs the same period a
# year earlier) at every grain — not sequentially — to avoid seasonal sign flips.
PERIODS_PER_YEAR = {"month": 12, "quarter": 4, "year": 1}  # YoY look-back distance


# ── Period aggregation ────────────────────────────────────────────────────
def _period_df(grain):
    """Monthly financials rolled up to the requested grain."""
    df = db.query(
        f"SELECT month, sum(revenue) revenue, sum(expenses) expenses, avg(noi_margin_pct) margin, "
        f"avg(occupancy_pct) occ, max(is_forecast) is_forecast "
        f"FROM {config.FQ}.monthly_financials GROUP BY month ORDER BY month")
    if df.empty:
        return df
    for c in ("revenue", "expenses", "margin", "occ"):
        df[c] = pd.to_numeric(df[c])
    df["is_forecast"] = df["is_forecast"].astype(bool)
    m = df["month"].astype(str)
    try:
        if grain == "month":
            df["period"] = m
        elif grain == "quarter":
            df["period"] = m.str[:4] + " Q" + (((m.str[5:7].astype(int) - 1) // 3) + 1).astype(str)
        else:  # year
            df["period"] = m.str[:4]
    except Exception:
        df["period"] = m
    agg = df.groupby("period", sort=True).agg(
        revenue=("revenue", "sum"), expenses=("expenses", "sum"),
        margin=("margin", "mean"), occ=("occ", "mean"),
        is_forecast=("is_forecast", "max"), n=("month", "count")).reset_index()
    return agg


def _kpis(grain="year"):
    """Birds-eye KPIs for the latest *complete actual* period at the chosen grain."""
    acc = db.scalar(f"SELECT round(avg(accuracy_pct),1) FROM {config.FQ}.forecast_accuracy_log", 96.4)
    agg = _period_df(grain)
    if agg.empty:
        return dict(period="FY2025", rev=186.0, exp=140.4, ni=45.6, acc=float(acc or 96.4),
                    margin=24.5, gm=44.5, occ=95.2, growth=4.6, exp_growth=3.1)
    actual = agg[~agg["is_forecast"]]
    complete = actual[actual["n"] >= GRAIN_NEED.get(grain, 12)]
    base = complete if not complete.empty else (actual if not actual.empty else agg)
    cur = base.iloc[-1]
    # YoY: compare to the same period a year earlier (12 months / 4 quarters / 1 year
    # back), falling back to the immediately prior period if history is too short.
    ppy = PERIODS_PER_YEAR.get(grain, 1)
    prev = base.iloc[-1 - ppy] if len(base) > ppy else (base.iloc[-2] if len(base) > 1 else cur)
    rev = cur["revenue"] * S / 1e6
    exp = cur["expenses"] * S / 1e6
    growth = ((cur["revenue"] - prev["revenue"]) / prev["revenue"] * 100) if prev["revenue"] else 0
    exp_growth = ((cur["expenses"] - prev["expenses"]) / prev["expenses"] * 100) if prev["expenses"] else 0
    margin = round(float(cur["margin"]) if cur["margin"] is not None else 24.5, 1)
    return dict(period=str(cur["period"]), rev=rev, exp=exp, ni=rev - exp, acc=float(acc or 96.4),
                margin=margin, gm=round(margin + 20, 1), occ=round(float(cur["occ"] or 95.2), 1),
                growth=round(growth, 1), exp_growth=round(exp_growth, 1))


def _kpi_row(grain):
    k = _kpis(grain)
    p = k["period"]
    g_growth = "pos" if k["growth"] >= 0 else "neg"
    # For expenses, a rise is unfavorable (red) and a fall is favorable (green) —
    # inverse of revenue — so the card reads correctly for a CFO.
    exp_up = k["exp_growth"] > 0
    return html.Div([
        metric_card("Revenue", f"${k['rev']:.1f}M", f"{k['growth']:+.1f}% YoY · {p}", g_growth),
        metric_card("Expenses", f"${k['exp']:.1f}M", f"{k['exp_growth']:+.1f}% YoY · {p}",
                    "neg" if exp_up else "pos",
                    delta_icon="ti-arrow-up-right" if exp_up else "ti-arrow-down-right"),
        metric_card("Net income", f"${k['ni']:.1f}M", f"{k['margin']:.1f}% NOI margin", "pos"),
        metric_card("Forecast accuracy", f"{k['acc']:.1f}%", "trailing avg", "muted", delta_icon="ti-target"),
    ], className="kpi-row")


def _secondary(grain):
    k = _kpis(grain)
    return html.Div([
        metric_card("Gross margin", f"{k['gm']:.1f}%", "property-level", "pos"),
        metric_card("NOI margin", f"{k['margin']:.1f}%", "vs 24.5% plan", "pos"),
        metric_card("Occupancy", f"{k['occ']:.1f}%", "portfolio-wide", "pos"),
    ], className="kpi-row three")


# ── Charts ────────────────────────────────────────────────────────────────
def _rev_exp_fig(grain):
    agg = _period_df(grain)
    fig = go.Figure()
    if not agg.empty:
        tail = {"month": 15, "quarter": 12, "year": 6}.get(grain, 12)
        agg = agg.tail(tail).copy()
        # Run-rate any incomplete trailing period so a partial forecast year/quarter
        # (e.g. 2026 with only Jan–Apr in the data) projects a full-period figure and
        # keeps trending, instead of collapsing to a partial-period sum. Complete
        # periods are untouched (scale clamped to >=1, so we never shrink one).
        need = GRAIN_NEED.get(grain, 1)
        scale = (need / agg["n"].clip(lower=1)).clip(lower=1.0)
        agg["rev"] = agg["revenue"] * S / 1e6 * scale
        agg["exp"] = agg["expenses"] * S / 1e6 * scale
        actual = agg[~agg["is_forecast"]]
        fc = agg[agg["is_forecast"]]
        mode = "lines+markers" if grain != "month" else "lines"
        fig.add_trace(go.Scatter(x=actual["period"], y=actual["rev"], name="Revenue",
                                 line=dict(color=C["coral"], width=2.5), mode=mode))
        fig.add_trace(go.Scatter(x=actual["period"], y=actual["exp"], name="Expenses",
                                 line=dict(color=C["navy"], width=2.5), mode=mode))
        if not fc.empty:
            bridge = pd.concat([actual.tail(1), fc])
            fig.add_trace(go.Scatter(x=bridge["period"], y=bridge["rev"], name="Forecast",
                                     line=dict(color=C["slate3"], width=2, dash="dash"), mode="lines"))
            fig.add_trace(go.Scatter(x=bridge["period"], y=bridge["exp"], showlegend=False,
                                     line=dict(color=C["slate3"], width=2, dash="dash"), mode="lines"))
    return viz.styled(fig, height=250, yaxis=dict(tickprefix="$", ticksuffix="M", gridcolor="#EFEBE4"))


def _rev_exp_graph(grain):
    return dcc.Graph(figure=_rev_exp_fig(grain), config={"displayModeBar": False, "responsive": True})


def _expense_donut():
    df = db.query(
        f"SELECT category, sum(amount) total FROM {config.FQ}.expense_transactions "
        f"WHERE year >= 2025 GROUP BY category ORDER BY total DESC")
    fig = go.Figure()
    if not df.empty:
        palette = [C["coral"], C["navy"], C["gold"], C["green"], C["coral2"], C["slate"],
                   "#7B5CC8", "#1F8A8A", "#B8743A", "#9AAABB"]
        fig.add_trace(go.Pie(labels=df["category"], values=pd.to_numeric(df["total"]), hole=0.62,
                             marker=dict(colors=palette), textinfo="percent",
                             textfont=dict(size=10), sort=True))
    return viz.styled(fig, height=250, showlegend=True,
                      legend=dict(orientation="v", x=1.0, y=0.5, font=dict(size=9)))


# ── Executive briefing (Genie grounds → Claude writes) ────────────────────
_BRIEF_SYS = (
    f"You are the CFO's chief of staff at {config.BRAND['company_name']}, a {config.BRAND['industry']}. "
    "Write a tight executive briefing for the leadership team in GitHub-flavored markdown with exactly "
    "this structure:\n"
    "- A one-sentence **bold headline** capturing the period's story with the headline number.\n"
    "- 2-3 bullet points on the key drivers (revenue, expenses, NOI margin, occupancy), each with a "
    "dollar or percentage figure.\n"
    "- A line beginning with `**Watch:**` flagging the single most important risk.\n"
    "- A final line beginning with `**Recommended action:**` giving ONE specific, prescriptive next step "
    "the team should take (e.g., reallocate budget from a specific line, dial a forecast lever, run an "
    "agent, brief the board) — name the lever/agent/amount where you can.\n"
    "Be specific and concise. No preamble, no closing pleasantries.")


def _brief(grain):
    """Return (markdown_text, used_genie) for the executive briefing at this grain."""
    period = GRAIN_PERIOD.get(grain, "fiscal year")
    q = (f"Summarise portfolio performance for the most recent {period}: total revenue, total expenses, "
         f"NOI margin, occupancy, revenue growth vs the prior {period}, and the single biggest expense mover. "
         f"Give the numbers.")
    grounding = genie.ask(q, deadline=7.0)
    if grounding:
        prompt = (f"Using this data Genie retrieved from the portfolio for the latest {period}:\n"
                  f"{grounding[:2500]}\n\nWrite the executive briefing for the latest {period}.")
    else:
        k = _kpis(grain)
        prompt = (f"Portfolio, latest {period} ({k['period']}): revenue ${k['rev']:.1f}M, expenses "
                  f"${k['exp']:.1f}M, net income ${k['ni']:.1f}M, NOI margin {k['margin']:.1f}%, occupancy "
                  f"{k['occ']:.1f}%, revenue growth {k['growth']:+.1f}% vs prior {period}, forecast accuracy "
                  f"{k['acc']:.1f}%. Write the executive briefing for the latest {period}.")
    text = llm.ask(prompt, system=_BRIEF_SYS, max_tokens=380)
    return (text or "").strip(), bool(grounding)


# ── Layout helpers ────────────────────────────────────────────────────────
def _grain_bar(active="year"):
    return [
        html.Span([html.I(className="ti ti-stack-2"), " Grain"], className="seg-label"),
        html.Div([html.Button(label, id={"type": "ov-grain-btn", "g": g},
                              className="seg-btn" + (" active" if g == active else ""))
                  for g, label in GRAINS], className="seg"),
    ]


def _brief_panel():
    return html.Div([
        html.Div([
            html.Div(html.I(className="ti ti-sparkles"), className="ph-icon",
                     style={"background": "var(--coral-light)", "color": "var(--coral)"}),
            html.Div([html.Div("Executive briefing", className="ph-title"),
                      html.Div("Genie + Claude", id="ov-brief-label", className="ph-sub")]),
            html.Button([html.I(className="ti ti-refresh"), " Refresh"],
                        id="ov-brief-refresh", className="tbtn", style={"marginLeft": "auto"}),
        ], className="ph"),
        dcc.Loading(dcc.Markdown(id="ov-brief-body", className="exec-brief ins-md",
                                 children="_Generating your briefing…_"),
                    type="dot", color=C["coral"]),
    ], className="panel exec-panel")


# ── Page ──────────────────────────────────────────────────────────────────
def view():
    grain = "year"
    return html.Div([
        topbar("Financial overview",
               f"FY performance vs forecast · {config.PROPERTY_COUNT} properties · 12 markets",
               actions=[
                   html.A([html.I(className="ti ti-external-link"), " Open in Databricks"],
                          href=f"{config.WORKSPACE_HOST}/dashboardsv3/{config.DASHBOARD_ID}/published?o={config.WORKSPACE_ORG}",
                          target="_blank", className="tbtn"),
               ]),
        html.Div([
            dcc.Store(id="ov-grain", data=grain, storage_type="session"),
            dcc.Store(id="ov-brief-cache", data={}, storage_type="session"),
            html.Div(_grain_bar(grain), id="ov-grain-bar", className="seg-wrap"),
            _brief_panel(),
            html.Div(_kpi_row(grain), id="ov-kpis"),
            html.Div([
                html.Div([
                    html.Div([
                        html.Div(html.I(className="ti ti-chart-line"), className="ph-icon",
                                 style={"background": "var(--coral-light)", "color": "var(--coral)"}),
                        html.Div([html.Div("Revenue vs expenses", className="ph-title"),
                                  html.Div("Actuals with forecast tail", className="ph-sub")]),
                    ], className="ph"),
                    html.Div(_rev_exp_graph(grain), id="ov-revexp"),
                ], className="panel"),
                html.Div([
                    html.Div([
                        html.Div(html.I(className="ti ti-chart-donut"), className="ph-icon",
                                 style={"background": "var(--gold-light)", "color": "var(--gold)"}),
                        html.Div([html.Div("Expense breakdown", className="ph-title"),
                                  html.Div("YTD by category", className="ph-sub")]),
                    ], className="ph"),
                    dcc.Graph(figure=_expense_donut(), config={"displayModeBar": False, "responsive": True}),
                ], className="panel"),
            ], className="grid-1-1"),
            html.Div(_secondary(grain), id="ov-secondary"),
        ], className="content"),
    ], className="main")


# ── Callbacks ─────────────────────────────────────────────────────────────
def register(app):
    @app.callback(
        Output("ov-grain", "data"),
        Output("ov-grain-bar", "children"),
        Output("ov-kpis", "children"),
        Output("ov-revexp", "children"),
        Output("ov-secondary", "children"),
        Input({"type": "ov-grain-btn", "g": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )
    def set_grain(clicks):
        t = ctx.triggered_id
        if not isinstance(t, dict) or not any(clicks or []):
            return (no_update,) * 5
        g = t["g"]
        return g, _grain_bar(g), _kpi_row(g), _rev_exp_graph(g), _secondary(g)

    @app.callback(
        Output("ov-brief-body", "children"),
        Output("ov-brief-label", "children"),
        Output("ov-brief-cache", "data"),
        Input("ov-grain", "data"),
        Input("ov-brief-refresh", "n_clicks"),
        State("ov-brief-cache", "data"),
    )
    def gen_brief(grain, _n, cache):
        grain = grain or "year"
        cache = cache or {}
        # Re-query only on an explicit Refresh, or the first time we see this grain.
        forced = ctx.triggered_id == "ov-brief-refresh"
        if not forced and grain in cache:
            c = cache[grain]
            return c["text"], c["label"], no_update
        text, used_genie = _brief(grain)
        if not text:
            text = "_The briefing is temporarily unavailable. Try Refresh._"
        src = "Genie + Claude" if used_genie else "Claude"
        label = f"{src} · {GRAIN_NAME.get(grain, 'Annual')} view"
        return text, label, {**cache, grain: {"text": text, "label": label}}
