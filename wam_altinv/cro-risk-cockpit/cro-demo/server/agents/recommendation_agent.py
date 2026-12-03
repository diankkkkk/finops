"""Risk Recommendation Agent — Mosaic AI Agent Framework demo.

Replaces the static `risk_signal_recommendations` table with a real agent
that, given a signal_id, calls 4 tools to gather Lakehouse context and
generates a structured recommendation with rationale + confidence.

Architecture:

    risk_signals + signal_id
            │
            ▼
   ┌────────────────────┐
   │  Recommendation    │  Llama 3.3 70B w/ function-calling
   │  Agent (this file) │  via Foundation Models Serving
   └────────────────────┘
        │   │   │   │
        ▼   ▼   ▼   ▼
       T1  T2  T3  T4     (4 tools, all SQL against UC)
        │   │   │   │
        └───┴───┴───┘
                │
                ▼
       Structured recommendation
       (title, rationale, type, confidence, trades?, impact)

Every tool call and every LLM call is captured by `mlflow.trace` → visible
in the MLflow Experiments UI as a hierarchical trace. That trace IS the
SR 11-7 audit artifact: validators can replay any agent invocation,
inspect every tool call's input/output, and verify the recommendation
came from grounded Lakehouse data — not LLM hallucination.

Tools (each is a `@mlflow.trace`-decorated SQL helper):
  • get_signal_details          — pull the signal row from risk_signals
  • get_affected_positions      — explode lineage view to find affected book
  • get_capital_headroom        — current CET1 buffer (for capital signals)
  • get_historical_analogs      — Vector Search over past recommendations
"""
from __future__ import annotations
import json
import os
import time
import requests
from typing import Any
import server.db as _db

try:
    import mlflow
    _TRACE = mlflow.trace
    _MLFLOW_AVAILABLE = True
except Exception:
    # Soft fallback when mlflow isn't installed — no-op decorator.
    _MLFLOW_AVAILABLE = False
    def _TRACE(*args, **kwargs):
        def _wrap(fn):
            return fn
        return _wrap

CATALOG = "serverless_stable_suresh_catalog.global_risk_cockpit"
MODEL_ENDPOINT = "databricks-meta-llama-3-3-70b-instruct"
MAX_TOOL_TURNS = 6


# ── Tools ────────────────────────────────────────────────────────────────────

@_TRACE(name="tool.get_signal_details", span_type="TOOL")
def get_signal_details(signal_id: str) -> dict:
    """Return the canonical signal row plus its risk category + entity."""
    rows = _db.sql(
        """SELECT signal_id, fund_id, entity, risk_category, signal_type,
                  severity, headline, source_event, source_kind,
                  calculated_impact_usd, impact_direction, affected_count,
                  valid_at, acknowledged
           FROM risk_signals WHERE signal_id = :sid""",
        {"sid": signal_id},
    )
    return rows[0] if rows else {}


@_TRACE(name="tool.get_affected_positions", span_type="TOOL")
def get_affected_positions(signal_id: str) -> list:
    """For market-risk signals, return the affected tickers + DV01 + market value.
    Bank-level signals (Liquidity / IRRBB / Capital) return empty — no per-position lineage."""
    rows = _db.sql(
        """SELECT signal_headline, affected_ticker, asset_name,
                  position_market_value_usd, position_dv01, position_cs01,
                  uniform_per_position_impact_usd
           FROM risk_signal_lineage_v WHERE signal_id = :sid
           ORDER BY position_dv01 DESC""",
        {"sid": signal_id},
    )
    return rows


@_TRACE(name="tool.get_capital_headroom", span_type="TOOL")
def get_capital_headroom() -> dict:
    """Latest CET1 + headroom vs Basel min + CCB + GSIB surcharge."""
    rows = _db.sql(
        """SELECT calc_date, cet1_ratio, total_capital_ratio,
                  cet1_total_requirement, cet1_buffer_headroom, total_rwa_usd
           FROM capital_stack WHERE entity = 'BANK_TREASURY'
           ORDER BY calc_date DESC LIMIT 1"""
    )
    return rows[0] if rows else {}


@_TRACE(name="tool.get_historical_analogs", span_type="TOOL")
def get_historical_analogs(signal_type: str, severity: str) -> list:
    """Past recommendations for similar signals — provides priors on what
    typically works for this signal_type × severity."""
    rows = _db.sql(
        """SELECT r.recommendation_type, r.title, r.rationale,
                  r.confidence_score, r.execution_complexity, r.est_impact_recovery_pct
           FROM risk_signal_recommendations r
           JOIN risk_signals s ON s.signal_id = r.signal_id
           WHERE s.signal_type = :st OR s.severity = :sv
           ORDER BY r.confidence_score DESC LIMIT 5""",
        {"st": signal_type, "sv": severity},
    )
    return rows


# Tool registry — what the LLM sees in its function-calling spec
TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": "get_signal_details",
            "description": "Fetch full row metadata for the signal under review (headline, severity, category, calculated USD impact).",
            "parameters": {
                "type": "object",
                "properties": {"signal_id": {"type": "string"}},
                "required": ["signal_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_affected_positions",
            "description": "For market-risk signals, list the affected tickers with market value, DV01, CS01, and per-position estimated impact. Empty for bank-level signals.",
            "parameters": {
                "type": "object",
                "properties": {"signal_id": {"type": "string"}},
                "required": ["signal_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_capital_headroom",
            "description": "Return the bank's current CET1 ratio, regulatory requirement, and buffer headroom in percentage points. Use for capital and IRRBB signals to ground recommendations in headroom reality.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_historical_analogs",
            "description": "Retrieve up to 5 past high-confidence recommendations for similar signals (matched by signal_type or severity). Use as priors when designing the new recommendation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "signal_type": {"type": "string"},
                    "severity": {"type": "string"},
                },
                "required": ["signal_type", "severity"],
            },
        },
    },
]

