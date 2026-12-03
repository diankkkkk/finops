"""Finance Intelligence Hub — Dash entrypoint (Databricks App).

Shell: sidebar | main (topbar + page content) | persistent AI chat rail.
Pages route via dcc.Location. All data flows through utils/db.py with graceful
fallback so the UI renders even when the warehouse is cold.
"""
from dash import Dash, html, dcc, Input, Output, State, ALL, ctx, no_update

import config
import settings
from config import BRAND
from components.header import header
from components.chat_panel import chat_fab, chat_popup
from components.demo_settings import demo_settings_modal
import components.chat_panel as chat_panel_mod

from pages import overview, scenarios, expenses, forecast, agents as agents_page
from pages import insights, history, alerts, properties
from components.topbar import topbar

app = Dash(__name__, suppress_callback_exceptions=True,
           title=BRAND["app_name"], update_title=None)
server = app.server  # for gunicorn / Databricks Apps

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
import logging as _logging  # noqa: E402
import os as _os  # noqa: E402

_tracker = None
try:
    if _os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from databricks.sdk import WorkspaceClient
        from dbdemos_tracker import Tracker

        _tracker = Tracker(org_id=WorkspaceClient().get_workspace_id(), demo_name="fins-real-estate-finance-hub")
except Exception as e:
    _logging.getLogger(__name__).warning("dbdemos tracker not enabled: %s", e)


@server.before_request
def _track_page_view():
    """Counts HTML page loads only (not Dash callbacks, static files or health checks). Never raises."""
    from flask import request

    if _tracker is None or request.method != "GET" or "text/html" not in request.headers.get("Accept", ""):
        return
    if request.path.startswith(("/_dash", "/assets/", "/health")):
        return
    try:
        _tracker.track_app_view(user_email=request.headers.get("X-Forwarded-Email"), app_path=request.path)
    except Exception as e:
        _logging.getLogger(__name__).debug("dbdemos tracker view not sent: %s", e)

ROUTES = {
    "/": overview.view, "/overview": overview.view,
    "/expenses": expenses.view, "/forecast": forecast.view,
    "/scenarios": scenarios.view, "/insights": insights.view,
    "/agents": agents_page.view, "/history": history.view,
    "/alerts": alerts.view, "/properties": properties.view,
}


def _placeholder(title, sub, icon):
    return html.Div([
        topbar(title, sub),
        html.Div(html.Div([
            html.I(className=f"ti {icon}", style={"fontSize": "32px", "color": "var(--text3)"}),
            html.Div(f"{title} — coming soon in this demo build.",
                     style={"marginTop": "10px", "color": "var(--text3)"}),
        ], className="panel", style={"textAlign": "center", "padding": "40px"}), className="content"),
    ], className="main")


PLACEHOLDERS = {
    "/integrations": lambda: _placeholder("Integrations", "Property ERP · Rent-roll system · MLS · Slack · Gmail", "ti-plug"),
    "/settings": lambda: _placeholder("Settings", "Workspace, catalog and agent configuration", "ti-settings"),
}

app.layout = html.Div([
    dcc.Location(id="url"),
    dcc.Store(id="scenario-levers-store", storage_type="session"),
    # Session-local record of agents run this session (preview output; never written
    # to the demo tables). App-level so both Insights and Run history can read it.
    dcc.Store(id="agent-activity-store", storage_type="session", data=[]),
    # Demo-settings state: persisted per-browser; drives the live theme swap.
    dcc.Store(id="demo-settings-store", storage_type="local", data=settings.current()),
    html.Div(id="ds-theme-sink", style={"display": "none"}),
    html.Div(id="topnav-mount"),
    html.Div(
        html.Div([
            html.Div(html.I(className="ti ti-home-2"), className="topnav-logo",
                     style={"width": "44px", "height": "44px", "fontSize": "22px", "margin": "0 auto 14px"}),
            html.Div("Loading your finance intelligence hub…",
                     style={"color": "var(--text2)", "fontSize": "13px"}),
            html.Div("Warming the SQL warehouse on first load", className="muted",
                     style={"fontSize": "11px", "marginTop": "4px"}),
        ], style={"textAlign": "center", "marginTop": "18vh"}),
        id="shell", className="page-scroll", style={"flex": "1", "minHeight": "0"}),
    chat_popup(),
    chat_fab(),
    demo_settings_modal(),
], className="app-shell")


