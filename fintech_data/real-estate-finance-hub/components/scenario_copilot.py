"""Scenario Copilot — a conversational scenario-planning agent for the Scenarios tab.

Claude (Databricks serving) orchestrates three tools:
  • apply_scenario_levers → translate a plain-English "what if" into lever values,
    which update the on-screen levers and reproject NOI/margin (instant).
  • query_financials → fast read-only SQL over real_estate_finance_hub.finance (quick numbers).
  • ask_genie → delegate a deeper data question to the Genie space (authoritative).
"""
import os
import json

from dash import html, dcc, Input, Output, State, ALL, ctx, no_update

import config
from utils import llm, db
from agents.scenario_agent import ScenarioAgent, DEFAULT_LEVERS

AGENT = ScenarioAgent()
# Use the workspace's accessible Claude endpoint. (Haiku would be faster but isn't
# granted here.) Snappiness comes from the fast-SQL bias + the "thinking" indicator.
COPILOT_MODEL = os.environ.get("RFH_COPILOT_MODEL", config.LLM_ENDPOINT)

SYSTEM = (
    f"You are the {config.BRAND['app_short']} Scenario Copilot — a financial scenario-planning agent for "
    f"{config.BRAND['company_name']} (a {config.BRAND['industry']}). Help the user model expense/revenue/forecast scenarios and understand "
    "margin drivers.\n\n"
    "Base plan: quarterly revenue $46.5M, expenses $35.1M, NOI margin 24.5%, occupancy 95.2%, "
    "cap-rate hurdle 5.5%. Scenario levers (set ABSOLUTE values): annual_growth_rate (%), "
    "occupancy_change (pp vs 95.2%), rent_escalation (%), maintenance_cost_change (%), "
    "ga_efficiency (% savings), capex_per_property (%).\n\n"
    "When the user describes a 'what if' (e.g. 'gas prices up 10%', 'occupancy drops 2pp', "
    "'cut maintenance 5%'), CALL apply_scenario_levers with the implied lever values — this moves the "
    "on-screen levers and reprojects the outcome. Map energy / fuel / utility / insurance cost increases "
    "to maintenance_cost_change (operating-cost proxy). After applying, state the projected net-income "
    "delta and NOI margin.\n\n"
    "For data / analytical questions (what's eroding margin, expense trends, how a change historically "
    "moved margin, time-to-impact), DEFAULT to query_financials — it is fast (~2-3s). Only call ask_genie "
    "when the user explicitly asks for Genie or a governed deep-dive (it is authoritative but ~15s). "
    "Always be specific with dollars and percentages, and when relevant note the time-to-impact "
    "(forecast horizon).\n\n"
    f"SQL tables live in {config.FQ}: monthly_financials (month, market, revenue, expenses, noi, "
    "noi_margin_pct, occupancy_pct, is_forecast, year), expense_transactions (date, amount, category, "
    "market, budget, year, quarter), revenue_transactions, acquisition_pipeline. "
    "MARKET COVERAGE: monthly_financials and revenue/expense_transactions contain every market that has "
    "data (e.g. 'Las Vegas' is present); anomaly_alerts and budget_variance_log are SPARSE — they only "
    "hold flagged markets. To check if a market exists, query `SELECT DISTINCT market FROM "
    "monthly_financials` and match the exact label. NEVER tell the user a market is missing or "
    "mislabeled from an empty result on a sparse table or a single query. "
    "Keep replies under 110 words.")

CHIPS = ["What's driving margin erosion?",
         "Gas prices up 10% — how does that hit margin?",
         "Occupancy drops 2pp and maintenance rises 10%",
         "How long until rent escalation shows up in margin?"]

LEVER_KEYS = list(DEFAULT_LEVERS.keys())

