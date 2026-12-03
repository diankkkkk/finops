"""AI-surfaced insights feed — anomalies, budget breaches, narratives.

Each insight is clickable: a detail modal opens with a plain-English description,
key facts, a tailored chart, and an "agent connection" panel that links the
insight back to the agent that surfaced it (re-run it, or have Claude explain it).
"""
import json
import os

import plotly.graph_objects as go
from dash import html, dcc, Input, Output, State, ALL, MATCH, ctx, no_update

import config
import agents
from utils import db, viz, llm
from components.topbar import topbar

S = config.PORTFOLIO_SCALE
C = config.COLORS

# kind → (agent that surfaced it, severity class, icon)
KIND_AGENT = {
    "budget": "budget_watchdog",
    "anomaly": "anomaly_detector",
    "narrative": "report_narrator",
}
KIND_LABEL = {"budget": "Budget", "anomaly": "Anomaly", "narrative": "Narrative"}
FILTERS = ["All", "Budget", "Anomaly", "Narrative"]


# ── Data model ────────────────────────────────────────────────────────────
def _build_insights():
    """Return a list of structured insight dicts (stable order → stable ids)."""
    items = []
    bv = db.query(f"SELECT market, category, variance_pct, actual_amount, budget_amount "
                  f"FROM {config.FQ}.budget_variance_log WHERE variance_pct > 5 ORDER BY variance_pct DESC")
    for _, r in bv.iterrows():
        items.append({
            "kind": "budget", "cls": "warn", "icon": "ti-alarm",
            "market": r["market"], "category": r["category"],
            "variance_pct": float(r["variance_pct"]),
            "actual": float(r["actual_amount"] or 0), "budget": float(r["budget_amount"] or 0),
            "title": f"{r['market']} {r['category']} is {float(r['variance_pct']):.0f}% over budget",
            "sub": "Budget watchdog · reallocation memo drafted",
        })
    an = db.query(f"SELECT market, category, amount, zscore, status FROM {config.FQ}.anomaly_alerts "
                  f"WHERE status IN ('open','investigating') ORDER BY zscore DESC")
    for _, r in an.iterrows():
        items.append({
            "kind": "anomaly", "cls": "neg", "icon": "ti-wave-sine",
            "market": r["market"], "category": r["category"],
            "amount": float(r["amount"] or 0), "zscore": float(r["zscore"] or 0),
            "status": r["status"],
            "title": f"Anomaly: {r['category']} in {r['market']} ${float(r['amount']):,.0f} (z={float(r['zscore']):.1f})",
            "sub": f"Anomaly detector · status {r['status']}",
        })
    nl = db.query(f"SELECT period, narrative_text FROM {config.FQ}.narrative_log ORDER BY created_at DESC LIMIT 1")
    if not nl.empty:
        txt = str(nl.iloc[0]["narrative_text"])
        items.append({
            "kind": "narrative", "cls": "pos", "icon": "ti-file-analytics",
            "period": str(nl.iloc[0]["period"]), "text": txt,
            "title": f"{nl.iloc[0]['period']} board narrative ready",
            "sub": txt[:160] + ("…" if len(txt) > 160 else ""),
        })
    for i, it in enumerate(items):
        it["id"] = i
    return items


# ── Feed cards ────────────────────────────────────────────────────────────
def _card(it):
    return html.Div([
        html.I(className=f"ti {it['icon']} insight-ico {it['cls']}"),
        html.Div([
            html.Div(it["title"], className="insight-main"),
            html.Div(it["sub"], className="insight-sub"),
            html.Div([html.Span(KIND_LABEL[it["kind"]], className="insight-chip"),
                      html.Span([html.I(className="ti ti-chevron-right"), "View details"],
                                className="insight-cta")], className="insight-foot"),
        ], style={"flex": "1", "minWidth": "0"}),
    ], className=f"insight clickable {it['cls']}", id={"type": "insight-open", "i": it["id"]})


def _feed(items, active="All"):
    shown = items if active == "All" else [it for it in items if KIND_LABEL[it["kind"]] == active]
    if not shown:
        return [html.Div("No active insights in this view.", className="empty")]
    return [_card(it) for it in shown]


def _pills(active="All"):
    return [html.Button(f, id={"type": "insight-filter", "f": f},
                        className="tag-pill" + (" active" if f == active else "")) for f in FILTERS]


