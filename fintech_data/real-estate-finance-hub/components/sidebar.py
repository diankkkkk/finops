"""Left navigation sidebar with brand identity."""
from dash import html, dcc

from config import BRAND

NAV = [
    ("Analytics", [
        ("overview", "ti-layout-dashboard", "Overview", "/", None),
        ("expenses", "ti-receipt", "Expenses", "/expenses", None),
        ("forecast", "ti-trending-up", "Forecast", "/forecast", None),
        ("scenarios", "ti-adjustments-horizontal", "Scenarios", "/scenarios", None),
        ("insights", "ti-bulb", "Insights", "/insights", "5"),
    ]),
    ("Agents", [
        ("agents", "ti-robot", "All agents", "/agents", "6"),
        ("history", "ti-clock", "Run history", "/history", None),
        ("alerts", "ti-bell", "Alerts", "/alerts", "2"),
    ]),
    ("Data", [
        ("properties", "ti-home", "Properties", "/properties", None),
        ("integrations", "ti-plug", "Integrations", "/integrations", None),
        ("settings", "ti-settings", "Settings", "/settings", None),
    ]),
]


def _item(item, active_path):
    _id, icon, label, route, badge = item
    cls = "nav-item active" if route == active_path else "nav-item"
    kids = [html.I(className=f"ti {icon}"), html.Span(label)]
    if badge:
        kids.append(html.Span(badge, className="nav-badge"))
    return dcc.Link(kids, href=route, className=cls)


def sidebar(active_path="/"):
    sections = []
    for label, items in NAV:
        sections.append(html.Div([
            html.Div(label, className="nav-label"),
            *[_item(it, active_path) for it in items],
        ], className="nav-section"))
    return html.Div([
        html.Div([
            html.Div(html.I(className="ti ti-home-2"), className="logo-icon"),
            html.Div([
                html.Div(BRAND["app_short"], className="logo-text"),
                html.Div(BRAND["logo_sub"], className="logo-sub"),
            ]),
        ], className="logo-wrap"),
        *sections,
        html.Div(html.Div([
            html.Div(BRAND["persona_initials"], className="avatar"),
            html.Div([
                html.Div(BRAND["persona_name"], className="user-name"),
                html.Div(BRAND["persona_role_line"], className="user-role"),
            ]),
        ], className="user-row"), className="nav-bottom"),
    ], className="sidebar")
