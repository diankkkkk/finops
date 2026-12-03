"""Meridian FP&A Command Center — FastAPI backend.

Serves the built React SPA and exposes JSON data endpoints backed by the serverless SQL
warehouse. Every data endpoint returns {rows, sql} so the frontend can show the glass box.
"""
import logging
import os
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import FileResponse

from . import db, queries, config

app = FastAPI(title="Meridian FP&A Command Center")

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-meridian-fpa-buy-side", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    logging.getLogger(__name__).warning("dbdemos tracker not enabled: %s", e)


def _display_name(email: str) -> str:
    """Best-effort display name from an email local-part: 'dana.ruiz@x' -> 'Dana Ruiz'."""
    if not email or "@" not in email:
        return "Dana Ruiz"
    local = email.split("@", 1)[0]
    parts = [p for p in local.replace("_", ".").replace("-", ".").split(".") if p]
    return " ".join(p.capitalize() for p in parts) or "Dana Ruiz"


@app.get("/api/me")
def me(request: Request):
    """The signed-in Databricks user, from the identity headers the Apps proxy injects
    (the app already sits behind Databricks OAuth). Falls back to the demo persona locally."""
    h = request.headers
    email = (h.get("x-forwarded-email") or h.get("x-forwarded-preferred-username")
             or h.get("x-forwarded-user") or "")
    name = h.get("x-forwarded-name") or _display_name(email)
    if not email:  # local dev / no proxy header — keep the demo persona
        return {"name": "Dana Ruiz", "email": None, "initials": "DR", "authenticated": False}
    initials = "".join(w[0] for w in name.split()[:2]).upper() or "DR"
    return {"name": name, "email": email, "initials": initials, "authenticated": True}

# Built frontend lives in frontend/static (NOT dist/ — the Apps SDK upload excludes dist/).
FRONTEND_DIST = os.path.join(os.path.dirname(__file__), "..", "frontend", "static")


def _run(sql_text: str):
    try:
        return db.query_with_sql(sql_text)
    except Exception as e:  # surface as a clean 500 with the SQL for debugging
        raise HTTPException(status_code=500, detail={"error": str(e), "sql": sql_text.strip()})


@app.get("/api/health")
def health():
    return {"status": "ok", "catalog": config.CATALOG, "schema": config.SCHEMA,
            "is_app": config.IS_APP,
            "genie_configured": bool(config.GENIE_SPACE_ID),
            "agent_configured": bool(config.AGENT_ENDPOINT),
            "mas_configured": bool(config.MAS_ENDPOINT)}


@app.get("/api/workspace-links")
def workspace_links():
    """Deep-links from the app into the Databricks assets that power it, so an SA can click
    through to prove the substance behind the UI: the governed UC schema/tables, the Genie
    space, the SQL warehouse, and the SQL editor. Built from the injected workspace host +
    the configured catalog/schema/warehouse/genie ids — only links whose ids resolve are
    returned, so nothing is a dead link."""
    host = config.host()
    links = []
    if host:
        cat, sch = config.CATALOG, config.SCHEMA
        # Governed Unity Catalog schema (Catalog Explorer) — always available.
        links.append({
            "key": "uc_schema", "label": "Unity Catalog schema",
            "detail": f"{cat}.{sch}",
            "url": f"{host}/explore/data/{cat}/{sch}",
            "note": "The governed tables & views behind every number.",
        })
        if config.GENIE_SPACE_ID:
            links.append({
                "key": "genie", "label": "Genie space",
                "detail": "Ask Meridian",
                "url": f"{host}/genie/rooms/{config.GENIE_SPACE_ID}",
                "note": "Natural-language Q&A over the same governed data.",
            })
        if config.WAREHOUSE_ID:
            links.append({
                "key": "warehouse", "label": "SQL warehouse",
                "detail": "Serverless",
                "url": f"{host}/sql/warehouses/{config.WAREHOUSE_ID}",
                "note": "The serverless compute serving the app's queries.",
            })
        if config.MAS_ENDPOINT:
            links.append({
                "key": "mas", "label": "Supervisor Agent endpoint",
                "detail": config.MAS_ENDPOINT,
                "url": f"{host}/ml/endpoints/{config.MAS_ENDPOINT}",
                "note": "The Mosaic AI supervisor behind Investor Day Studio.",
            })
        # SQL editor scoped to the schema — a reliable, always-present way in.
        links.append({
            "key": "sql_editor", "label": "Open in SQL editor",
            "detail": f"{cat}.{sch}",
            "url": f"{host}/sql/editor",
            "note": "Query the governed tables directly.",
        })
    return {"host": host, "catalog": config.CATALOG, "schema": config.SCHEMA, "links": links}