# ── Charts per insight type ───────────────────────────────────────────────
def _chart(it):
    try:
        if it["kind"] == "budget":
            fig = go.Figure(go.Bar(
                x=["Budget", "Actual"],
                y=[it["budget"] * S / 1e6, it["actual"] * S / 1e6],
                marker_color=[C["text3"], C["gold"]],
                text=[f"${it['budget'] * S / 1e6:.1f}M", f"${it['actual'] * S / 1e6:.1f}M"],
                textposition="outside"))
            return viz.styled(fig, height=240,
                              yaxis=dict(tickprefix="$", ticksuffix="M", gridcolor="#EFEBE4"))
        if it["kind"] == "anomaly":
            df = db.query(
                f"SELECT date, amount FROM {config.FQ}.expense_transactions "
                f"WHERE market='{it['market']}' AND category='{it['category']}' ORDER BY date DESC LIMIT 60")
            fig = go.Figure()
            if not df.empty:
                df = df.iloc[::-1]
                y = [float(v) * S / 1e3 for v in df["amount"]]
                peak = y.index(max(y)) if y else 0
                fig.add_trace(go.Scatter(x=df["date"], y=y, mode="lines+markers",
                                         line=dict(color=C["navy"], width=2),
                                         marker=dict(size=5), name="Daily spend"))
                fig.add_trace(go.Scatter(x=[df["date"].iloc[peak]], y=[y[peak]], mode="markers",
                                         marker=dict(size=14, color=C["red"], symbol="circle-open",
                                                     line=dict(width=2.5)), name="Flagged"))
            return viz.styled(fig, height=240,
                              yaxis=dict(tickprefix="$", ticksuffix="K", gridcolor="#EFEBE4"))
        if it["kind"] == "narrative":
            df = db.query(f"SELECT month, sum(noi) noi, max(is_forecast) is_forecast "
                          f"FROM {config.FQ}.monthly_financials GROUP BY month ORDER BY month")
            fig = go.Figure()
            if not df.empty:
                df = df.tail(12)
                noi = [float(v) * S / 1e6 for v in df["noi"]]
                fig.add_trace(go.Scatter(x=df["month"], y=noi, mode="lines",
                                         line=dict(color=C["green"], width=2.5),
                                         fill="tozeroy", fillcolor="rgba(42,122,85,0.08)", name="NOI"))
            return viz.styled(fig, height=240,
                              yaxis=dict(tickprefix="$", ticksuffix="M", gridcolor="#EFEBE4"))
    except Exception:
        pass
    return go.Figure()


def _facts(it):
    if it["kind"] == "budget":
        over = (it["actual"] - it["budget"]) * S / 1e6
        return [("Market", it["market"]), ("Category", it["category"]),
                ("Variance", f"+{it['variance_pct']:.0f}%"), ("Overage", f"${over:.1f}M")]
    if it["kind"] == "anomaly":
        return [("Market", it["market"]), ("Category", it["category"]),
                ("Amount", f"${it['amount']:,.0f}"), ("Z-score", f"{it['zscore']:.1f}σ"),
                ("Status", it["status"].title())]
    if it["kind"] == "narrative":
        return [("Period", it["period"]), ("Source", "Report narrator"),
                ("Distribution", "Board + IR")]
    return []


def _description(it):
    if it["kind"] == "budget":
        return (f"Actual {it['category'].lower()} spend in {it['market']} is tracking "
                f"{it['variance_pct']:.0f}% above the approved budget. The budget watchdog flagged the "
                f"breach and drafted a reallocation memo. Review the actual-vs-budget gap below, then "
                f"re-run the watchdog to refresh the variance and proposed reallocation.")
    if it["kind"] == "anomaly":
        return (f"A {it['category'].lower()} transaction in {it['market']} of ${it['amount']:,.0f} scored "
                f"{it['zscore']:.1f} standard deviations from the category baseline — well outside normal "
                f"variation. The chart highlights the flagged point against recent daily spend. Re-run the "
                f"anomaly detector to re-score the feed, or ask Claude to explain the likely cause.")
    if it["kind"] == "narrative":
        t = (it["text"] or "").strip()
        # Put a leading "**Title**" on its own line so it reads as a heading.
        if t.startswith("**"):
            end = t.find("**", 2)
            if end != -1:
                t = t[:end + 2] + "\n\n" + t[end + 2:].lstrip()
        return t
    return ""