TOOLS = [
    {"type": "function", "function": {
        "name": "apply_scenario_levers",
        "description": "Apply scenario lever values (absolute) and return the reprojected outcome. Keys: "
                       "annual_growth_rate, occupancy_change, rent_escalation, maintenance_cost_change, "
                       "ga_efficiency, capex_per_property.",
        "parameters": {"type": "object", "properties": {"levers": {"type": "object"}}, "required": ["levers"]}}},
    {"type": "function", "function": {
        "name": "query_financials",
        "description": f"Run a read-only SQL SELECT against the Delta tables in {config.FQ}.",
        "parameters": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}}},
    {"type": "function", "function": {
        "name": "ask_genie",
        "description": "Ask the Genie space a natural-language data question for an authoritative, "
                       "governed answer (slower). Use for deeper analysis of margin drivers / trends.",
        "parameters": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}}},
]


def _wc():
    from databricks.sdk import WorkspaceClient
    p = os.environ.get("DATABRICKS_CONFIG_PROFILE")
    return WorkspaceClient(profile=p) if p else WorkspaceClient()


def _ask_genie(question):
    from datetime import timedelta
    sid = config.GENIE_SPACE_ID
    try:
        w = _wc()
        msg = w.genie.start_conversation_and_wait(sid, question, timeout=timedelta(seconds=12))
        m = w.genie.get_message(sid, msg.conversation_id, msg.message_id)
        parts = []
        for a in (getattr(m, "attachments", None) or []):
            if getattr(a, "text", None) and a.text.content:
                parts.append(a.text.content)
            elif getattr(a, "query", None):
                try:
                    res = w.genie.get_message_attachment_query_result(
                        sid, msg.conversation_id, msg.message_id, a.attachment_id)
                    data = (res.statement_response.result.data_array
                            if res.statement_response and res.statement_response.result else None)
                    if data:
                        parts.append("Rows: " + json.dumps(data[:10]))
                except Exception:
                    pass
        return " ".join(parts) or "Genie ran the query but returned no summary."
    except Exception as e:  # noqa
        return ("(Genie took too long — answer the user now using query_financials instead.)"
                if "timeout" in str(e).lower() or "deadline" in str(e).lower()
                else f"(Genie unavailable — use query_financials instead: {str(e)[:90]})")


def _exec_tool(name, args, captured):
    try:
        if name == "apply_scenario_levers":
            levers = {k: v for k, v in (args.get("levers") or {}).items()
                      if k in LEVER_KEYS and isinstance(v, (int, float))}
            if levers:
                captured["levers"] = levers
            return json.dumps(AGENT.calculate_projections(levers))
        if name == "query_financials":
            sql = (args.get("sql") or "").strip().rstrip(";")
            if not (sql.lower().startswith("select") or sql.lower().startswith("with")):
                return "Only read-only SELECT queries are permitted."
            dfr, err = db.try_query(sql + " LIMIT 50")
            if err:
                return (f"SQL error: {err}. Fix the columns/filters and retry — do NOT conclude the "
                        f"market or data is missing.")
            return (dfr.to_json(orient="records") if not dfr.empty
                    else "[] (the query ran successfully but matched no rows)")
        if name == "ask_genie":
            return _ask_genie(args.get("question") or "")
    except Exception as e:  # noqa
        return f"tool error: {str(e)[:160]}"
    return "unknown tool"


def run(history):
    captured = {}
    messages = [{"role": m["role"], "content": m["content"]} for m in history if m["role"] in ("user", "assistant")]
    for _ in range(4):
        msg = llm.chat_raw(messages, system=SYSTEM, tools=TOOLS, max_tokens=600, model=COPILOT_MODEL)
        if not msg:
            return "The copilot is temporarily unavailable.", captured
        tool_calls = msg.get("tool_calls")
        if not tool_calls:
            return (msg.get("content") or "").strip() or "Done.", captured
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": tool_calls})
        for tc in tool_calls:
            fn = tc["function"]["name"]
            try:
                fa = json.loads(tc["function"].get("arguments") or "{}")
            except Exception:
                fa = {}
            messages.append({"role": "tool", "tool_call_id": tc.get("id", fn),
                             "content": str(_exec_tool(fn, fa, captured))[:4000]})
    msg = llm.chat_raw(messages, system=SYSTEM, max_tokens=500, model=COPILOT_MODEL)
    return ((msg or {}).get("content") or "Done.").strip(), captured


