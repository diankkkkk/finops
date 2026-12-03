"""Page header with title, subtitle and contextual action buttons."""
from dash import html


def topbar(title, subtitle, actions=None):
    return html.Div([
        html.Div([
            html.Div(title, className="page-title"),
            html.Div(subtitle, className="page-sub"),
        ], className="page-meta"),
        html.Div(actions or [], className="tbar-actions"),
    ], className="topbar")
