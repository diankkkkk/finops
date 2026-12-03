"""Foundation Model API client for AI Recommended Actions + Committee chat (Fix #4).

Uses the Databricks SDK to invoke `databricks-claude-sonnet-4-5` via the workspace's
Foundation Model serving endpoints. Falls back to a pre-canned response if the call
fails so the demo never blocks on infra.
"""

from __future__ import annotations

import json
import time
from typing import Any

from databricks.sdk import WorkspaceClient

from .core._config import logger

DEFAULT_MODEL = "databricks-claude-sonnet-4-5"
RECOMMEND_SYSTEM_PROMPT = """You are a senior FP&A consultant advising a bank's CFO and ALCO committee.

Given a single forecast ASSUMPTION (its metric, current value, plan, forecast, and optional seed
context), return TWO short narratives:

  - why_vs_plan : one sentence explaining WHY the current value differs from plan. Drivers, not
    numbers. Banking vocabulary (NIM, COF, NCO, FTP, deposit beta, CECL, vintage, CPA, etc.).
  - action     : one imperative sentence the FP&A or LoB lead should take next. Specific, names a
    stakeholder where relevant, ties to the variance.

Output strictly JSON: {
  "why_vs_plan": "<1 sentence>",
  "action": "<1 sentence imperative>",
  "urgency": "low|medium|high",
  "reasoning": "<1 sentence justifying the action>"
}

No prose outside the JSON, no markdown fences."""

COMMITTEE_SYSTEM_PROMPT = """You are an FP&A assistant in a banking forecast cockpit ("Meridian FP&A").

You can answer questions about the assumption ledger, the credit-card P&L (May MTD), and channel
performance. Be concise (1-3 sentences max). When you cite a number, also cite where it comes from
(e.g., "from forecast_output_kpis", "Net Income subtotal of pnl_actuals_vs_plan", etc.).

If the user's question is open-ended ("what should I focus on?"), prioritize variances over $5M and
flag CECL / ALCO / regulatory implications when relevant."""


