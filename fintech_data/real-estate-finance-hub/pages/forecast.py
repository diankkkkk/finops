"""Rolling forecast view — NOI trajectory + forecast accuracy."""
import pandas as pd
import plotly.graph_objects as go
from dash import html, dcc

import config
from utils import db, viz
from components.topbar import topbar
from components.metric_card import metric_card

S = config.PORTFOLIO_SCALE
C = config.COLORS


def _noi_chart():
    df = db.query(
        f"SELECT month, sum(noi) noi, max(is_forecast) is_forecast FROM {config.FQ}.monthly_financials "
        f"GROUP BY month ORDER BY month")
    fig = go.Figure()
    if not df.empty:
        df = df.tail(18)
        df["noi"] = pd.to_numeric(df["noi"]) * S / 1e6
        actual = df[~df["is_forecast"].astype(bool)]
        fc = df[df["is_forecast"].astype(bool)]
        fig.add_trace(go.Scatter(x=actual["month"], y=actual["noi"], name="NOI actual",
                                 line=dict(color=C["green"], width=2.5), mode="lines",
                                 fill="tozeroy", fillcolor="rgba(42,122,85,0.08)"))
        if not fc.empty:
            bridge = pd.concat([actual.tail(1), fc])
            fig.add_trace(go.Scatter(x=bridge["month"], y=bridge["noi"], name="NOI forecast",
                                     line=dict(color=C["coral"], width=2.5, dash="dash"), mode="lines"))
    return viz.styled(fig, height=280, yaxis=dict(tickprefix="$", ticksuffix="M", gridcolor="#EFEBE4"))


def _accuracy_table():
    df = db.query(
        f"SELECT quarter, category, forecast_amount, actual_amount, accuracy_pct, variance_pct "
        f"FROM {config.FQ}.forecast_accuracy_log ORDER BY quarter DESC, abs(variance_pct) DESC LIMIT 10")
    rows = []
    if not df.empty:
        for _, r in df.iterrows():
            acc = float(r["accuracy_pct"] or 0)
            pill = "green" if acc >= 97 else ("gold" if acc >= 93 else "coral")
            rows.append(html.Tr([
                html.Td(r["quarter"]), html.Td(r["category"]),
                html.Td(f"${float(r['forecast_amount']):.1f}M"),
                html.Td(f"${float(r['actual_amount']):.1f}M"),
                html.Td(html.Span(f"{acc:.1f}%", className=f"pill {pill}")),
            ]))
    return html.Table([
        html.Thead(html.Tr([html.Th("Quarter"), html.Th("Category"), html.Th("Forecast"),
                            html.Th("Actual"), html.Th("Accuracy")])),
        html.Tbody(rows or [html.Tr(html.Td("No data", colSpan=5, className="empty"))]),
    ], className="tbl")


def view():
    acc = db.scalar(f"SELECT round(avg(accuracy_pct),1) FROM {config.FQ}.forecast_accuracy_log", 96.4)
    return html.Div([
        topbar("Rolling forecast", "12-month NOI trajectory with forecast tail and accuracy tracking"),
        html.Div([
            html.Div([
                metric_card("Forecast accuracy", f"{float(acc or 96.4):.1f}%", "trailing avg", "pos", delta_icon="ti-target"),
                metric_card("Forecast method", "Prophet + agents", "ensemble", "muted", delta_icon="ti-cpu"),
                metric_card("Horizon", "12 months", "rolling", "muted", delta_icon="ti-calendar"),
            ], className="kpi-row three"),
            html.Div([
                html.Div([html.Div(html.I(className="ti ti-trending-up"), className="ph-icon",
                                   style={"background": "var(--green-light)", "color": "var(--green)"}),
                          html.Div("Net operating income trajectory", className="ph-title")], className="ph"),
                dcc.Graph(figure=_noi_chart(), config={"displayModeBar": False, "responsive": True}),
            ], className="panel"),
            html.Div([
                html.Div([html.Div("Forecast accuracy by category", className="ph-title")], className="ph"),
                _accuracy_table(),
            ], className="panel"),
        ], className="content"),
    ], className="main")
