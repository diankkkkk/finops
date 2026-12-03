"""Alerts — anomalies + budget breaches."""
from dash import html

import config
from utils import db
from components.topbar import topbar


def _anomaly_table():
    df = db.query(f"SELECT detected_at, market, category, amount, zscore, status FROM {config.FQ}.anomaly_alerts "
                  f"ORDER BY detected_at DESC LIMIT 20")
    rows = []
    for _, r in df.iterrows():
        pill = {"open": "coral", "investigating": "gold", "auto-resolved": "green"}.get(r["status"], "gray")
        rows.append(html.Tr([
            html.Td(str(r["detected_at"])[:16]), html.Td(r["market"]), html.Td(r["category"]),
            html.Td(f"${float(r['amount']):,.0f}"), html.Td(f"{float(r['zscore']):.1f}"),
            html.Td(html.Span(r["status"], className=f"pill {pill}")),
        ]))
    return html.Table([
        html.Thead(html.Tr([html.Th("Detected"), html.Th("Market"), html.Th("Category"),
                            html.Th("Amount"), html.Th("Z-score"), html.Th("Status")])),
        html.Tbody(rows or [html.Tr(html.Td("None", colSpan=6, className="empty"))]),
    ], className="tbl")


def _budget_table():
    df = db.query(f"SELECT market, category, budget_amount, actual_amount, variance_pct FROM {config.FQ}.budget_variance_log "
                  f"ORDER BY variance_pct DESC LIMIT 20")
    rows = []
    for _, r in df.iterrows():
        v = float(r["variance_pct"])
        pill = "coral" if v > 5 else ("gold" if v > 0 else "green")
        rows.append(html.Tr([
            html.Td(r["market"]), html.Td(r["category"]),
            html.Td(f"${float(r['budget_amount'])/1e6:.1f}M"), html.Td(f"${float(r['actual_amount'])/1e6:.1f}M"),
            html.Td(html.Span(f"{'+' if v >= 0 else ''}{v:.0f}%", className=f"pill {pill}")),
        ]))
    return html.Table([
        html.Thead(html.Tr([html.Th("Market"), html.Th("Category"), html.Th("Budget"),
                            html.Th("Actual"), html.Th("Variance")])),
        html.Tbody(rows or [html.Tr(html.Td("None", colSpan=5, className="empty"))]),
    ], className="tbl")


def view():
    return html.Div([
        topbar("Alerts", "Anomaly detections and budget breaches"),
        html.Div([
            html.Div([html.Div([html.Div(html.I(className="ti ti-wave-sine"), className="ph-icon",
                                          style={"background": "#F4F0FA", "color": "#7B5CC8"}),
                                html.Div("Anomaly alerts", className="ph-title")], className="ph"),
                      _anomaly_table()], className="panel"),
            html.Div([html.Div([html.Div(html.I(className="ti ti-alarm"), className="ph-icon",
                                          style={"background": "var(--gold-light)", "color": "var(--gold)"}),
                                html.Div("Budget breaches", className="ph-title")], className="ph"),
                      _budget_table()], className="panel"),
        ], className="content"),
    ], className="main")