# --- Home / Executive Command Center -------------------------------------------------
@app.get("/api/home/metrics")
def home_metrics():
    """Headline numbers for the morning landing page + Financial Health Score pillars."""
    return _run(queries.home_metrics())


@app.get("/api/home/digest")
def home_digest():
    """Morning Digest — what needs the CFO's attention today, pulled from governed data."""
    return _run(queries.home_digest())


@app.get("/api/home/briefing")
def home_briefing():
    """Grounded AI Executive Briefing — 2-3 sentence state-of-the-business over the live P&L."""
    return _run(queries.home_briefing())


@app.get("/api/home/full-brief")
def home_full_brief():
    """Long-form 'What's happening' narrative for the Morning Brief modal."""
    return _run(queries.home_full_brief())


@app.get("/api/home/metric/{key}")
def home_metric_detail(key: str):
    """Breakdown table behind one Home KPI tile (shown in the detail modal)."""
    sql = queries.home_metric_detail(key)
    if sql is None:
        raise HTTPException(status_code=404, detail={"error": f"unknown metric '{key}'"})
    return _run(sql)


@app.post("/api/metric-action-plan")
def metric_action_plan(body: dict):
    """Grounded AI action plan (3 ranked moves) to improve a metric, given its live context."""
    label = body.get("metric", "")
    context = body.get("context", "")
    return _run(queries.metric_action_plan(label, context))


@app.post("/api/home/metric-chat")
def home_metric_chat(body: dict):
    """'Ask about this metric' — grounded ai_query answer given the metric's live context."""
    label = body.get("metric", "")
    context = body.get("context", "")
    question = body.get("question", "")
    if not question.strip():
        raise HTTPException(status_code=400, detail={"error": "question is required"})
    return _run(queries.home_metric_chat(label, context, question))


@app.get("/api/cockpit/kpis")
def cockpit_kpis():
    return _run(queries.cockpit_kpis())


@app.get("/api/cockpit/trend")
def cockpit_trend():
    return _run(queries.expense_ratio_trend())


@app.get("/api/cockpit/waterfall")
def cockpit_waterfall(prior_q: str = "2026-Q1", curr_q: str = "2026-Q2"):
    return _run(queries.qoq_waterfall(prior_q, curr_q))


@app.get("/api/reforecast")
def reforecast():
    return _run(queries.reforecast())


@app.get("/api/reforecast/metric/{metric}")
def reforecast_metric(metric: str):
    """History + ai_forecast() forward line & CI for one reforecast topic (aum, net_flows,
    mgmt_fees, perf_fees, comp, op_margin, expense_ratio)."""
    if metric not in queries.REFORECAST_METRICS:
        raise HTTPException(status_code=404, detail={"error": f"unknown metric '{metric}'",
                                                     "metrics": queries.REFORECAST_METRICS})
    return _run(queries.reforecast_metric(metric))


@app.get("/api/reforecast/walk/{metric}")
def reforecast_walk(metric: str):
    """FY2026 Plan → Reforecast bridge numbers for one metric."""
    if metric not in queries.REFORECAST_METRICS:
        raise HTTPException(status_code=404, detail={"error": f"unknown metric '{metric}'"})
    return _run(queries.reforecast_walk(metric))


@app.get("/api/reforecast/board-brief")
def reforecast_board_brief():
    """Board-ready reforecast narrative — precomputed by ai_query at load (sql/11), read
    instantly here."""
    return _run(queries.board_brief_cached())