def _bubble(m):
    if m["role"] == "user":
        return html.Div(m["content"], className="msg user")
    if m.get("pending"):
        return html.Div(html.Div([html.Span(className="td"), html.Span(className="td"),
                                  html.Span(className="td")], className="typing-dots"),
                        className="msg bot")
    return html.Div(dcc.Markdown(m["content"], className="md"), className="msg bot")


def panel():
    welcome = {"role": "assistant",
               "content": "I'm your scenario copilot. Tell me a what-if — “gas prices up 10%”, “occupancy "
                          "drops 2pp” — and I'll adjust the levers and reproject. Or ask a data question "
                          "like “what's driving margin erosion?”"}
    genie_url = f"{config.WORKSPACE_HOST}/genie/rooms/{config.GENIE_SPACE_ID}?o={config.WORKSPACE_ORG}"
    return html.Div([
        html.Div([
            html.Div(html.I(className="ti ti-sparkles"), className="ph-icon",
                     style={"background": "var(--coral-light)", "color": "var(--coral)"}),
            html.Span("Scenario copilot — model in plain English", className="ph-title"),
            html.Span("Genie + Claude", className="ph-badge badge-run"),
            html.A([html.I(className="ti ti-external-link"), " Open in Genie"], href=genie_url,
                   target="_blank", className="link", style={"marginLeft": "auto"}),
        ], className="ph"),
        dcc.Store(id="sc-copilot-history", data=[welcome]),
        html.Div([_bubble(welcome)], id="sc-copilot-body", className="sc-copilot-body"),
        html.Div([html.Div(c, className="chat-pill", id={"type": "sc-chip", "i": i})
                  for i, c in enumerate(CHIPS)], className="chat-pills", style={"padding": "8px 0"}),
        html.Div([
            dcc.Textarea(id="sc-copilot-input", className="chat-input", rows=1,
                         style={"flex": "1"}, placeholder="Describe a scenario or ask a question…"),
            html.Button(html.I(className="ti ti-send"), id="sc-copilot-send", className="chat-send"),
        ], className="chat-input-wrap", style={"border": "none", "padding": "0"}),
    ], className="panel")


def register(app):
    # Phase 1: append the user message + a "thinking" placeholder and return
    # immediately, so the UI feels responsive (no frozen input box).
    @app.callback(
        Output("sc-copilot-history", "data"),
        Output("sc-copilot-input", "value"),
        Input("sc-copilot-send", "n_clicks"),
        Input("sc-copilot-input", "n_submit"),
        Input({"type": "sc-chip", "i": ALL}, "n_clicks"),
        State("sc-copilot-input", "value"),
        State("sc-copilot-history", "data"),
        prevent_initial_call=True,
    )
    def on_send(_clk, _sub, chip_clicks, text, history):
        trig = ctx.triggered_id
        if isinstance(trig, dict) and trig.get("type") == "sc-chip":
            if not any(chip_clicks or []):
                return no_update, no_update
            text = CHIPS[trig["i"]]
        if not text or not text.strip():
            return no_update, no_update
        history = (history or []) + [{"role": "user", "content": text.strip()},
                                    {"role": "assistant", "content": "", "pending": True}]
        return history, ""

    # Phase 2: when a pending placeholder exists, compute the real reply and
    # apply any captured levers.
    @app.callback(
        Output("sc-copilot-history", "data", allow_duplicate=True),
        Output("scenario-levers-store", "data", allow_duplicate=True),
        Input("sc-copilot-history", "data"),
        prevent_initial_call=True,
    )
    def respond(history):
        if not history or not history[-1].get("pending"):
            return no_update, no_update
        convo = [m for m in history if not m.get("pending")]
        reply, captured = run(convo)
        convo.append({"role": "assistant", "content": reply})
        new_levers = {**captured["levers"], "_src": "copilot"} if captured.get("levers") else no_update
        return convo, new_levers

    @app.callback(Output("sc-copilot-body", "children"), Input("sc-copilot-history", "data"))
    def render(history):
        return [_bubble(m) for m in (history or [])]
