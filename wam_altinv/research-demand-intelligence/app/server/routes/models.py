"""Model abstraction surface — Model Serving / AI Gateway.

Exposes the curated allowlist of chat-capable serving endpoints that are READY
in this workspace, and a live, model-routed research-note generator. The note
generator reuses the prompt shape from build/01_demo1/04_draft_and_alert.py:
grounded doc-intelligence findings + client flow + materiality + the house
style guide, routed through the SELECTED Model Serving endpoint via the SDK.

The pre-generated draft_notes row (served by /api/note/{id}) is the instant
fallback/cache; this endpoint is the "Regenerate with <model>" live path.
"""
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..config import BRAND_NAME, BRONZE, CATALOG, GOLD, UDP, get_workspace_client
from ..sql import run_query

router = APIRouter()

# Curated allowlist of chat-capable endpoints we surface for note generation.
# We probe each against the live serving-endpoints API and only return the
# ones that exist and are READY in this workspace. display/provider drive the UI.
_ALLOWLIST: list[dict[str, str]] = [
    {"name": "databricks-claude-opus-4-8", "display": "Claude Opus 4.8", "provider": "Anthropic"},
    {"name": "databricks-claude-sonnet-4-6", "display": "Claude Sonnet 4.6", "provider": "Anthropic"},
    {"name": "databricks-claude-haiku-4-5", "display": "Claude Haiku 4.5", "provider": "Anthropic"},
    {"name": "databricks-gpt-5", "display": "GPT-5", "provider": "OpenAI"},
    {"name": "databricks-llama-4-maverick", "display": "Llama 4 Maverick", "provider": "Meta"},
    {"name": "databricks-gpt-oss-120b", "display": "GPT-OSS 120B", "provider": "OpenAI"},
]
_ALLOWED_NAMES = {m["name"] for m in _ALLOWLIST}

# Default model is the one the pre-generated notes were drafted with.
DEFAULT_MODEL = "databricks-claude-opus-4-8"

# Substrings that mark a temperature-rejection error so we can transparently
# retry without the parameter (Opus and GPT-5 reject a custom temperature).
_TEMP_ERR_MARKERS = ("temperature", "does not support")


@router.get("/models")
def get_models() -> dict[str, Any]:
    """Return the allowlisted chat endpoints that are READY in this workspace."""
    w = get_workspace_client()
    ready: set[str] = set()
    try:
        for ep in w.serving_endpoints.list():
            name = getattr(ep, "name", None)
            if name not in _ALLOWED_NAMES:
                continue
            state = getattr(ep, "state", None)
            ready_state = getattr(state, "ready", None) if state else None
            ready_val = getattr(ready_state, "value", None) or str(ready_state or "")
            if str(ready_val).upper().endswith("READY") or "NOT" not in str(ready_val).upper():
                if "READY" in str(ready_val).upper() or ready_state is None:
                    ready.add(name)
    except Exception:
        # If listing fails, fall back to the full allowlist rather than an empty
        # selector — the query path itself will surface any per-model issues.
        ready = set(_ALLOWED_NAMES)

    models = [
        {**m, "default": m["name"] == DEFAULT_MODEL}
        for m in _ALLOWLIST
        if m["name"] in ready
    ]
    if not models:
        models = [{**m, "default": m["name"] == DEFAULT_MODEL} for m in _ALLOWLIST]
    return {"default": DEFAULT_MODEL, "models": models}


def _extract_text(content: Any) -> str:
    """Normalize a chat-completion content into plain markdown text.

    Most endpoints return a string. Reasoning models (e.g. GPT-OSS) return a
    list of parts; we keep the final answer text and drop reasoning summaries.
    """
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                if item.get("type") == "text" and item.get("text"):
                    parts.append(str(item["text"]))
                elif item.get("type") == "reasoning":
                    continue
                elif item.get("text"):
                    parts.append(str(item["text"]))
            elif isinstance(item, str):
                parts.append(item)
        return "\n\n".join(p for p in parts if p).strip()
    return str(content)


def _query_model(model: str, prompt: str, max_tokens: int = 2000) -> str:
    """Call a Model Serving endpoint with a single user turn.

    Sends a temperature first; if the endpoint rejects the temperature
    parameter (Opus, GPT-5), transparently retries without it.
    """
    from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

    w = get_workspace_client()
    messages = [ChatMessage(role=ChatMessageRole.USER, content=prompt)]

    def _call(with_temp: bool):
        kwargs: dict[str, Any] = {"name": model, "max_tokens": max_tokens, "messages": messages}
        if with_temp:
            kwargs["temperature"] = 0.4
        return w.serving_endpoints.query(**kwargs)

    try:
        resp = _call(with_temp=True)
    except Exception as e:  # noqa: BLE001
        if any(m in str(e).lower() for m in _TEMP_ERR_MARKERS):
            resp = _call(with_temp=False)
        else:
            raise
    return _extract_text(resp.choices[0].message.content)