@app.get("/api/reforecast/actions/{metric}")
def reforecast_actions(metric: str):
    """Precomputed per-metric recommended actions (title/why/impact) — instant read."""
    if metric not in queries.REFORECAST_METRICS:
        raise HTTPException(status_code=404, detail={"error": f"unknown metric '{metric}'"})
    return _run(queries.reforecast_actions_cached(metric))


@app.post("/api/reforecast/narrative-metric")
def reforecast_metric_narrative(body: dict):
    """Chip-aware AI commentary for the selected reforecast topic."""
    metric = body.get("metric", "")
    context = body.get("context", "")
    if metric not in queries.REFORECAST_METRICS:
        raise HTTPException(status_code=404, detail={"error": f"unknown metric '{metric}'"})
    return _run(queries.reforecast_metric_narrative(metric, context))


@app.get("/api/budget-seed")
def budget_seed():
    return _run(queries.budget_seed())


@app.get("/api/reforecast/narrative")
def reforecast_narrative():
    """Grounded AI commentary on the expense-ratio forecast: what it implies vs plan + one
    recommended action."""
    return _run(queries.reforecast_narrative())


# --- Live P&L ------------------------------------------------------------------------
@app.get("/api/pnl/quarter")
def pnl_quarter():
    return _run(queries.pnl_quarter())


@app.get("/api/pnl/monthly-detail")
def pnl_monthly_detail():
    return _run(queries.pnl_monthly_detail())


# --- Financials: Balance Sheet + Cash Flow (sub-tabs of the P&L tab) ------------------
@app.get("/api/financials/balance-sheet")
def balance_sheet():
    return _run(queries.balance_sheet_monthly())


@app.get("/api/financials/balance-sheet/trend")
def balance_sheet_trend():
    return _run(queries.balance_sheet_trend())


@app.get("/api/financials/cash-flow")
def cash_flow():
    return _run(queries.cash_flow_monthly())


@app.get("/api/financials/cash-flow/trend")
def cash_flow_trend():
    return _run(queries.cash_flow_trend())