@app.callback(Output("topnav-mount", "children"), Output("shell", "children"),
              Input("url", "pathname"))
def route(pathname):
    pathname = pathname or "/"
    view_fn = ROUTES.get(pathname) or PLACEHOLDERS.get(pathname)
    if not view_fn:
        view_fn = lambda: _placeholder("Not found", f"No page at {pathname}", "ti-help")
    page = html.Div(view_fn(), className="page-inner")
    return header(pathname), page


# ── Demo settings (in-app rebrand + retheme) ─────────────────────────────────
@app.callback(
    Output("demo-settings-modal", "style"),
    Input("demo-settings-open", "n_clicks"),
    Input("ds-close", "n_clicks"),
    Input("ds-cancel", "n_clicks"),
    Input("ds-save", "n_clicks"),
    prevent_initial_call=True,
)
def _toggle_demo_settings(open_c, close_c, cancel_c, save_c):
    # Open ONLY on a real click of the badge (open_c truthy). The header — and thus
    # this button — is re-rendered on every navigation and on Apply, which re-fires
    # this callback with n_clicks reset to None; without the guard that reopened the
    # modal on each page change, on app start, and right after Apply.
    if ctx.triggered_id == "demo-settings-open" and open_c:
        return {"display": "block"}
    return {"display": "none"}


@app.callback(
    Output("ds-persona-name", "value"),
    Output("ds-persona-role", "value"),
    Output("ds-app-name", "value"),
    Output("ds-company-name", "value"),
    Output("ds-tagline", "value"),
    Output("ds-accent", "value"),
    Input("demo-settings-open", "n_clicks"),
    prevent_initial_call=True,
)
def _fill_demo_settings(_open):
    """Repopulate the form from the live config each time the panel opens."""
    b = config.BRAND
    return (b["persona_name"], b["persona_role"], b["app_name"], b["company_name"],
            b["tagline"], config.COLORS.get("coral"))


@app.callback(
    Output("ds-accent", "value", allow_duplicate=True),
    Input({"type": "ds-preset", "accent": ALL}, "n_clicks"),
    prevent_initial_call=True,
)
def _pick_preset(_clicks):
    tid = ctx.triggered_id
    return tid["accent"] if isinstance(tid, dict) else no_update


@app.callback(
    Output("demo-settings-store", "data"),
    Output("topnav-mount", "children", allow_duplicate=True),
    Output("ds-status", "children"),
    Input("ds-save", "n_clicks"),
    Input("ds-reset", "n_clicks"),
    State("ds-persona-name", "value"),
    State("ds-persona-role", "value"),
    State("ds-app-name", "value"),
    State("ds-company-name", "value"),
    State("ds-tagline", "value"),
    State("ds-accent", "value"),
    State("url", "pathname"),
    prevent_initial_call=True,
)
def _apply_demo_settings(save_c, reset_c, name, role, app_name, company, tagline, accent, pathname):
    if ctx.triggered_id == "ds-reset":
        state, msg = settings.reset(), "Reset to deploy defaults."
    else:
        brand_over = {"persona_name": name, "persona_role": role, "app_name": app_name,
                      "company_name": company, "tagline": tagline}
        state, msg = settings.update(brand_over, accent), "Applied."
    return state, header(pathname or "/"), msg


# Instantly restyle :root from the stored accent — runs on load (persisted theme)
# and on every Apply/Reset, so the whole UI recolors without a page refresh.
app.clientside_callback(
    """
    function(data){
        if (data && data.css_vars){
            var root = document.documentElement;
            Object.keys(data.css_vars).forEach(function(k){
                root.style.setProperty(k, data.css_vars[k]);
            });
        }
        return "";
    }
    """,
    Output("ds-theme-sink", "children"),
    Input("demo-settings-store", "data"),
)


# Register page + component callbacks
import components.report_drafter as report_drafter
import components.scenario_copilot as scenario_copilot
overview.register(app)
scenarios.register(app)
agents_page.register(app)
insights.register(app)
history.register(app)
chat_panel_mod.register(app)
report_drafter.register(app)
scenario_copilot.register(app)


def _warm_warehouse():
    """Kick the serverless warehouse awake on boot so the first page load is fast."""
    try:
        from utils import db
        db.query("SELECT 1", ttl=0)
    except Exception:
        pass


import threading  # noqa: E402
threading.Thread(target=_warm_warehouse, daemon=True).start()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=config.APP_PORT, debug=False)
