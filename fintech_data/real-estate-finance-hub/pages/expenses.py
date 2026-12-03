"""Expense detail by market and category."""
import pandas as pd
import plotly.graph_objects as go
from dash import html, dcc

import config
from utils import db, viz
from components.topbar import topbar
from components.metric_card import metric_card

S = config.PORTFOLIO_SCALE
C = config.COLORS


def _by_market():
    df = db.query(
        f"SELECT market, category, sum(amount) total FROM {config.FQ}.expense_transactions "
        f"WHERE year >= 2025 GROUP BY market, category")
    fig = go.Figure()
    if not df.empty:
        df["total"] = pd.to_numeric(df["total"]) * S / 1e6
        cats = list(df.groupby("category")["total"].sum().sort_values(ascending=False).index)[:8]
        palette = [C["coral"], C["navy"], C["gold"], C["green"], C["coral2"], C["slate"], "#7B5CC8", "#1F8A8A"]
        for i, cat in enumerate(cats):
            sub = df[df["category"] == cat]
            fig.add_trace(go.Bar(x=sub["market"], y=sub["total"], name=cat,
                                 marker_color=palette[i % len(palette)]))
        fig.update_layout(barmode="stack")
    return viz.styled(fig, height=300, yaxis=dict(tickprefix="$", ticksuffix="M", gridcolor="#EFEBE4"))


def _table():
    df = db.query(
        f"SELECT category, round(sum(amount)*{S}/1e6,1) actual_m, round(sum(budget)*{S}/1e6,1) budget_m "
        f"FROM {config.FQ}.expense_transactions WHERE year >= 2025 GROUP BY category ORDER BY actual_m DESC")
    rows = []
    if not df.empty:
        for _, r in df.iterrows():
            var = (r["actual_m"] - r["budget_m"]) / r["budget_m"] * 100 if r["budget_m"] else 0
            pill = "coral" if var > 5 else ("gold" if var > 0 else "green")
            rows.append(html.Tr([
                html.Td(r["category"]),
                html.Td(f"${r['actual_m']:.1f}M"),
                html.Td(f"${r['budget_m']:.1f}M"),
                html.Td(html.Span(f"{'+' if var >= 0 else ''}{var:.1f}%", className=f"pill {pill}")),
            ]))
    return html.Table([
        html.Thead(html.Tr([html.Th("Category"), html.Th("Actual YTD"), html.Th("Budget"), html.Th("Variance")])),
        html.Tbody(rows or [html.Tr(html.Td("No data", colSpan=4, className="empty"))]),
    ], className="tbl")


def view():
    tot = db.scalar(f"SELECT round(sum(amount)*{S}/1e6,1) FROM {config.FQ}.expense_transactions WHERE year>=2025", 112.0)
    n_over = db.scalar(f"SELECT count(*) FROM {config.FQ}.budget_variance_log WHERE variance_pct > 5", 3)
    top = db.query(f"SELECT category, round(sum(amount)*{S}/1e6,1) m FROM {config.FQ}.expense_transactions "
                   f"WHERE year>=2025 GROUP BY category ORDER BY m DESC LIMIT 1")
    top_cat = f"{top.iloc[0]['category']} (${top.iloc[0]['m']:.0f}M)" if not top.empty else "—"
    return html.Div([
        topbar("Expense detail", "Operating expense breakdown by market and category · YTD 2025"),
        html.Div([
            html.Div([
                metric_card("Total opex YTD", f"${tot:.0f}M", "across 12 markets", "muted", delta_icon="ti-receipt"),
                metric_card("Categories over budget", f"{int(n_over)}", ">5% breach", "warn", delta_icon="ti-alert-triangle"),
                metric_card("Largest category", top_cat, "by spend", "muted", delta_icon="ti-chart-pie"),
            ], className="kpi-row three"),
            html.Div([
                html.Div([html.Div("Expense by market & category", className="ph-title")], className="ph"),
                dcc.Graph(figure=_by_market(), config={"displayModeBar": False, "responsive": True}),
            ], className="panel"),
            html.Div([
                html.Div([html.Div("Actual vs budget by category", className="ph-title")], className="ph"),
                _table(),
            ], className="panel"),
        ], className="content"),
    ], className="main")