class GenerateNoteRequest(BaseModel):
    company_id: str
    model: str | None = None


def _build_prompt(company_id: str) -> tuple[str, dict]:
    """Assemble the grounded note prompt for a company (prompt shape reused
    from the build job: house style + findings + flow + materiality)."""
    profile = run_query(
        f"""
        SELECT company_id, ticker, company_name, recommendation
        FROM {GOLD}.covered_universe WHERE company_id = :cid LIMIT 1
        """,
        parameters=[{"name": "cid", "value": company_id, "type": "STRING"}],
    )
    if not profile:
        raise HTTPException(status_code=404, detail=f"Unknown company {company_id}")
    p = profile[0]
    name, ticker, rec = p["company_name"], p["ticker"], p["recommendation"]

    style_rows = run_query(
        f"SELECT title, body FROM {BRONZE}.style_guide_examples"
    )
    style = "\n\n".join(f"{r['title']}:\n{r['body']}" for r in style_rows)

    findings = run_query(
        f"""
        SELECT kpi_name, finding, value, doc_title, paragraph_idx
        FROM {GOLD}.doc_intelligence WHERE company_id = :cid
        ORDER BY doc_title, paragraph_idx
        """,
        parameters=[{"name": "cid", "value": company_id, "type": "STRING"}],
    )
    fb = "\n".join(
        f"- [{f['kpi_name']}] {f['finding']} (value: {f['value']}) "
        f"— cite: [{f['doc_title']} ¶{f['paragraph_idx']}]"
        for f in findings
    )

    flow = run_query(
        f"""
        SELECT date, net_client_flow_mm, session_count
        FROM {GOLD}.internal_flow_signal WHERE company_id = :cid
        ORDER BY date DESC LIMIT 5
        """,
        parameters=[{"name": "cid", "value": company_id, "type": "STRING"}],
    )
    flow_b = "; ".join(
        f"{r['date']}: net {r['net_client_flow_mm']}mm (streak {r['session_count']})"
        for r in flow
    )

    mat = run_query(
        f"""
        SELECT kpi_name, prior_quarter_value, current_value, pct_change, materiality_threshold
        FROM {GOLD}.materiality_flags WHERE company_id = :cid
        """,
        parameters=[{"name": "cid", "value": company_id, "type": "STRING"}],
    )
    mat_b = "\n".join(
        f"- {m['kpi_name']}: {m['prior_quarter_value']} -> {m['current_value']} "
        f"({m['pct_change']}%, threshold {m['materiality_threshold']}%)"
        for m in mat
    )

    prompt = f"""You are a {BRAND_NAME} equity research analyst. Write a concise FIRST-DRAFT research
note on {name} ({ticker}). Current house recommendation: {rec}.

Match {BRAND_NAME} house style (examples below). Use these exact sections as markdown H3 headings:
### Executive Summary
### Financial Highlights
### Risk Flags
### Recommendation Rationale
Keep it tight (~350-450 words). Cite grounded findings inline using the provided citation tags
verbatim, e.g. [Honeywell International 10-K (...) ¶61]. Incorporate the proprietary {BRAND_NAME}
client-flow signal where relevant. Do NOT invent numbers beyond what is provided.

HOUSE STYLE EXAMPLES:
{style}

GROUNDED FINDINGS (from SEC filings, with citations):
{fb}

PROPRIETARY CLIENT FLOW (recent sessions):
{flow_b}

MATERIALITY FLAGS (pre-aggregated):
{mat_b}
"""
    return prompt, {"name": name, "ticker": ticker, "recommendation": rec}


@router.post("/note/generate")
def generate_note(req: GenerateNoteRequest) -> dict[str, Any]:
    """Generate a research note live, routed through the selected serving endpoint."""
    model = req.model or DEFAULT_MODEL
    if model not in _ALLOWED_NAMES:
        raise HTTPException(status_code=400, detail=f"Model {model} is not allowlisted")

    prompt, meta = _build_prompt(req.company_id)
    try:
        body = _query_model(model, prompt)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Model generation failed: {e}")

    if not body:
        raise HTTPException(status_code=502, detail="Model returned an empty response")

    return {
        "note_id": f"LIVE_{meta['ticker']}",
        "company_id": req.company_id,
        "analyst_id": "AN001",
        "title": f"{meta['name']} ({meta['ticker']}) — {meta['recommendation']}: Research Note",
        "body": body,
        "model": model,
        "live": True,
    }