# ── AI explanation ────────────────────────────────────────────────────────
# Genie pulls the grounding data from the governed Genie space; Claude narrates it.
# If Genie doesn't answer within GENIE_DEADLINE seconds, fall back to Claude alone.
# Flip EXPLAIN_USE_GENIE to False to always use the fast Claude-only path.
EXPLAIN_USE_GENIE = True
GENIE_DEADLINE = 6.5  # seconds — past this, skip Genie and let Claude answer

_NARRATE_SYS = (
    f"You are the {config.BRAND['company_name']} finance assistant explaining one portfolio insight to a CFO. "
    "Respond in GitHub-flavored markdown with exactly this structure:\n"
    "- A one-sentence **bold headline** stating the finding with the key number.\n"
    "- One short paragraph (1-2 sentences) on the data-backed driver.\n"
    "- A final line that begins with `**Recommended action:**` followed by the action.\n"
    "Always include dollars and percentages. Be concise — no preamble, no extra headings.")


def _genie_question(it):
    if it["kind"] == "budget":
        return (f"For {it['market']}, break down {it['category']} actual spend vs budget and identify the "
                f"main driver of the overage. Give the numbers.")
    if it["kind"] == "anomaly":
        return (f"For {it['market']}, show recent {it['category']} spend and how the latest "
                f"${it['amount']:,.0f} charge compares to the normal range. Give the numbers.")
    return "Summarise the latest portfolio NOI, revenue and expense movement with the numbers."


def _genie_ground(it):
    """Ask the Genie space for grounding data, with a hard wall-clock deadline.
    Returns Genie's text/rows string, or None on timeout/failure."""
    from concurrent.futures import ThreadPoolExecutor, TimeoutError as FTimeout

    def _call():
        from datetime import timedelta
        from databricks.sdk import WorkspaceClient
        p = os.environ.get("DATABRICKS_CONFIG_PROFILE")
        w = WorkspaceClient(profile=p) if p else WorkspaceClient()
        sid = config.GENIE_SPACE_ID
        msg = w.genie.start_conversation_and_wait(sid, _genie_question(it),
                                                  timeout=timedelta(seconds=GENIE_DEADLINE))
        m = w.genie.get_message(sid, msg.conversation_id, msg.message_id)
        parts = []
        for a in (getattr(m, "attachments", None) or []):
            if getattr(a, "text", None) and a.text.content:
                parts.append(a.text.content)
            elif getattr(a, "query", None):
                res = w.genie.get_message_attachment_query_result(
                    sid, msg.conversation_id, msg.message_id, a.attachment_id)
                data = (res.statement_response.result.data_array
                        if res.statement_response and res.statement_response.result else None)
                if data:
                    parts.append("Rows: " + json.dumps(data[:10]))
        return " ".join(parts).strip() or None

    try:
        with ThreadPoolExecutor(max_workers=1) as ex:
            return ex.submit(_call).result(timeout=GENIE_DEADLINE + 1)
    except (FTimeout, Exception):  # noqa — timeout or Genie/SDK error → Claude alone
        return None


def _explain(it):
    """Return (text, used_genie). Genie grounds the data, Claude narrates; on Genie
    timeout/failure Claude answers alone from the facts on the card."""
    if EXPLAIN_USE_GENIE:
        grounding = _genie_ground(it)
        if grounding:
            text = llm.ask(
                f"Insight: {it['title']}. Known facts: {_facts(it)}.\n"
                f"Genie retrieved this grounding data from the Genie space:\n{grounding[:2500]}\n\n"
                f"Explain it for a CFO.", system=_NARRATE_SYS, max_tokens=320)
            return (text or "").strip(), True
    # fast path / fallback: Claude alone from the facts already on the card
    text = llm.ask(
        f"Explain this portfolio insight to a CFO in 3-4 sentences: what it means, the likely driver, "
        f"and the recommended next action. Insight: {it['title']}. Details: {_facts(it)}.",
        system=_NARRATE_SYS, max_tokens=300)
    return (text or "").strip(), False


