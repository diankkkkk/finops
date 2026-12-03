"""Right-rail AI assistant with Claude tool-calling against Databricks serving."""
import json

from dash import html, dcc, Input, Output, State, no_update, ctx, ALL

import config
from config import BRAND
from utils import llm, db
import agents
from agents.scenario_agent import ScenarioAgent

SYSTEM_PROMPT = (
    f"You are a finance assistant embedded in the {BRAND['app_name']} for {BRAND['company_name']}, "
    f"a {BRAND['industry']}. "
    "You have access to portfolio financial data via Databricks SQL, can trigger agentic workflows, "
    "interpret scenario lever changes, and explain forecast results.\n\n"
    f"Context: {BRAND['portfolio_desc']}. Key metrics: NOI margin "
    "(current 24.5%), FFO, same-store revenue growth, occupancy (95.2%). Cap-rate hurdle 5.5%. "
    "Base quarterly revenue $46.5M, expenses $35.1M. Markets: Phoenix, Atlanta, Dallas, Charlotte, "
    "Nashville, Tampa, Denver, Las Vegas, Indianapolis, Jacksonville, Raleigh, Orlando.\n\n"
    f"All SQL tables live in {config.FQ}. Core tables: "
    "revenue_transactions (date, market, category, amount, property_id, year); "
    "expense_transactions (date, market, category, amount, property_id, vendor, year, budget); "
    "monthly_financials (month, market, revenue, expenses, noi, noi_margin_pct, occupancy_pct, is_forecast, year); "
    "property_master (property_id, market, state, sq_ft, bedrooms, year_built, acquisition_date, current_rent, is_occupied); "
    "budget_variance_log (market, category, budget_amount, actual_amount, variance_pct); "
    "anomaly_alerts (alert_id, detected_at, market, category, amount, zscore, status); "
    "acquisition_pipeline, saved_scenarios, agent_run_history, forecast_accuracy_log, ft_gl_detail, "
    "account_hierarchy, dim_geography. "
    "NOTE: anomaly_alerts orders by detected_at (NOT created_at); active alerts have "
    "status IN ('open','investigating'). If a query errors, fix the columns and retry — never report "
    "a table as empty unless a successful query returned zero rows.\n\n"
    "Be concise, data-driven and specific. Always include dollar amounts and percentages. "
    "When a user describes a scenario in plain English, call apply_scenario_levers with the extracted "
    "lever values. When asked to run a workflow, call trigger_agent. Prefer querying real data with "
    "query_financials over guessing. Keep answers under 130 words.")

SUGGESTED = ["What is the Q3 NOI forecast?", "Which markets are over budget?",
             "What if occupancy drops 2pp and maintenance rises 10%?",
             "Run the acquisition screener for Atlanta", "Generate this week's board narrative",
             "Show me the latest anomaly alerts"]

TOOLS = [
    {"type": "function", "function": {
        "name": "query_financials",
        "description": f"Run a read-only SQL SELECT against the Delta tables in {config.FQ}.",
        "parameters": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}}},
    {"type": "function", "function": {
        "name": "trigger_agent",
        "description": "Trigger a named agentic workflow. agent_id one of: property_data_sync, "
                       "scenario_agent, anomaly_detector, budget_watchdog, report_narrator, "
                       "acquisition_screener, investor_reporting_agent.",
        "parameters": {"type": "object", "properties": {
            "agent_id": {"type": "string"}, "params": {"type": "object"}}, "required": ["agent_id"]}}},
    {"type": "function", "function": {
        "name": "apply_scenario_levers",
        "description": "Apply scenario lever values and return projections. Levers: annual_growth_rate, "
                       "occupancy_change, rent_escalation, maintenance_cost_change, ga_efficiency, "
                       "capex_per_property.",
        "parameters": {"type": "object", "properties": {"levers": {"type": "object"}}, "required": ["levers"]}}},
    {"type": "function", "function": {
        "name": "get_budget_alerts", "description": "Get active budget alerts with overage by market/category.",
        "parameters": {"type": "object", "properties": {}}}},
]


def _exec_tool(name, args, captured):
    try:
        if name == "query_financials":
            sql = (args.get("sql") or "").strip().rstrip(";")
            low = sql.lower()
            if not (low.startswith("select") or low.startswith("with")):
                return "Only read-only SELECT queries are permitted."
            df, err = db.try_query(sql + " LIMIT 50")
            if err:
                return (f"SQL error: {err}. Fix the column/table names and retry — do NOT conclude "
                        f"the table is empty.")
            return (df.to_json(orient="records") if not df.empty
                    else "[] (the query ran successfully but matched no rows)")
        if name == "trigger_agent":
            rid = agents.trigger_agent(args["agent_id"], args.get("params") or {})
            return json.dumps({"run_id": rid, "status": agents.get_agent_status(rid)["status"]})
        if name == "apply_scenario_levers":
            levers = args.get("levers") or {}
            captured["levers"] = levers
            proj = ScenarioAgent().calculate_projections(levers)
            return json.dumps(proj)
        if name == "get_budget_alerts":
            df = db.query(f"SELECT market, category, variance_pct, actual_amount, budget_amount "
                          f"FROM {config.FQ}.budget_variance_log WHERE variance_pct > 5 ORDER BY variance_pct DESC")
            return df.to_json(orient="records") if not df.empty else "[] (no active alerts)"
    except Exception as e:  # noqa
        return f"tool error: {str(e)[:160]}"
    return "unknown tool"