# ---------------------------------------------------------------------------
# Demand brief — a live, model-routed narrative over the current demand picture.
# ---------------------------------------------------------------------------
_WINDOW_DAYS = 90


class GenerateBriefRequest(BaseModel):
    model: str | None = None


def _build_brief_prompt() -> str:
    """Assemble the demand-brief prompt from the live UDP star schema:
    demand by asset class (with trend), venue/region + segment concentration,
    and the forward ai_forecast direction per asset class."""
    demand = run_query(
        f"""
        WITH bounds AS (SELECT MAX(trade_date) AS max_d FROM {UDP}.FactTrades),
        cur AS (
            SELECT asset_class, SUM(notional_usd) AS notional, COUNT(*) AS trades
            FROM {UDP}.FactTrades, bounds
            WHERE trade_date > bounds.max_d - INTERVAL {_WINDOW_DAYS} DAYS
            GROUP BY asset_class
        ),
        prev AS (
            SELECT asset_class, SUM(notional_usd) AS notional
            FROM {UDP}.FactTrades, bounds
            WHERE trade_date <= bounds.max_d - INTERVAL {_WINDOW_DAYS} DAYS
              AND trade_date > bounds.max_d - INTERVAL {2 * _WINDOW_DAYS} DAYS
            GROUP BY asset_class
        )
        SELECT cur.asset_class, cur.notional, cur.trades,
               CASE WHEN prev.notional IS NULL OR prev.notional = 0 THEN NULL
                    ELSE (cur.notional - prev.notional) / prev.notional * 100 END AS trend_pct
        FROM cur LEFT JOIN prev ON cur.asset_class = prev.asset_class
        ORDER BY cur.notional DESC
        """
    )
    demand_b = "\n".join(
        f"- {d['asset_class']}: ${d['notional'] / 1e9:.2f}B notional, {d['trades']} trades"
        + (f", {d['trend_pct']:+.1f}% vs prior {_WINDOW_DAYS}d" if d.get("trend_pct") is not None else "")
        for d in demand
    )

    venue = run_query(
        f"""
        WITH bounds AS (SELECT MAX(trade_date) AS max_d FROM {UDP}.FactTrades)
        SELECT x.region, x.venue_type, SUM(t.notional_usd) AS notional
        FROM {UDP}.FactTrades t JOIN {UDP}.DimExchange x ON t.exchange_id = x.exchange_id
        CROSS JOIN bounds
        WHERE t.trade_date > bounds.max_d - INTERVAL {_WINDOW_DAYS} DAYS
        GROUP BY x.region, x.venue_type ORDER BY notional DESC LIMIT 6
        """
    )
    venue_b = "; ".join(f"{v['region']}/{v['venue_type']} ${v['notional'] / 1e9:.2f}B" for v in venue)

    segment = run_query(
        f"""
        WITH bounds AS (SELECT MAX(trade_date) AS max_d FROM {UDP}.FactTrades)
        SELECT a.segment, SUM(t.notional_usd) AS notional
        FROM {UDP}.FactTrades t JOIN {UDP}.DimAccount a ON t.account_id = a.account_id
        CROSS JOIN bounds
        WHERE t.trade_date > bounds.max_d - INTERVAL {_WINDOW_DAYS} DAYS
        GROUP BY a.segment ORDER BY notional DESC
        """
    )
    segment_b = "; ".join(f"{s['segment']} ${s['notional'] / 1e9:.2f}B" for s in segment)

    fc = run_query(
        f"""
        WITH a AS (
            SELECT product, AVG(notional_usd) AS act
            FROM {UDP}.product_demand_forecast
            WHERE kind = 'actual'
              AND d > (SELECT MAX(d) FROM {UDP}.product_demand_forecast WHERE kind='actual') - INTERVAL 14 DAYS
            GROUP BY product
        ),
        f AS (
            SELECT product, AVG(notional_usd) AS fcst
            FROM {UDP}.product_demand_forecast WHERE kind = 'forecast' GROUP BY product
        )
        SELECT a.product, a.act, f.fcst,
               CASE WHEN a.act = 0 THEN NULL ELSE (f.fcst - a.act) / a.act * 100 END AS fwd_pct
        FROM a JOIN f ON a.product = f.product ORDER BY fwd_pct DESC
        """
    )
    fc_b = "\n".join(
        f"- {r['product']}: forward demand {r['fwd_pct']:+.1f}% vs recent run-rate"
        for r in fc if r.get("fwd_pct") is not None
    )

    return f"""You are a {BRAND_NAME} market strategist writing a concise MARKET & DEMAND INTELLIGENCE
brief for the trading desk and coverage reps. Base everything ONLY on the governed figures below
(executed client flow across asset classes, venue/region and segment concentration, and the
forward ai_forecast direction). Do NOT invent numbers.

Write tight markdown (~250-350 words) with these exact H3 sections:
### Where Demand Is
### Flow Concentration
### Forward Outlook
### What To Act On

In "What To Act On", connect the demand picture to commercial action (which asset classes and
client segments to lean into). Keep it calm and analytical.

DEMAND BY ASSET CLASS (executed notional, last {_WINDOW_DAYS} days, with trend vs prior window):
{demand_b}

FLOW CONCENTRATION BY VENUE/REGION:
{venue_b}

FLOW CONCENTRATION BY CLIENT SEGMENT:
{segment_b}

FORWARD DEMAND FORECAST (ai_forecast, mean forward vs recent run-rate):
{fc_b}
"""


