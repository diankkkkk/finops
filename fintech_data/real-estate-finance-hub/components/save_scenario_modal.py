"""Save-scenario snapshot modal."""
from dash import html, dcc


def save_scenario_modal():
    return html.Div(id="save-modal", style={"display": "none"}, children=html.Div([
        html.Div([
            html.Div("Save scenario snapshot", className="ph-title"),
            html.Div("Capture current lever values and projections for comparison.",
                     className="ph-sub", style={"marginTop": "4px"}),
            dcc.Input(id="save-name", className="chat-input", placeholder="Scenario name",
                      style={"width": "100%", "marginTop": "12px"}),
            dcc.Textarea(id="save-desc", className="chat-input", placeholder="Description (optional)",
                         rows=2, style={"width": "100%", "marginTop": "8px"}),
            html.Div([
                html.Button("Cancel", id="save-cancel", className="tbtn"),
                html.Button("Save", id="save-confirm", className="tbtn primary"),
            ], style={"display": "flex", "gap": "8px", "justifyContent": "flex-end", "marginTop": "12px"}),
        ], className="panel", style={"width": "380px"}),
    ], style={"position": "fixed", "inset": "0", "background": "rgba(0,0,0,.35)",
              "display": "flex", "alignItems": "center", "justifyContent": "center", "zIndex": "1000"}))