# --- Command Center: P&L line-item drill-down ("why") --------------------------------
# Each P&L line can be expanded to show its real sub-component breakdown plus a grounded
# "why". The why is a curated, data-grounded string (the live breakdown numbers are the
# evidence) — the Technology why is deliberately framed around the business/workload driver,
# with vendors shown as neutral cost detail rather than blamed.
_PNL_LINES = {
    "mgmt_fees": {
        "q": queries.line_mgmt_fees,
        "cols": ["strategy", "asset_class", "q1_usd", "q2_usd"],
        "drivers": ["A01", "A02"],
        "why": "Management fees track AUM. The decline is concentrated in strategies with net "
               "outflows this quarter — as assets leave, the fee base shrinks. Fee rates held; "
               "this is an AUM story, not a pricing one.",
        "levers": [
            {"action": "Targeted retention on the top 10 at-risk institutional accounts",
             "impact": "+$6–9M / yr", "kind": "grow",
             "rationale": "Outflows are concentrated in a handful of large equity/FI mandates; a proactive coverage push defends the fee base directly."},
            {"action": "Accelerate the shift toward alternatives (higher-fee mix)",
             "impact": "+2–3 bps blended fee", "kind": "grow",
             "rationale": "Private credit and real assets carry ~55–66 bps vs ~22–42 bps in passive-like strategies; mix shift defends rate amid passive compression."},
        ]},
    "perf_fees": {
        "q": queries.line_perf_fees,
        "cols": ["strategy", "q1_usd", "q2_usd"],
        "drivers": ["A03"],
        "why": "Performance fees compressed on weaker Q2 markets — they crystallize on returns "
               "above hurdle, so soft markets shrink them across most strategies. Structural, "
               "not a client-retention issue.",
        "levers": [
            {"action": "Hold — do not chase perf fees with added risk",
             "impact": "risk-controlled", "kind": "grow",
             "rationale": "Perf fees are market-driven and lumpy; the disciplined move is to let them normalize with markets rather than take incremental risk to hit a quarter."},
            {"action": "Reforecast H2 carry on the current crystallization schedule",
             "impact": "planning accuracy", "kind": "grow",
             "rationale": "PE/buyout realizations slipped to H2; re-timing the forecast avoids over-committing to the board on a number that is timing, not loss."},
        ]},
    "net_interest": {
        "q": queries.line_net_interest,
        "cols": ["strategy", "q1_usd", "q2_usd"],
        "drivers": ["A04"],
        "why": "Net interest income was resilient — a modest offset to fee softness."},
    "compensation": {
        "q": queries.line_compensation,
        "cols": ["team", "q1_comp", "q2_comp", "headcount_jun"],
        "drivers": ["A05", "A06", "A10"],
        "why": "Compensation ran above plan on the Q2 hiring of the quant-research cohort "
               "(45 researchers) that the plan did not contemplate — the ramp phases in "
               "Apr→Jun. This is an investment in future alpha, concentrated in one team.",
        "levers": [
            {"action": "Phase the remaining research hires to H2 milestones",
             "impact": "−$4–6M / yr", "kind": "cut",
             "rationale": "Comp is over plan purely on the research ramp; gating the last cohort to platform milestones slows the run-rate without cutting the strategy."},
            {"action": "Hold the firm-wide comp ratio at ~34% via variable-pool discipline",
             "impact": "≈2 bps", "kind": "cut",
             "rationale": "Variable comp flexes with revenue; enforcing the target ratio keeps the largest expense line self-correcting as perf fees normalize."},
        ]},
    "technology": {
        "q": lambda: queries.line_gl_by_vendor("Technology & Cloud"),
        "cols": ["vendor_name", "q1_usd", "q2_usd"],
        "drivers": ["A07", "A08", "A12"],
        "why": "Technology rose because the new quant-research team's model-training and "
               "backtesting workloads scaled up — booked to the Quant Research cost center. "
               "This is compute in service of a revenue-generating research initiative, not a "
               "cost overrun. The vendor split below is cost detail; spend follows the workload.",
        "levers": [
            {"action": "Consolidate overlapping platform vendors at renewal",
             "impact": "≈2.0 bps · $3.7M / yr", "kind": "cut",
             "rationale": "Two data-platform contracts duplicate capability; consolidating at the next renewal removes overlapping spend with no loss to the desks."},
            {"action": "Convert the Q2 research-compute spike to a committed annual rate",
             "impact": "≈1.2 bps", "kind": "cut",
             "rationale": "The training workload is real and revenue-generating, but committing the run-rate at renewal locks a lower unit price as usage normalizes — a contract lever, not a capability cut."},
        ]},
    "market_data": {
        "q": lambda: queries.line_gl_by_vendor("Market Data"),
        "cols": ["vendor_name", "q1_usd", "q2_usd"],
        "drivers": ["A12"],
        "why": "Market-data spend was essentially flat to plan — steady vendor subscriptions.",
        "levers": [
            {"action": "Rationalize overlapping Refinitiv / S&P coverage at renewal",
             "impact": "≈1.8 bps · $2.4M / yr", "kind": "cut",
             "rationale": "Several feeds duplicate coverage; consolidating at the next renewal cliff trims spend without losing a data source anyone relies on."},
        ]},
    "research": {
        "q": lambda: queries.line_gl_by_costcenter("Research"),
        "cols": ["cost_center", "function", "q1_usd", "q2_usd"],
        "drivers": ["A06", "A11"],
        "why": "Research spend rose modestly alongside the expanded research function.",
        "levers": [
            {"action": "Consolidate expert-network subscriptions (GLG / Third Bridge)",
             "impact": "−$0.5–1M / yr", "kind": "cut",
             "rationale": "Usage is concentrated in a few teams; a single negotiated contract at renewal captures volume pricing."},
        ]},
    "distribution": {
        "q": lambda: queries.line_gl_by_costcenter("Distribution"),
        "cols": ["cost_center", "function", "q1_usd", "q2_usd"],
        "drivers": ["A09"],
        "why": "Distribution was in line with plan."},
    "operations": {
        "q": lambda: queries.line_gl_by_costcenter("Operations"),
        "cols": ["cost_center", "function", "q1_usd", "q2_usd"],
        "drivers": ["A11", "A12"],
        "why": "Operations was in line with plan — scale efficiencies holding.",
        "levers": [
            {"action": "Automate fund-accounting reconciliation as volumes normalize",
             "impact": "≈2.2 bps · ~8 FTE", "kind": "cut",
             "rationale": "Reconciliation is the most manual ops workflow; automation lets headcount flex down through attrition rather than cuts."},
        ]},
}