# ── Detail modal ──────────────────────────────────────────────────────────
def _detail_modal(it):
    agent_id = KIND_AGENT[it["kind"]]
    meta = agents.AGENT_META.get(agent_id, {})
    facts = _facts(it)
    card = html.Div([
        html.Div([
            html.Div(html.I(className=f"ti {it['icon']}"), className="tool-ico",
                     style={"width": "40px", "height": "40px", "fontSize": "20px"}),
            html.Div([
                html.Div(it["title"], className="chat-hdr-title",
                         style={"fontSize": "16px", "color": "var(--text)"}),
                html.Span(KIND_LABEL[it["kind"]], className="insight-chip"),
            ], style={"minWidth": "0"}),
            html.Button(html.I(className="ti ti-x"), id="insight-close", className="chat-close",
                        style={"marginLeft": "auto", "color": "var(--text3)"}, n_clicks=0),
        ], className="tool-modal-hdr"),
        html.Div([
            dcc.Markdown(_description(it), className="tool-modal-desc ins-md"),
            html.Div([html.Div([html.Div(v, className="ins-fact-v"), html.Div(k, className="ins-fact-k")],
                               className="ins-fact") for k, v in facts], className="ins-fact-row"),
            html.Div([html.Div("Supporting detail", className="ph-title", style={"marginBottom": "4px"}),
                      dcc.Graph(figure=_chart(it), config={"displayModeBar": False, "responsive": True})],
                     className="ins-chart"),
            # ── Agent connection ──────────────────────────────────────────
            html.Div([
                html.Div([
                    html.Div(html.I(className=f"ti {meta.get('icon', 'ti-robot')}"), className="ins-agent-ico"),
                    html.Div([
                        html.Div(meta.get("name", agent_id), className="ins-agent-name"),
                        html.Div(meta.get("schedule_label", ""), className="ins-agent-sched"),
                    ]),
                    html.Span([html.Span(className="dot"), "Connected"], className="tool-live",
                              style={"marginLeft": "auto"}),
                ], className="ins-agent-hdr"),
                html.Div(meta.get("description", ""), className="ins-agent-desc"),
                html.Div([
                    html.Button([html.I(className="ti ti-player-play"), " Re-run agent"],
                                id="insight-run-btn", className="tbtn", n_clicks=0),
                    html.Button([html.I(className="ti ti-sparkles"), " Explain this insight"],
                                id="insight-explain-btn", className="tbtn ghost", n_clicks=0),
                ], className="ins-agent-actions"),
                dcc.Loading(html.Div(id="insight-run-out", className="ins-agent-out"),
                            type="dot", color=C["coral"]),
                dcc.Loading(html.Div(id="insight-explain-out", className="ins-agent-out"),
                            type="dot", color=C["coral"]),
            ], className="ins-agent"),
        ], className="tool-modal-body"),
    ], className="tool-modal", style={"width": "640px"})
    return html.Div([
        html.Button(id="insight-scrim", className="modal-scrim", n_clicks=0),
        html.Div(card, className="modal-dialog"),
    ], className="modal-root")


# ── Recommended mitigations (prescriptive) ────────────────────────────────
def _mitigations(items):
    """Turn the raw insights into a ranked, prescriptive action list, each tied to
    the agent that can execute it."""
    breaches = [it for it in items if it["kind"] == "budget"]
    anomalies = [it for it in items if it["kind"] == "anomaly"]
    recs = []
    for it in breaches[:2]:
        exposure = (it["actual"] - it["budget"]) * S / 1e6
        recs.append({
            "icon": "ti-arrows-exchange-2", "pri": "High", "cls": "warn",
            "title": f"Reallocate budget to cover {it['market']} {it['category']}",
            "impact": f"{it['variance_pct']:.0f}% over budget · ${exposure:.1f}M exposure",
            "agent": "budget_watchdog", "action": "Draft reallocation memo",
        })
    for it in anomalies[:1]:
        recs.append({
            "icon": "ti-zoom-scan", "pri": "High", "cls": "neg",
            "title": f"Investigate {it['category']} anomaly in {it['market']}",
            "impact": f"${it['amount']:,.0f} · {it['zscore']:.1f}σ from baseline",
            "agent": "anomaly_detector", "action": "Run triage",
        })
    if breaches:
        recs.append({
            "icon": "ti-chart-dots-3", "pri": "Medium", "cls": "muted",
            "title": "Re-baseline the rolling forecast & brief the board",
            "impact": "Refresh NOI guidance once reallocations land",
            "agent": "report_narrator", "action": "Draft board update",
        })
    return recs[:4]