@router.post("/brief/generate")
def generate_brief(req: GenerateBriefRequest) -> dict[str, Any]:
    """Generate the demand brief live, routed through the selected serving endpoint."""
    model = req.model or DEFAULT_MODEL
    if model not in _ALLOWED_NAMES:
        raise HTTPException(status_code=400, detail=f"Model {model} is not allowlisted")

    prompt = _build_brief_prompt()
    try:
        body = _query_model(model, prompt, max_tokens=1400)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Brief generation failed: {e}")
    if not body:
        raise HTTPException(status_code=502, detail="Model returned an empty response")

    return {"title": "Market & Demand Intelligence — Brief", "body": body, "model": model, "live": True}


# ---------------------------------------------------------------------------
# Outreach draft — a live, model-routed note for a cross-sell opportunity.
# ---------------------------------------------------------------------------
class GenerateOutreachRequest(BaseModel):
    account_id: str
    model: str | None = None


def _arr(v: Any) -> str:
    """Render an array<string> column (JSON-encoded) as a comma list."""
    import json as _json

    if isinstance(v, str):
        try:
            v = _json.loads(v)
        except (TypeError, ValueError):
            return v
    if isinstance(v, list):
        return ", ".join(str(x) for x in v)
    return str(v) if v is not None else ""


@router.post("/outreach/generate")
def generate_outreach(req: GenerateOutreachRequest) -> dict[str, Any]:
    """Draft a short outreach note for a cross-sell opportunity, model-routed."""
    model = req.model or DEFAULT_MODEL
    if model not in _ALLOWED_NAMES:
        raise HTTPException(status_code=400, detail=f"Model {model} is not allowlisted")

    rows = run_query(
        f"""
        SELECT client_name, segment, region, coverage_rep, products_traded,
               whitespace_products, top_recommendation, peer_penetration_pct,
               propensity_score, recommended_action, rationale,
               current_revenue_usd, est_opportunity_usd
        FROM {UDP}.client_crosssell WHERE account_id = :aid LIMIT 1
        """,
        parameters=[{"name": "aid", "value": req.account_id, "type": "STRING"}],
    )
    if not rows:
        raise HTTPException(status_code=404, detail=f"Unknown account {req.account_id}")
    c = rows[0]
    peer_pct = (c.get("peer_penetration_pct") or 0) * 100

    prompt = f"""You are a {BRAND_NAME} coverage rep drafting a brief, professional outreach note to a client
about a cross-sell opportunity. Base it ONLY on the facts below. Keep it to ~150 words, warm but
substantive, no fabricated numbers. Output markdown with a one-line subject in bold, then the body.

CLIENT: {c['client_name']} ({c['segment']}, {c['region']})
PRODUCTS THEY TRADE WITH US: {_arr(c.get('products_traded'))}
WHITESPACE (not yet trading): {_arr(c.get('whitespace_products'))}
TOP RECOMMENDATION: {c['top_recommendation']}
PEER PENETRATION FOR THIS PRODUCT: {peer_pct:.0f}% of comparable {c['segment']} clients
RECOMMENDED ACTION: {c['recommended_action']}
RATIONALE: {c['rationale']}
ESTIMATED ANNUAL OPPORTUNITY: ${c['est_opportunity_usd']:,.0f}
"""
    try:
        body = _query_model(model, prompt, max_tokens=700)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Outreach generation failed: {e}")
    if not body:
        raise HTTPException(status_code=502, detail="Model returned an empty response")

    return {
        "title": f"Outreach — {c['client_name']} · {c['top_recommendation']}",
        "body": body,
        "model": model,
        "live": True,
    }