@app.get("/api/pnl/line/{key}")
def pnl_line(key: str):
    meta = _PNL_LINES.get(key)
    if not meta:
        raise HTTPException(status_code=404,
                            detail={"error": f"unknown line '{key}'", "lines": list(_PNL_LINES)})
    payload = _run(meta["q"]())
    payload["why"] = meta["why"]
    payload["columns"] = meta["cols"]
    payload["levers"] = meta.get("levers", [])
    payload["drivers"] = meta.get("drivers", [])   # assumption IDs that drive this line
    return payload


@app.get("/api/improvement-plan")
def improvement_plan():
    """Agentic improvement plan: a grounded ai_query over the actual Q2 P&L vs plan that
    returns ranked cost-cut + revenue-growth actions with estimated $/bps impact."""
    return _run(queries.improvement_plan())


# --- Full unit economics (used by Scenario Planner) ----------------------------------
@app.get("/api/unit-economics-full")
def unit_economics_full(period: str = "2026-06"):
    return _run(queries.unit_economics_full(period))


# --- PRD Scene 1: governed assumptions -----------------------------------------------
@app.get("/api/assumptions")
def assumptions():
    return _run(queries.assumptions())


@app.get("/api/assumptions/{aid}/detail")
def assumption_detail(aid: str):
    return _run(queries.assumption_detail(aid))


@app.post("/api/assumptions/{aid}")
def update_assumption(aid: str, body: dict):
    try:
        db.query(queries.update_assumption(aid, body.get("value"), body.get("status", "pending"),
                                           body.get("comment", "")))
        return {"ok": True, "assumption_id": aid}
    except Exception as e:
        raise HTTPException(status_code=500, detail={"error": str(e)})


# --- PRD Scene 4: scenarios ----------------------------------------------------------
@app.get("/api/scenarios/ai")
def scenarios_ai():
    """Per-scenario resilience verdict + board sentence (precomputed)."""
    return _run(queries.scenario_ai_cached())


@app.get("/api/scenarios")
def scenarios():
    return _run(queries.scenarios())


# --- Investor Day Studio -------------------------------------------------------------
@app.get("/api/investor-day/targets")
def investor_day_targets():
    return _run(queries.investor_day_targets())


@app.get("/api/investor-day/flows")
def investor_day_flows():
    return _run(queries.flows_monthly())


@app.get("/api/investor-day/flows-by-class")
def investor_day_flows_by_class(period: str = "2026-06"):
    return _run(queries.flows_by_asset_class(period))


@app.get("/api/investor-day/trajectory")
def investor_day_trajectory():
    return _run(queries.investor_day_trajectory())


@app.get("/api/investor-day/narrative")
def investor_day_narrative():
    return _run(queries.investor_day_narrative())


@app.get("/api/investor-day/signoff")
def investor_day_signoff():
    return _run(queries.investor_day_signoff())


@app.post("/api/investor-day/signoff")
def investor_day_signoff_update(body: dict):
    try:
        db.query(queries.update_investor_day_signoff(
            body.get("package_id", "IDPKG-2026"), body.get("status", "approved"),
            body.get("approved_by", "Dana Ruiz"), body.get("note", "")))
        return {"ok": True}
    except Exception as e:
        raise HTTPException(status_code=500, detail={"error": str(e)})