class FmapiClient:
    """Wrap FMAPI serving-endpoint invocations through the WorkspaceClient SDK."""

    def __init__(self, ws: WorkspaceClient, model: str = DEFAULT_MODEL):
        self.ws = ws
        self.model = model

    def chat(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int = 400,
        temperature: float = 0.2,
    ) -> tuple[str, int]:
        """Return (response_text, latency_ms). Raises on infra failure; caller catches."""
        from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

        t0 = time.monotonic()
        try:
            resp = self.ws.serving_endpoints.query(
                name=self.model,
                messages=[
                    ChatMessage(role=ChatMessageRole.SYSTEM, content=system_prompt),
                    ChatMessage(role=ChatMessageRole.USER, content=user_message),
                ],
                max_tokens=max_tokens,
                temperature=temperature,
            )
        except Exception as e:
            logger.warning("FMAPI call failed (model=%s): %s", self.model, e)
            raise
        latency_ms = int((time.monotonic() - t0) * 1000)

        # Extract text from choices[0].message.content
        try:
            content = resp.choices[0].message.content if resp.choices else ""
        except Exception:
            content = ""
        return (str(content or ""), latency_ms)

    def recommend_action(self, assumption_context: dict[str, Any]) -> dict[str, Any]:
        """Return {action, urgency, reasoning, model, latency_ms}.

        On FMAPI failure, returns the assumption's pre-canned ai_recommended_action with a
        fallback flag so the UI can render without blocking.
        """
        user_msg = (
            f"Assumption: {assumption_context.get('metric_name', '?')}\n"
            f"Category: {assumption_context.get('category', '?')}\n"
            f"LOB: {assumption_context.get('lob', '?')}\n"
            f"Current value: {assumption_context.get('value_num', '?')} {assumption_context.get('unit', '')}\n"
            f"Plan value: {assumption_context.get('plan_value_num', 'n/a')}\n"
            f"Forecast value: {assumption_context.get('forecast_value_num', 'n/a')}\n"
            f"Why vs plan: {assumption_context.get('variance_why_plan', 'n/a')}\n"
            f"Rationale: {assumption_context.get('rationale', '')}"
        )
        try:
            text, lat = self.chat(RECOMMEND_SYSTEM_PROMPT, user_msg, max_tokens=200, temperature=0.1)
            # Parse JSON output
            text = text.strip()
            # Strip ```json fences if present
            if text.startswith("```"):
                text = text.split("```", 2)[1] if text.count("```") >= 2 else text
                if text.startswith("json"):
                    text = text[4:].strip()
            try:
                parsed = json.loads(text)
                return {
                    "why_vs_plan": str(parsed.get("why_vs_plan", "")).strip(),
                    "action": str(parsed.get("action", "")).strip(),
                    "urgency": str(parsed.get("urgency", "medium")).strip(),
                    "reasoning": str(parsed.get("reasoning", "")).strip(),
                    "model": self.model,
                    "latency_ms": lat,
                    "source": "fmapi",
                }
            except json.JSONDecodeError:
                return {
                    "why_vs_plan": str(assumption_context.get("variance_why_plan") or ""),
                    "action": text[:200],
                    "urgency": "medium",
                    "reasoning": "(model returned non-JSON; using raw text)",
                    "model": self.model,
                    "latency_ms": lat,
                    "source": "fmapi_raw",
                }
        except Exception:
            return {
                "why_vs_plan": str(assumption_context.get("variance_why_plan") or ""),
                "action": str(assumption_context.get("ai_recommended_action") or "No recommendation available."),
                "urgency": "medium",
                "reasoning": "FMAPI unavailable; using pre-canned recommendation.",
                "model": self.model,
                "latency_ms": 0,
                "source": "fallback",
            }

    def channel_rec(self, alert: dict[str, Any]) -> dict[str, Any]:
        """Generate the AI recommended-action for one channel alert.

        Detection is done by the Lakeflow rule engine (which fires `rule_id` per alert).
        This method only generates the prescriptive action narrative — direct FMAPI call.
        """
        sys_prompt = (
            "You are a banking Marketing Ops advisor.\n"
            "Given ONE channel acquisition alert (channel, severity, rule that fired, body),\n"
            "output ONE imperative recommended action — 1 short sentence, max 25 words.\n"
            "Banking-vocabulary aware (CPA, CPL, SEM, retargeting, cohort, LTV).\n"
            "Name the owning stakeholder (Marketing Ops, Digital, Branch, FP&A) and the next concrete step.\n"
            "DO NOT restate the alert — go straight to the action."
        )
        user_msg = (
            f"Channel: {alert.get('channel', '?')}\n"
            f"Severity: {alert.get('severity', '?')}\n"
            f"Alert title: {alert.get('title', '?')}\n"
            f"Detail: {alert.get('body', '')}\n"
            f"Rule fired: {alert.get('rule_id', '?')}  ({alert.get('rule_threshold', '')})"
        )

        try:
            text, lat = self.chat(sys_prompt, user_msg, max_tokens=120, temperature=0.2)
            return {
                "action": text.strip()[:300],
                "model": self.model,
                "latency_ms": lat,
                "source": "fmapi",
            }
        except Exception:
            return {
                "action": str(alert.get("canned_action") or "").strip(),
                "model": "",
                "latency_ms": 0,
                "source": "fallback",
            }

    def bridge_insight(self, row: dict[str, Any]) -> dict[str, Any]:
        """Diagnostic AI insight for one row of the "vs Key Assumptions" bridge.

        Generates the Column-3 root-cause text — distinct from Column 1 (descriptive variance) and
        Column 2 (prescriptive action). Direct FMAPI call to databricks-claude-sonnet-4-5.
        """
        sys_prompt = (
            "You are a diagnostic banking FP&A advisor.\n"
            "Given ONE bridge row (metric, assumed vs actual, $ NI impact, category, period), output ONE\n"
            "concise sentence that does ROOT-CAUSE separation: structural vs behavioral, one-off vs persistent,\n"
            "model-validated vs noise. DO NOT restate the numbers (Column 1 already does). DO NOT prescribe\n"
            "action (Column 2 already does). Banking vocabulary (CECL, ALCO, NCO, NIM, FTP, deposit beta, vintage).\n"
            "Max 35 words."
        )
        user_msg = (
            f"Metric: {row.get('metric_name', '?')}\n"
            f"Category: {row.get('category', '?')}\n"
            f"LOB: {row.get('lob', 'Credit Card')}\n"
            f"Period: {row.get('period_label', '?')}\n"
            f"Assumed (locked): {row.get('assumed_value', '?')} {row.get('unit', '')}\n"
            f"Actual: {row.get('actual_value', '?')} {row.get('unit', '')}\n"
            f"Variance: {row.get('variance_pct', 0):.2f}%\n"
            f"NI impact: ${row.get('ni_impact_usd', 0):,.0f}\n"
            f"Existing variance comment (col 1): {row.get('variance_comment', '')}\n"
        )

        try:
            text, lat = self.chat(sys_prompt, user_msg, max_tokens=120, temperature=0.2)
            return {
                "insight": text.strip()[:400],
                "model": self.model,
                "latency_ms": lat,
                "source": "fmapi",
            }
        except Exception:
            return {
                "insight": str(row.get("ai_recommendation") or ""),
                "model": "",
                "latency_ms": 0,
                "source": "fallback",
            }

    def forecast_variance_why(self, rows: list[dict[str, Any]]) -> dict[str, Any]:
        """Batch: one FMAPI call produces a one-sentence "Why" per KPI row.

        The model sees every visible KPI at once so it can write coherent commentary
        across rows (e.g. "Net Income miss tracks the rewards accrual run-rate plus
        COF beta shock"). Returns {insights: {kpi_name: why}, model, latency_ms, source}.

        On total failure returns insights={} and source="fallback"; the caller then
        falls back to each row's seed `fallback_why` so the UI never goes blank.
        """
        if not rows:
            return {"insights": {}, "model": "", "latency_ms": 0, "source": "fallback"}

        sys_prompt = (
            "You are a banking FP&A advisor writing the variance commentary column for a CFO's "
            "forecast outputs review. You will receive a JSON array of KPI rows with actual / "
            "plan / forecast / delta%.\n\n"
            "For EACH row return ONE concise sentence (max 25 words) explaining the WHY behind "
            "the delta. Use banking vocabulary (NIM, COF, NCO, deposit beta, vintage, FTP, CECL, "
            "interchange, CPA) where it fits the metric. Don't restate the numbers — write the "
            "DRIVER STORY. Stay grounded in the data the row carries; if a row is on plan, say so.\n\n"
            "Return ONLY a JSON object mapping kpi_name -> why_string. No prose, no markdown, no "
            "code fences. Use the exact kpi_name strings provided."
        )
        payload = [
            {
                "kpi_name": r["kpi_name"],
                "actual": r.get("value_usd", 0),
                "plan": r.get("plan_usd", 0),
                "forecast": r.get("forecast_usd", 0),
                "delta_pct": round(float(r.get("delta_pct", 0)), 2),
            }
            for r in rows
        ]
        user_msg = json.dumps(payload, indent=2)

        try:
            text, lat = self.chat(sys_prompt, user_msg, max_tokens=900, temperature=0.2)
        except Exception:
            return {"insights": {}, "model": "", "latency_ms": 0, "source": "fallback"}

        text = text.strip()
        if text.startswith("```"):
            text = text.split("```", 2)[1] if text.count("```") >= 2 else text
            if text.startswith("json"):
                text = text[4:].strip()
        try:
            parsed = json.loads(text)
            if not isinstance(parsed, dict):
                return {"insights": {}, "model": self.model, "latency_ms": lat, "source": "fallback"}
            insights = {str(k): str(v).strip()[:300] for k, v in parsed.items()}
            return {
                "insights": insights,
                "model": self.model,
                "latency_ms": lat,
                "source": "fmapi",
            }
        except json.JSONDecodeError:
            logger.warning("forecast_variance_why: non-JSON FMAPI response: %s", text[:200])
            return {"insights": {}, "model": self.model, "latency_ms": lat, "source": "fallback"}

    def performance_exec_summary(
        self, period_label: str, kpis: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """One-paragraph executive summary across the top-of-page KPI strip.

        Caller passes the rendered KPI tiles (label, value, plan, delta_pct, unit).
        Returns {summary, model, latency_ms, source}.
        """
        if not kpis:
            return {"summary": "", "model": "", "latency_ms": 0, "source": "fallback"}

        sys_prompt = (
            "You are briefing a bank CFO on the top-of-page KPI strip for the period shown. "
            "You will receive the period label and a JSON array of KPI tiles (label, value, "
            "plan, delta_pct, unit).\n\n"
            "Write an EXECUTIVE SUMMARY in EXACTLY 2 short sentences, max 50 words total:\n"
            "  Sentence 1: headline — the 1-2 most material P&L or scale movements vs plan, "
            "with $ or % deltas.\n"
            "  Sentence 2: the one unit-economics or scale signal an executive should focus "
            "on (e.g., balance per active, spend per active, active-account growth), with the "
            "one implication for next cycle.\n\n"
            "Banking vocabulary (NIM, NCO, COF, deposit beta, vintage, CECL, CPA, interchange) "
            "where it fits. Plain prose only — no bullets, no markdown, no headings, no "
            "preamble. Do not start with 'In ' or repeat the period name."
        )
        user_msg = json.dumps({"period": period_label, "kpis": kpis}, indent=2)

        try:
            text, lat = self.chat(sys_prompt, user_msg, max_tokens=200, temperature=0.2)
            return {
                "summary": text.strip(),
                "model": self.model,
                "latency_ms": lat,
                "source": "fmapi",
            }
        except Exception:
            return {"summary": "", "model": self.model, "latency_ms": 0, "source": "fallback"}

    def bridge_talk_track(self, kpi: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
        """Return {talk_track, model, latency_ms, source} for the waterfall CFO talk-track.

        FMAPI generates one CFO-ready paragraph (2-4 sentences) from the bridge rows.
        On failure the caller falls back to the deterministic template in the UI.
        """
        if not steps:
            return {"talk_track": "", "model": "", "latency_ms": 0, "source": "fallback"}

        sys_prompt = (
            "You are briefing a bank CFO on a waterfall bridge from Plan to Actual for a single "
            "P&L line. You will receive the KPI name, the baseline, the signed driver buckets "
            "(label, $ contribution, driver_detail), and the final actual.\n\n"
            "FIRST, internally compute (do not show your work):\n"
            "  - total_unfav = sum of all driver buckets with contribution_usd < 0  (a negative number)\n"
            "  - total_fav   = sum of all driver buckets with contribution_usd > 0\n"
            "  - net_delta   = final − baseline  (this MUST equal total_unfav + total_fav)\n"
            "  - largest_unfav = the single most-negative bucket\n"
            "  - largest_fav   = the single most-positive bucket\n\n"
            "Then write an EXECUTIVE SUMMARY in EXACTLY 2 short sentences, max 50 words total:\n"
            "  Sentence 1: headline using TOTALS — '$X miss/beat vs plan (Y% of baseline): "
            "$|total_unfav|M of headwind offset by $total_favM of tailwind.'\n"
            "  Sentence 2: name largest_unfav and largest_fav inline (label + $) with a one-clause "
            "diagnosis — structural vs timing/cohort — and the one implication for next cycle or ALCO. "
            "No fluff, no hedging.\n\n"
            "Use TOTALS in sentence 1, not single-driver amounts. Banking vocabulary (NIM, COF, NCO, "
            "FTP, deposit beta, CECL, vintage, CPA, interchange) where it fits. Plain prose only — "
            "no bullets, no markdown, no headings, no preamble."
        )
        payload = {
            "kpi": kpi,
            "baseline_usd": next(
                (s.get("contribution_usd") for s in steps if s.get("step_kind") == "baseline"),
                None,
            ),
            "final_usd": next(
                (s.get("contribution_usd") for s in steps if s.get("step_kind") == "final"),
                None,
            ),
            "driver_buckets": [
                {
                    "label": s.get("step_label"),
                    "contribution_usd": s.get("contribution_usd"),
                    "driver_detail": s.get("driver_detail", ""),
                }
                for s in steps
                if s.get("step_kind") == "delta"
            ],
        }
        user_msg = json.dumps(payload, indent=2)

        try:
            text, lat = self.chat(sys_prompt, user_msg, max_tokens=200, temperature=0.2)
            return {
                "talk_track": text.strip(),
                "model": self.model,
                "latency_ms": lat,
                "source": "fmapi",
            }
        except Exception:
            return {"talk_track": "", "model": self.model, "latency_ms": 0, "source": "fallback"}

    def committee_chat(self, user_message: str, context: str = "") -> dict[str, Any]:
        """Return {answer, model, latency_ms, source} for the Committee & Genie panel."""
        sys = COMMITTEE_SYSTEM_PROMPT
        if context:
            sys = sys + "\n\nCURRENT CONTEXT:\n" + context
        try:
            text, lat = self.chat(sys, user_message, max_tokens=350, temperature=0.3)
            return {
                "answer": text.strip(),
                "model": self.model,
                "latency_ms": lat,
                "source": "fmapi",
            }
        except Exception:
            return {
                "answer": "(FMAPI unavailable — in demo mode this would call databricks-claude-sonnet-4-5 with the current view as context.)",
                "model": self.model,
                "latency_ms": 0,
                "source": "fallback",
            }
