"""Top navigation header + tab bar (InspectIQ-style shell)."""
from dash import html, dcc

from config import BRAND

TABS = [
    ("/", "ti-layout-dashboard", "Overview"),
    ("/forecast", "ti-trending-up", "Forecast"),
    ("/expenses", "ti-receipt", "Expenses"),
    ("/scenarios", "ti-adjustments-horizontal", "Scenarios"),
    ("/insights", "ti-bulb", "Insights"),
    ("/agents", "ti-tools", "Agent Tools"),
    ("/history", "ti-clock", "Run history"),
]


def header(active="/"):
    tabs = []
    for route, icon, label in TABS:
        is_active = route == active or (route == "/" and active in ("/", "/overview"))
        tabs.append(dcc.Link([html.I(className=f"ti {icon}"), html.Span(label)],
                             href=route, className="topnav-tab" + (" active" if is_active else "")))
    return html.Div([
        html.Div([
            html.Div([
                html.Div(html.I(className="ti ti-home-2"), className="topnav-logo"),
                html.Div([
                    html.Div(BRAND["app_name"], className="topnav-title"),
                    html.Div(f"{BRAND['company_name']} · {BRAND['tagline']}",
                             className="topnav-tagline"),
                ]),
            ], className="topnav-brand"),
            html.Div([
                html.Div("Powered by Databricks", className="topnav-powered"),
                html.Div([
                    html.Div(BRAND["persona_initials"], className="topnav-avatar"),
                    html.Div([
                        html.Div(BRAND["persona_name"], className="topnav-user"),
                        html.Div(BRAND["persona_role_line"], className="topnav-role"),
                    ], className="topnav-userwrap"),
                    html.I(className="ti ti-chevron-down",
                           style={"color": "#9AAABB", "fontSize": "14px"}),
                ], className="topnav-badge", id="demo-settings-open",
                    title="Demo settings — rebrand & retheme"),
            ], className="topnav-right"),
        ], className="topnav-top"),
        html.Div(tabs, className="topnav-tabs"),
    ], className="topnav")