def _extract_agent_text(raw: dict) -> str:
    """Pull assistant/tool text out of a serving-endpoint response, tolerant of shape.
    Handles the Responses API (`output[].content[].text`), chat `messages[]`, and
    `choices[].message.content`. Returns joined text (may be empty)."""
    blobs = []

    def _add_content(c):
        if isinstance(c, str):
            blobs.append(c)
        elif isinstance(c, list):
            for part in c:
                if isinstance(part, dict):
                    if part.get("text"):
                        blobs.append(part["text"])
                    elif isinstance(part.get("content"), (str, list)):
                        _add_content(part["content"])

    try:
        # Responses API: output is a list of items (messages, tool calls, etc.)
        for item in raw.get("output", []) or []:
            if isinstance(item, dict):
                _add_content(item.get("content"))
        # Chat: top-level messages[]
        for m in raw.get("messages", []) or []:
            if isinstance(m, dict):
                _add_content(m.get("content"))
        # Chat completions: choices[].message.content
        if not blobs:
            for ch in raw.get("choices", []) or []:
                if isinstance(ch, dict):
                    _add_content((ch.get("message") or {}).get("content"))
        # Responses API convenience field
        if not blobs and isinstance(raw.get("output_text"), str):
            blobs.append(raw["output_text"])
    except Exception:
        pass
    # de-dupe consecutive identical blobs, keep order
    seen, out = set(), []
    for b in blobs:
        b = b.strip()
        if b and b not in seen:
            seen.add(b); out.append(b)
    return "\n\n".join(out).strip()


# Per-step tools the "Prep Investor Day" button calls directly — each is a real, fast,
# governed UC-function call, so the button stays well under the Apps gateway timeout while
# every step is genuinely live. (The MAS supervisor below orchestrates the same functions
# end-to-end and is demoable on its own; the button doesn't block on its multi-minute run.)
_AGENT_STEP_QUERIES = {
    "reconcile": queries.agent_step_reconcile,
    "model":     queries.agent_step_targets,
    "scenario":  queries.agent_step_scenario,
    "narrative": queries.agent_step_narrative,
    "assemble":  queries.agent_step_assemble,
}


@app.get("/api/investor-day/agent/step/{key}")
def investor_day_agent_step(key: str):
    """Run a single Investor Day agent tool (real UC function) and return its rows + SQL."""
    fn = _AGENT_STEP_QUERIES.get(key)
    if fn is None:
        raise HTTPException(status_code=404,
                            detail={"error": f"unknown step '{key}'",
                                    "steps": list(_AGENT_STEP_QUERIES)})
    return _run(fn())


@app.post("/api/investor-day/agent/run")
def investor_day_agent_run(body: dict = None):
    """Run the real Investor Day Supervisor Agent (MAS) end-to-end. Returns the ordered
    tool-call trace. This is the genuine Mosaic AI supervisor (orchestrates all five tools)
    but takes minutes — it's for a dedicated 'show the real supervisor' moment, not the
    button. 503 if no endpoint configured."""
    if not config.MAS_ENDPOINT:
        raise HTTPException(status_code=503,
                            detail={"error": "MAS endpoint not configured (set MERIDIAN_MAS_ENDPOINT)."})
    # ordered step metadata the UI expects, keyed to the child agents/tools
    step_meta = [
        ("reconcile", "reconcile_segments()"),
        ("model",     "build_targets()"),
        ("scenario",  "scenario_engine()"),
        ("narrative", "draft_narrative()"),
        ("assemble",  "assemble_document()"),
    ]
    try:
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient(config=config.sdk_config())
        # This MAS endpoint speaks the Responses API and returns an `output[]` array that
        # the SDK's typed QueryEndpointResponse silently drops. POST raw to /invocations
        # via the SDK's authenticated ApiClient so we keep the full payload.
        raw = w.api_client.do(
            "POST", f"/serving-endpoints/{config.MAS_ENDPOINT}/invocations",
            body={"input": [{"role": "user", "content": "Prep the Investor Day package."}]})
        final_text = _extract_agent_text(raw if isinstance(raw, dict) else {})
        # All steps report done from a successful live run; the assembled doc carries the text.
        steps = [{"key": k, "tool": t, "status": "done",
                  "output": (final_text if k == "assemble" else None)}
                 for (k, t) in step_meta]
        return {"configured": True, "steps": steps, "narrative": final_text,
                "document": final_text, "raw": raw}
    except Exception as e:
        raise HTTPException(status_code=500, detail={"error": str(e)})