def _mit_card(i, r):
    return html.Div([
        html.Div(html.I(className=f"ti {r['icon']}"), className=f"mit-ico {r['cls']}"),
        html.Div([
            html.Div([html.Span(r["pri"], className=f"mit-pri {r['cls']}"),
                      html.Span(r["title"], className="mit-title")], className="mit-titlewrap"),
            html.Div(r["impact"], className="mit-impact"),
        ], style={"flex": "1", "minWidth": "0"}),
        html.Div([
            html.Button([html.I(className="ti ti-player-play"), f" {r['action']}"],
                        id={"type": "mit-run", "i": i}, className="tbtn remedy", n_clicks=0),
        ], className="mit-actions"),
    ], className=f"mit-card {r['cls']}")


def _mitigations_panel(items):
    recs = _mitigations(items)
    if not recs:
        return html.Div()
    total = sum((it["actual"] - it["budget"]) for it in items if it["kind"] == "budget") * S / 1e6
    sub = (f"{len(recs)} prescriptive action{'s' if len(recs) != 1 else ''} to protect the forecast"
           + (f" · ~${total:.1f}M NOI at stake" if total > 0 else ""))
    return html.Div([
        html.Div([html.Div(html.I(className="ti ti-checkup-list"), className="ph-icon",
                           style={"background": "var(--coral-light)", "color": "var(--coral)"}),
                  html.Div([html.Div("Recommended mitigations", className="ph-title"),
                            html.Div(sub, className="ph-sub")])], className="ph"),
        html.Div([_mit_card(i, r) for i, r in enumerate(recs)], className="mit-list"),
    ], className="panel mit-panel")


# ── Page ──────────────────────────────────────────────────────────────────
def view():
    items = _build_insights()
    return html.Div([
        topbar("Insights", "AI-surfaced movements, anomalies and alerts across the portfolio · click any card"),
        html.Div([
            dcc.Store(id="insights-store", data=items),
            dcc.Store(id="mitigations-store", data=_mitigations(items)),
            dcc.Store(id="insight-modal-state", data={"open": False}),
            _mitigations_panel(items),
            dcc.Loading(html.Div(id="agent-output-panel"), type="dot", color=C["coral"]),
            html.Div(_pills(), id="insight-pills",
                     style={"display": "flex", "gap": "8px", "marginBottom": "14px", "flexWrap": "wrap"}),
            html.Div(_feed(items), id="insight-feed",
                     style={"display": "flex", "flexDirection": "column", "gap": "10px"}),
            html.Div(id="insight-modal"),
        ], className="content"),
    ], className="main")


# ── Shared: run an agent and record the artifact it produced (session-local) ─
def _run_entry(agent_id, source):
    """Run the agent (ephemeral — no demo-table writes) and return a store entry
    describing what it produced, for the session-local Agent output feed."""
    from datetime import datetime
    when = datetime.now().strftime("%H:%M:%S")
    name = agents.AGENT_META.get(agent_id, {}).get("name", agent_id)
    try:
        res = agents.execute_and_report(agent_id, {"triggered_by": source})
    except Exception as e:  # noqa
        return {"agent": name, "when": when, "error": str(e)[:160]}
    return {"agent": name, "when": when, "run_id": res.get("run_id"),
            "summary": res.get("what_changed"), "title": res.get("artifact_title"),
            "md": res.get("artifact_md")}


def _agent_output_card(e):
    head = html.Div([html.I(className="ti ti-circle-check"),
                     html.Span(f" {e['agent']} ran · {e.get('run_id', '')} · {e.get('when', '')}")],
                    className="ins-run-head")
    if e.get("error"):
        return html.Div([head, html.Div(f"Could not run: {e['error']}", className="ins-run-body")],
                        className="ao-card")
    body = [head]
    if e.get("summary"):
        body.append(html.Div(e["summary"], className="ins-run-body", style={"fontWeight": "600"}))
    if e.get("title"):
        body.append(html.Div(e["title"], className="ph-title", style={"marginTop": "8px", "marginBottom": "2px"}))
    if e.get("md"):
        body.append(dcc.Markdown(e["md"], className="ins-run-body ins-md"))
    return html.Div(body, className="ao-card",
                    style={"borderTop": "1px solid var(--border)", "paddingTop": "12px", "marginTop": "12px"})


def _agent_output_panel(activity):
    if not activity:
        return None
    return html.Div([
        html.Div([html.Div(html.I(className="ti ti-robot"), className="ph-icon",
                           style={"background": "var(--green-light)", "color": "var(--green)"}),
                  html.Div([html.Div("Agent output", className="ph-title"),
                            html.Div("Results from agents you ran this session · preview only — the ledger is untouched",
                                     className="ph-sub")])], className="ph"),
        *[_agent_output_card(e) for e in activity],
    ], className="panel")