def run_chat(history):
    """history: list of {role, content}. Returns (reply_text, captured)."""
    captured = {}
    messages = [{"role": m["role"], "content": m["content"]} for m in history if m["role"] in ("user", "assistant")]
    for _ in range(4):
        msg = llm.chat_raw(messages, system=SYSTEM_PROMPT, tools=TOOLS, max_tokens=700)
        if not msg:
            return "The AI assistant is temporarily unavailable.", captured
        tool_calls = msg.get("tool_calls")
        if not tool_calls:
            return (msg.get("content") or "").strip(), captured
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": tool_calls})
        for tc in tool_calls:
            fn = tc["function"]["name"]
            try:
                fa = json.loads(tc["function"].get("arguments") or "{}")
            except Exception:
                fa = {}
            result = _exec_tool(fn, fa, captured)
            messages.append({"role": "tool", "tool_call_id": tc.get("id", fn), "content": str(result)[:4000]})
    # final synthesis if loop exhausted
    msg = llm.chat_raw(messages, system=SYSTEM_PROMPT, max_tokens=500)
    return ((msg or {}).get("content") or "Done.").strip(), captured


def _bubble(m):
    if m["role"] == "user":
        return html.Div(m["content"], className="msg user")
    if m.get("pending"):
        return html.Div(html.Div([html.Span(className="td"), html.Span(className="td"),
                                  html.Span(className="td")], className="typing-dots"),
                        className="msg bot")
    return html.Div(dcc.Markdown(m["content"], className="md"), className="msg bot")


WELCOME = {"role": "assistant",
           "content": f"Hi {BRAND['persona_name'].split()[0]} — I'm your {BRAND['assistant_name']}. "
                      "Ask about NOI, budget alerts, scenarios, or tell me to run an agent."}


def chat_fab():
    """Floating action button that opens/closes the popup chat."""
    return html.Button(html.I(className="ti ti-sparkles"), id="chat-fab", className="chat-fab",
                       title=BRAND["assistant_name"])


def chat_popup():
    """Popup chat window (hidden until the FAB is clicked)."""
    return html.Div([
        dcc.Store(id="chat-history-store", storage_type="session", data=[WELCOME]),
        html.Div([
            html.Div(html.I(className="ti ti-sparkles"), className="chat-hdr-ico"),
            html.Div([
                html.Div(BRAND["assistant_name"], className="chat-hdr-title"),
                html.Div([html.I(className="ti ti-point-filled"), "claude-sonnet-4-6 · live"],
                         className="chat-hdr-sub"),
            ]),
            html.Button(html.I(className="ti ti-x"), id="chat-close", className="chat-close"),
        ], className="chat-hdr"),
        html.Div([_bubble(WELCOME)], id="chat-body", className="chat-body"),
        html.Div([html.Div(p, className="chat-pill", id={"type": "chat-pill", "i": i})
                  for i, p in enumerate(SUGGESTED)], className="chat-pills"),
        html.Div([
            dcc.Input(id="chat-input", className="chat-input", type="text",
                      placeholder="Ask anything…", debounce=False),
            html.Button(html.I(className="ti ti-send"), id="chat-send", className="chat-send"),
        ], className="chat-input-wrap"),
    ], id="chat-popup", className="chat-popup", style={"display": "none"})


def register(app):
    @app.callback(
        Output("chat-popup", "style"),
        Output("chat-fab", "className"),
        Input("chat-fab", "n_clicks"),
        Input("chat-close", "n_clicks"),
        State("chat-popup", "style"),
        prevent_initial_call=True,
    )
    def toggle(_fab, _close, style):
        style = dict(style or {})
        showing = style.get("display") != "none"
        if ctx.triggered_id == "chat-close" or showing:
            style["display"] = "none"
            return style, "chat-fab"
        style["display"] = "flex"
        return style, "chat-fab open"

    # Phase 1: append the user message + a "thinking" placeholder and clear the
    # input immediately, so the chat feels responsive instead of frozen while the
    # (multi-step, tool-calling) reply is computed. Enter submits via dcc.Input's
    # n_submit; the Send button submits via n_clicks.
    @app.callback(
        Output("chat-history-store", "data"),
        Output("chat-input", "value"),
        Input("chat-send", "n_clicks"),
        Input("chat-input", "n_submit"),
        Input({"type": "chat-pill", "i": ALL}, "n_clicks"),
        State("chat-input", "value"),
        State("chat-history-store", "data"),
        prevent_initial_call=True,
    )
    def on_send(n_clicks, n_submit, pill_clicks, text, history):
        trig = ctx.triggered_id
        if isinstance(trig, dict) and trig.get("type") == "chat-pill":
            if not any(pill_clicks or []):
                return no_update, no_update
            text = SUGGESTED[trig["i"]]
        if not text or not text.strip():
            return no_update, no_update
        history = (history or []) + [{"role": "user", "content": text.strip()},
                                    {"role": "assistant", "content": "", "pending": True}]
        return history, ""

    # Phase 2: once a pending placeholder is on screen, compute the real reply and
    # apply any scenario levers the model captured.
    @app.callback(
        Output("chat-history-store", "data", allow_duplicate=True),
        Output("scenario-levers-store", "data", allow_duplicate=True),
        Input("chat-history-store", "data"),
        State("scenario-levers-store", "data"),
        prevent_initial_call=True,
    )
    def respond(history, levers_store):
        if not history or not history[-1].get("pending"):
            return no_update, no_update
        convo = [m for m in history if not m.get("pending")]
        reply, captured = run_chat(convo)
        convo.append({"role": "assistant", "content": reply})
        new_levers = no_update
        if captured.get("levers"):
            new_levers = {**(levers_store or {}), **captured["levers"], "_src": "chat"}
        return convo, new_levers

    @app.callback(
        Output("chat-body", "children"),
        Input("chat-history-store", "data"),
    )
    def render(history):
        return [_bubble(m) for m in (history or [])]