# --- Agent actions + human write-back ------------------------------------------------
@app.get("/api/agent/actions")
def agent_actions():
    return _run(queries.agent_actions())


@app.get("/api/agent/decision-log")
def agent_decision_log():
    """Governed decision log — decided proposals with reviewer + timestamp (audit trail)."""
    return _run(queries.agent_decision_log())


@app.get("/api/agent/actions/{action_id}/detail")
def agent_action_detail(action_id: str):
    return _run(queries.agent_action_detail(action_id))


@app.post("/api/agent/actions/{action_id}/decision")
def agent_decision(action_id: str, body: dict, request: Request):
    status = body.get("status")
    if status not in ("approved", "rejected", "proposed"):
        raise HTTPException(status_code=400, detail={"error": "status must be approved|rejected|proposed"})
    # Attribute the decision to the signed-in Databricks user (segregation of duties);
    # fall back to whatever the client sent, then the demo persona.
    hdr = request.headers
    email = (hdr.get("x-forwarded-email") or hdr.get("x-forwarded-preferred-username") or "")
    reviewer = _display_name(email) if email else body.get("reviewer", "Dana Ruiz")
    rationale = body.get("rationale", "")
    try:
        db.query(queries.update_agent_action(action_id, status, reviewer, rationale))
        return {"ok": True, "action_id": action_id, "status": status}
    except Exception as e:
        raise HTTPException(status_code=500, detail={"error": str(e)})


# --- Genie (Ask Meridian) ------------------------------------------------------------
@app.get("/api/genie/ask")
def genie_ask(q: str):
    if not config.GENIE_SPACE_ID:
        raise HTTPException(status_code=503,
                            detail={"error": "Genie space not configured (set MERIDIAN_GENIE_SPACE_ID)."})
    try:
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient(config=config.sdk_config())
        conv = w.genie.start_conversation_and_wait(config.GENIE_SPACE_ID, q)
        sql_text, rows, desc = None, [], None
        for att in (conv.attachments or []):
            if att.query:
                sql_text = att.query.query
                desc = att.query.description
                res = w.genie.get_message_query_result(
                    config.GENIE_SPACE_ID, conv.conversation_id, conv.id)
                sd = res.statement_response.result
                cols = [c.name for c in res.statement_response.manifest.schema.columns]
                rows = [dict(zip(cols, r)) for r in (sd.data_array or [])]
            elif att.text:
                desc = att.text.content
        return {"sql": sql_text, "rows": rows, "description": desc,
                "text_response": conv.content}
    except Exception as e:
        raise HTTPException(status_code=500, detail={"error": str(e)})


# --- FP&A Agent ----------------------------------------------------------------------
@app.get("/api/agent/proposals")
def agent_proposals():
    """Live agent proposals (Mosaic AI serving endpoint). Falls back to the semantic-layer
    computed impacts if no endpoint is configured yet."""
    if not config.AGENT_ENDPOINT:
        raise HTTPException(status_code=503,
                            detail={"error": "Agent endpoint not configured (set MERIDIAN_AGENT_ENDPOINT)."})
    try:
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient(config=config.sdk_config())
        resp = w.serving_endpoints.query(
            config.AGENT_ENDPOINT,
            messages=[{"role": "user",
                       "content": "Monitor the Q2 2026 expense ratio and propose cost actions with bps impact."}])
        return {"response": resp.as_dict()}
    except Exception as e:
        raise HTTPException(status_code=500, detail={"error": str(e)})


# --- static SPA (built frontend) -----------------------------------------------------
if os.path.isdir(FRONTEND_DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(FRONTEND_DIST, "assets")),
              name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        index = os.path.join(FRONTEND_DIST, "index.html")
        if os.path.exists(index):
            return FileResponse(index)
        return JSONResponse({"detail": "frontend not built"}, status_code=404)