# ── Callbacks ─────────────────────────────────────────────────────────────
def register(app):
    @app.callback(
        Output("insight-feed", "children"),
        Output("insight-pills", "children"),
        Input({"type": "insight-filter", "f": ALL}, "n_clicks"),
        State("insights-store", "data"),
        prevent_initial_call=True,
    )
    def filter_feed(_clicks, items):
        t = ctx.triggered_id
        active = t["f"] if isinstance(t, dict) else "All"
        return _feed(items or [], active), _pills(active)

    @app.callback(
        Output("insight-modal-state", "data"),
        Input({"type": "insight-open", "i": ALL}, "n_clicks"),
        prevent_initial_call=True,
    )
    def open_insight(clicks):
        t = ctx.triggered_id
        if not isinstance(t, dict) or not any(clicks or []):
            return no_update
        return {"open": True, "id": t["i"]}

    @app.callback(
        Output("insight-modal-state", "data", allow_duplicate=True),
        Input("insight-close", "n_clicks"), Input("insight-scrim", "n_clicks"),
        prevent_initial_call=True,
    )
    def close_insight(x, bg):
        if not (x or bg):
            return no_update
        return {"open": False}

    @app.callback(
        Output("insight-modal", "children"),
        Input("insight-modal-state", "data"),
        State("insights-store", "data"),
    )
    def render_modal(state, items):
        if not state or not state.get("open"):
            return None
        it = next((x for x in (items or []) if x["id"] == state.get("id")), None)
        return _detail_modal(it) if it else None

    @app.callback(
        Output("insight-run-out", "children"),
        Output("agent-activity-store", "data", allow_duplicate=True),
        Input("insight-run-btn", "n_clicks"),
        State("insight-modal-state", "data"), State("insights-store", "data"),
        State("agent-activity-store", "data"),
        prevent_initial_call=True,
    )
    def run_agent(n, state, items, activity):
        if not n:
            return no_update, no_update
        it = next((x for x in (items or []) if x["id"] == (state or {}).get("id")), None)
        if not it:
            return no_update, no_update
        entry = _run_entry(KIND_AGENT[it["kind"]], "insights")
        # Inline confirmation in the modal + append to the session Agent output feed.
        inline = html.Div([html.I(className="ti ti-circle-check"),
                           html.Span(f" {entry['agent']} ran — see Agent output on the Insights page.")],
                          className="ins-run-head")
        return inline, ([entry] + (activity or []))[:8]

    @app.callback(
        Output("insight-explain-out", "children"),
        Input("insight-explain-btn", "n_clicks"),
        State("insight-modal-state", "data"), State("insights-store", "data"),
        prevent_initial_call=True,
    )
    def explain(n, state, items):
        if not n:
            return no_update
        it = next((x for x in (items or []) if x["id"] == (state or {}).get("id")), None)
        if not it:
            return no_update
        text, used_genie = _explain(it)
        if not text:
            text = "The AI assistant is temporarily unavailable. Please try again."
        label = " Genie + Claude · grounded in the Genie space" if used_genie else " Claude explanation"
        return html.Div([
            html.Div([html.I(className="ti ti-sparkles"), html.Span(label)], className="ins-run-head"),
            dcc.Markdown(text, className="ins-run-body ins-md"),
        ])

    @app.callback(
        Output("agent-activity-store", "data", allow_duplicate=True),
        Input({"type": "mit-run", "i": ALL}, "n_clicks"),
        State("mitigations-store", "data"),
        State("agent-activity-store", "data"),
        prevent_initial_call=True,
    )
    def run_mitigation(clicks, recs, activity):
        t = ctx.triggered_id
        if not isinstance(t, dict) or not any(clicks or []):
            return no_update
        i = t["i"]
        r = (recs or [])[i] if (recs and i < len(recs)) else None
        if not r:
            return no_update
        entry = _run_entry(r["agent"], "insights-mitigation")
        return ([entry] + (activity or []))[:8]

    @app.callback(
        Output("agent-output-panel", "children"),
        Input("agent-activity-store", "data"),
    )
    def render_agent_output(activity):
        return _agent_output_panel(activity or [])