TOOL_FN = {
    "get_signal_details":     get_signal_details,
    "get_affected_positions": get_affected_positions,
    "get_capital_headroom":   get_capital_headroom,
    "get_historical_analogs": get_historical_analogs,
}

SYSTEM_PROMPT = """You are a senior risk officer's AI assistant. Given a single AI Risk Signal, you produce ONE concrete remediation recommendation grounded in Lakehouse data.

Process:
1. Call get_signal_details(signal_id) to read the signal.
2. If it's a Market signal, call get_affected_positions(signal_id) to see the affected book.
3. If it's a Capital or IRRBB signal, call get_capital_headroom() to ground the recommendation in available headroom.
4. Call get_historical_analogs(signal_type, severity) to see what's worked before for similar signals.
5. Synthesize ONE recommendation.

Return ONLY a JSON object (no prose, no markdown) with this exact shape:

{
  "recommendation_type": "reduce | hedge | rotate | hold | raise_funding | request_capital | halt_trade",
  "title": "<10-12 word headline>",
  "rationale": "<2-3 sentence justification grounded in the data you retrieved>",
  "trades": [{"ticker": "...", "side": "BUY|SELL", "delta_market_value": <signed_usd>, "asset_class": "..."}] or null,
  "est_impact_recovery_usd": <number>,
  "est_impact_recovery_pct": <0-100>,
  "confidence_score": <0.0-1.0>,
  "execution_complexity": "Low | Medium | High",
  "data_sources_used": ["risk_signals", "risk_signal_lineage_v", "capital_stack", ...]
}

Rules:
- Confidence score must reflect how grounded the recommendation is in the actual data (more tool calls + clearer data = higher confidence).
- For non-market signals, trades = null.
- est_impact_recovery_usd should match the signal's calculated_impact_usd magnitude when applicable.
- Be specific. "Trim long-end USD duration" is good. "Reduce risk" is not."""


# ── Auth helpers ─────────────────────────────────────────────────────────────

def _get_token() -> str:
    """SP token via the existing _db helper (Foundation Models routes via Model
    Serving which the app SP can already call thanks to setup_genie_space.py)."""
    try:
        return _db._get_token()
    except Exception:
        return os.environ.get("DATABRICKS_TOKEN", "")


def _get_host() -> str:
    host = os.environ.get("DATABRICKS_HOST", "fevm-serverless-stable-suresh.cloud.databricks.com")
    if not host.startswith("http"):
        host = f"https://{host}"
    return host.rstrip("/")


# ── Agent loop ───────────────────────────────────────────────────────────────

@_TRACE(name="agent.recommendation_loop", span_type="AGENT")
def generate_recommendation(signal_id: str) -> dict:
    """Orchestrate the tool-calling LLM loop. Returns the structured recommendation."""
    host, token = _get_host(), _get_token()
    if not token:
        return {"error": "no auth token available"}

    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",   "content": f"Generate a recommendation for signal_id='{signal_id}'."},
    ]
    tool_calls_log: list[dict] = []

    for turn in range(MAX_TOOL_TURNS):
        r = requests.post(
            f"{host}/serving-endpoints/{MODEL_ENDPOINT}/invocations",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={
                "messages": messages,
                "tools": TOOL_SPECS,
                "tool_choice": "auto",
                "max_tokens": 1500,
                "temperature": 0.2,
            },
            timeout=60,
        )
        if r.status_code != 200:
            return {"error": f"LLM call failed: {r.status_code} {r.text[:200]}"}
        resp = r.json()["choices"][0]["message"]
        messages.append(resp)

        tool_calls = resp.get("tool_calls") or []
        if not tool_calls:
            # No tools left to call — final answer should be in resp.content
            content = resp.get("content", "")
            try:
                # Strip any accidental code-fence
                stripped = content.strip()
                if stripped.startswith("```"):
                    stripped = "\n".join(stripped.split("\n")[1:-1])
                rec = json.loads(stripped)
                return {
                    "recommendation": rec,
                    "tool_calls": tool_calls_log,
                    "turns": turn + 1,
                    "model": MODEL_ENDPOINT,
                }
            except Exception as e:
                return {"error": f"failed to parse final JSON: {e}", "raw": content, "tool_calls": tool_calls_log}

        # Execute each tool call
        for tc in tool_calls:
            fn_name = tc["function"]["name"]
            args = json.loads(tc["function"]["arguments"] or "{}")
            t0 = time.time()
            try:
                result = TOOL_FN[fn_name](**args)
                error = None
            except Exception as e:
                result = None
                error = str(e)
            elapsed_ms = int((time.time() - t0) * 1000)
            tool_calls_log.append({
                "name": fn_name, "args": args, "elapsed_ms": elapsed_ms,
                "result_preview": str(result)[:300] if result is not None else None,
                "error": error,
            })
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "name": fn_name,
                "content": json.dumps(result, default=str)[:8000] if result is not None else f"ERROR: {error}",
            })

    return {"error": f"hit MAX_TOOL_TURNS ({MAX_TOOL_TURNS}) without a final answer", "tool_calls": tool_calls_log}
