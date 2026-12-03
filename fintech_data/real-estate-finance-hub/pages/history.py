"""Agent run history — clickable rows open a run-detail drawer with the step
timeline and (for runs made this session) the artifact the agent produced."""
import json

from dash import html, dcc, Input, Output, State, ALL, ctx, no_update

import config
import agents as agents_mod
from utils import db
from components.topbar import topbar

C = config.COLORS
STATUS_PILL = {"success": "green", "alert": "gold", "failed": "coral", "running": "coral"}
STEP_ICON = {
    "done":    ("ti-circle-check",   C["green"]),
    "success": ("ti-circle-check",   C["green"]),
    "alert":   ("ti-alert-triangle", C["gold"]),
    "active":  ("ti-loader-2",       C["coral"]),
    "failed":  ("ti-circle-x",       C["red"]),
    "pending": ("ti-circle-dot",     C["text3"]),
}

RUN_COLS = ("run_id, agent_id, status, started_at, completed_at, triggered_by, steps_json")


def _rows(df):
    rows = []
    if not df.empty:
        for _, r in df.iterrows():
            name = agents_mod.AGENT_META.get(r["agent_id"], {}).get("name", r["agent_id"])
            st = r["status"]
            rows.append(html.Tr([
                html.Td(name), html.Td(str(r["started_at"])[:19]),
                html.Td(html.Span(st, className=f"pill {STATUS_PILL.get(st, 'gray')}")),
                html.Td(r["triggered_by"]), html.Td(r["run_id"], className="muted"),
                html.Td(html.I(className="ti ti-chevron-right"), className="muted"),
            ], id={"type": "run-open", "run_id": r["run_id"]}, className="clickable", n_clicks=0))
    return rows or [html.Tr(html.Td("No runs yet", colSpan=6, className="empty"))]


def _table():
    df = db.query(f"SELECT {RUN_COLS} FROM {config.FQ}.agent_run_history "
                  f"ORDER BY started_at DESC LIMIT 30", ttl=2)
    return html.Table([
        html.Thead(html.Tr([html.Th("Agent"), html.Th("Started"), html.Th("Status"),
                            html.Th("Trigger"), html.Th("Run ID"), html.Th("")])),
        html.Tbody(_rows(df)),
    ], className="tbl")


def view():
    return html.Div([
        topbar("Run history", "Last 30 agent runs · click a row for the step timeline and output"),
        html.Div([
            dcc.Store(id="run-modal-state", data={"open": False}),
            html.Div([html.Div([html.Div("Agent runs", className="ph-title")], className="ph"),
                      _table()], className="panel"),
            html.Div(id="run-modal"),
        ], className="content"),
    ], className="main")


def _detail(run_id, activity):
    df = db.query(f"SELECT {RUN_COLS} FROM {config.FQ}.agent_run_history "
                  f"WHERE run_id='{run_id}'", ttl=2)
    if df.empty:
        return None
    r = df.iloc[0]
    meta = agents_mod.AGENT_META.get(r["agent_id"], {})
    name = meta.get("name", r["agent_id"])
    try:
        steps = json.loads(r["steps_json"])
    except Exception:
        steps = []

    timeline = []
    for s in steps:
        icon, color = STEP_ICON.get(s.get("status", "pending"), STEP_ICON["pending"])
        timeline.append(html.Div([
            html.I(className=f"ti {icon}", style={"color": color, "fontSize": "16px"}),
            html.Span(s.get("label", s.get("id", "")), style={"marginLeft": "8px"}),
            html.Span(s.get("status", ""), className="muted",
                      style={"marginLeft": "auto", "fontSize": "11px", "textTransform": "uppercase"}),
        ], className="srow", style={"display": "flex", "alignItems": "center", "padding": "7px 0"}))

    facts = [("Trigger", r["triggered_by"]), ("Started", str(r["started_at"])[:19]),
             ("Completed", str(r["completed_at"])[:19] if r["completed_at"] else "—"),
             ("Run ID", r["run_id"])]

    entry = next((e for e in (activity or []) if e.get("run_id") == run_id), None)
    art = []
    if entry:
        if entry.get("summary"):
            art.append(html.Div(entry["summary"], className="ins-run-body", style={"fontWeight": "600"}))
        if entry.get("title"):
            art.append(html.Div(entry["title"], className="ph-title",
                                style={"marginTop": "8px", "marginBottom": "2px"}))
        if entry.get("md"):
            art.append(dcc.Markdown(entry["md"], className="ins-run-body ins-md"))
    else:
        art.append(html.Div("Output is shown for runs triggered in this browser session.",
                            className="muted"))

    card = html.Div([
        html.Div([
            html.Div(html.I(className=f"ti {meta.get('icon', 'ti-robot')}"), className="tool-ico",
                     style={"width": "40px", "height": "40px", "fontSize": "20px"}),
            html.Div([html.Div(name, className="chat-hdr-title",
                               style={"fontSize": "16px", "color": "var(--text)"}),
                      html.Span(r["status"], className=f"pill {STATUS_PILL.get(r['status'], 'gray')}")],
                     style={"minWidth": "0"}),
            html.Button(html.I(className="ti ti-x"), id="run-close", className="chat-close",
                        style={"marginLeft": "auto", "color": "var(--text3)"}, n_clicks=0),
        ], className="tool-modal-hdr"),
        html.Div([
            html.Div([html.Div([html.Div(v, className="ins-fact-v"), html.Div(k, className="ins-fact-k")],
                               className="ins-fact") for k, v in facts], className="ins-fact-row"),
            html.Div("Step timeline", className="ph-title", style={"marginTop": "12px", "marginBottom": "2px"}),
            html.Div(timeline, className="step-list"),
            html.Div("Output", className="ph-title", style={"marginTop": "14px", "marginBottom": "2px"}),
            *art,
        ], className="tool-modal-body"),
    ], className="tool-modal", style={"width": "640px"})
    return html.Div([
        html.Button(id="run-scrim", className="modal-scrim", n_clicks=0),
        html.Div(card, className="modal-dialog"),
    ], className="modal-root")


def register(app):
    @app.callback(
        Output("run-modal-state", "data"),
        Input({"type": "run-open", "run_id": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )
    def open_run(clicks):
        t = ctx.triggered_id
        if not isinstance(t, dict) or not any(clicks or []):
            return no_update
        return {"open": True, "run_id": t["run_id"]}

    @app.callback(
        Output("run-modal-state", "data", allow_duplicate=True),
        Input("run-close", "n_clicks"), Input("run-scrim", "n_clicks"),
        prevent_initial_call=True,
    )
    def close_run(x, bg):
        if not (x or bg):
            return no_update
        return {"open": False}

    @app.callback(
        Output("run-modal", "children"),
        Input("run-modal-state", "data"),
        State("agent-activity-store", "data"),
    )
    def render_run_modal(state, activity):
        if not state or not state.get("open"):
            return None
        return _detail(state["run_id"], activity)
