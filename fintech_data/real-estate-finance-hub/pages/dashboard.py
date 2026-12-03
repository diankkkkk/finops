"""Embedded Databricks AI/BI (Lakeview) dashboard — expense & revenue forecast."""
from dash import html

import config
from components.topbar import topbar


def view():
    subtitle = f"Embedded Databricks AI/BI dashboard · live from {config.FQ}"
    # Portable build: if the dashboard hasn't been published/wired yet, show a
    # hint instead of a broken iframe.
    if not (config.WORKSPACE_HOST and config.DASHBOARD_ID):
        return html.Div([
            topbar("Expense & revenue forecast", subtitle),
            html.Div(html.Div([
                html.I(className="ti ti-chart-histogram",
                       style={"fontSize": "32px", "color": "var(--text3)"}),
                html.Div("No dashboard wired yet.", style={"marginTop": "10px", "fontWeight": 600}),
                html.Div("Run setup/02_build_dashboard.py, then set RFH_WORKSPACE_HOST, "
                         "RFH_WORKSPACE_ID and RFH_DASHBOARD_ID.",
                         className="muted", style={"marginTop": "4px", "fontSize": "12px"}),
            ], className="panel", style={"textAlign": "center", "padding": "40px"}), className="content"),
        ], className="main")

    embed = f"{config.WORKSPACE_HOST}/embed/dashboardsv3/{config.DASHBOARD_ID}?o={config.WORKSPACE_ORG}"
    open_url = f"{config.WORKSPACE_HOST}/dashboardsv3/{config.DASHBOARD_ID}/published?o={config.WORKSPACE_ORG}"
    return html.Div([
        topbar("Expense & revenue forecast", subtitle,
               actions=[html.A([html.I(className="ti ti-external-link"), " Open in Databricks"],
                               href=open_url, target="_blank", className="tbtn")]),
        html.Div([
            html.Iframe(src=embed, style={"width": "100%", "height": "calc(100vh - 210px)",
                                          "minHeight": "640px", "border": "0", "borderRadius": "10px"}),
        ], className="content"),
    ], className="main")
