"""Demo settings panel — in-app rebrand + retheme, opened from the top-right badge.

Presenters click their persona badge to rename the persona / app / company and
recolor the UI live (see settings.py for how overrides are applied + persisted).
Wiring (open/close, preset swatches, Apply/Reset) lives in app.py.
"""
from dash import html, dcc

import config
import settings


def _field(label, _id, value, placeholder=""):
    return html.Div([
        html.Div(label, className="ds-label"),
        dcc.Input(id=_id, value=value, className="chat-input", placeholder=placeholder,
                  style={"width": "100%"}),
    ], className="ds-field")


def demo_settings_modal():
    b = config.BRAND
    swatches = [
        html.Button(id={"type": "ds-preset", "accent": hexv}, className="ds-swatch",
                    title=name.title(), style={"background": hexv})
        for name, hexv in settings.PRESETS.items()
    ]
    return html.Div(id="demo-settings-modal", style={"display": "none"}, children=html.Div([
        html.Div([
            html.Div([
                html.Div("Demo settings", className="ds-title"),
                html.Button(html.I(className="ti ti-x"), id="ds-close", className="ds-x"),
            ], className="ds-head"),
            html.Div("Rebrand and recolor the app live for this demo. Changes persist "
                     "on this workspace until you reset.", className="ds-desc"),

            _field("Your name", "ds-persona-name", b["persona_name"]),
            _field("Your role", "ds-persona-role", b["persona_role"]),
            _field("App name", "ds-app-name", b["app_name"]),
            _field("Company name", "ds-company-name", b["company_name"]),
            _field("Tagline", "ds-tagline", b["tagline"]),

            html.Div([
                html.Div("Accent theme", className="ds-label"),
                html.Div(swatches, className="ds-swatches"),
                html.Div([
                    html.Span("Custom color", className="ds-label", style={"margin": "0"}),
                    dcc.Input(id="ds-accent", type="color", className="ds-color",
                              value=config.COLORS["coral"]),
                ], className="ds-custom"),
            ], className="ds-field"),

            html.Div(id="ds-status", className="ds-status"),
            html.Div([
                html.Button("Reset to default", id="ds-reset", className="tbtn"),
                html.Div(style={"flex": "1"}),
                html.Button("Cancel", id="ds-cancel", className="tbtn"),
                html.Button("Apply", id="ds-save", className="tbtn primary"),
            ], className="ds-foot"),
        ], className="panel ds-card"),
    ], className="ds-overlay"))
