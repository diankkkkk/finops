"""The investigation graph — one real ReAct agent, six tools, two genuinely-blocking human gates.

Reshaped from the shipped afc-suite investigations headless graph (structural routing, the finalize
chokepoint, the decision span the Agent Ledger reads). The demo addition: two gates that actually PAUSE
the run and wait for a human click before continuing (spec §7.6 / Scene 4 build note — a gate that
auto-advances defeats the screen).

Execution model. The graph runs step by step under an async orchestrator that streams each tool result
to the UI as it completes (the trace column is the product, not a spinner). When a gate tool
(``determine_nba`` for a SAR-candidate) returns ``gate_required``,
the orchestrator opens a gate on the EventStore and awaits the human's decision before feeding the next
step. The graph is therefore driven a-node-at-a-time by the orchestrator rather than run to completion in
one ``invoke`` — that is what lets a human block it mid-run. The reasoning, tool calls and model
inference are all real; only the customer-side inputs are the seeded fixtures.

``session_id == case_id`` (the deliberate deviation): one case is one investigation is one Agent Ledger
session, so the workbench joins the trace to the case.
"""
from __future__ import annotations

import json
import logging
import os
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from .prompt import SUPERVISOR_PROMPT
from .tools import GATE_TOOLS, MANDATORY_GATHER, TOOL_REGISTRY, init_tools

logger = logging.getLogger(__name__)

MAX_TURNS = 14


def _short(name: str) -> str:
    return str(name or "").rsplit("__", 1)[-1]


class InvestigationRunner:
    """Drives one investigation a-node-at-a-time so a human gate can block mid-run.

    Not a LangGraph compiled graph: the demo needs to PAUSE at a gate and stream each step to the UI, so
    the loop is explicit here (still a genuine ReAct loop — the model picks the tools, the results drive
    the reasoning). The gate is awaited through the injected ``on_gate`` coroutine.
    """

    def __init__(self, llm, *, case: dict, on_step, on_gate, sql_runner):
        self.llm = llm
        self.case = case
        self.case_id = case["case_id"]
        self.customer_id = case.get("customer_id")
        self.on_step = on_step          # async (kind, status, title, summary, details) -> None
        self.on_gate = on_gate          # async (gate: dict) -> decision: dict
        self.messages: list = [SystemMessage(content=SUPERVISOR_PROMPT),
                               HumanMessage(content=_case_brief(case))]
        self.tools = {name: t for name, t in TOOL_REGISTRY.items()}
        self.model = llm.bind_tools(list(self.tools.values()))
        self.turns = 0
        self.gather_seen = False
        self.gate_outcomes: dict[str, dict] = {}   # tool -> human decision

    async def run(self) -> dict:
        """Run to a stated conclusion, pausing at each human gate. Returns the findings dict."""
        import time
        while self.turns < MAX_TURNS:
            self.turns += 1
            response = await _ainvoke(self.model, self.messages)
            self.messages.append(response)
            calls = getattr(response, "tool_calls", None) or []
            if not calls:
                # No tool call — either the agent is done, or we nudge the mandatory floor once.
                if not self.gather_seen:
                    self.messages.append(HumanMessage(content=(
                        "You have not called gather_data yet. Assemble the subject first — no "
                        "conclusion can stand without it.")))
                    continue
                break
            for call in calls:
                name = _short(call.get("name", ""))
                tool = self.tools.get(name)
                if tool is None:
                    self.messages.append(ToolMessage(content=json.dumps({"error": f"unknown tool {name}"}),
                                                     tool_call_id=call.get("id", "")))
                    continue
                await self.on_step("step", "running", _title(name), _running_summary(name), {"tool": name})
                t0 = time.monotonic()
                result = await _ainvoke_tool(tool, call, self._injected_state())
                dt = int((time.monotonic() - t0) * 1000)
                if name == MANDATORY_GATHER:
                    self.gather_seen = True
                parsed = _safe_json(result)
                await self.on_step("step", "completed", _title(name), _done_summary(name, parsed),
                                   {"tool": name, "elapsed_ms": dt,
                                    "evidence_ids": parsed.get("evidence_ids", []),
                                    "result": parsed})
                self.messages.append(ToolMessage(content=result, tool_call_id=call.get("id", "")))
                # A GATE: the tool result asks for human confirmation → pause the run.
                if name in GATE_TOOLS and parsed.get("gate_required"):
                    decision = await self._raise_gate(name, parsed)
                    self.gate_outcomes[name] = decision
                    # feed the human's decision back to the agent as a fact
                    self.messages.append(HumanMessage(content=(
                        f"HUMAN DECISION on {name}: {json.dumps(decision)}. Treat this as established "
                        f"fact and continue.")))
        return await self._finalize()

    async def _raise_gate(self, tool: str, parsed: dict) -> dict:
        gate = {
            "tool": tool,
            "question": _gate_question(tool, parsed),
            "confidence": parsed.get("confidence"),
            "floor": parsed.get("autonomy_floor"),
            "recommendation": parsed.get("recommendation"),
            "options": (["confirm", "reject", "request_evidence"] if tool == "resolve_identity"
                        else ["approve", "override", "reject"]),
        }
        await self.on_step("gate", "awaiting", _title(tool) + " — human confirmation required",
                           gate["question"], gate)
        decision = await self.on_gate(gate)     # BLOCKS until the human clicks
        await self.on_step("gate", "resumed", _title(tool) + " — human decided",
                           _decision_summary(tool, decision), {"tool": tool, "decision": decision})
        return decision

    def _injected_state(self) -> dict:
        return {"case_id": self.case_id, "customer_id": self.customer_id,
                "case_type": self.case.get("case_type") or "full_edd", "messages": self.messages}

    async def _finalize(self) -> dict:
        """Record findings on the fixed form, run the independent judge, apply the bounded-agency gate,
        stamp the decision span the Agent Ledger reads. Mirrors the shipped engine's finalize."""
        found = await _record_findings(self.llm, self.messages)
        case_id = self.case_id
        if not found:
            _stamp_decision_span(case_id, recommendation="escalate", confidence=0.0, risk="unknown",
                                 routed=True, reason="no stated conclusion within step budget (fail-closed)")
            findings = {"recommendation": "escalate", "confidence": 0.0, "routed_for_review": True,
                        "rationale": "no stated conclusion — escalated (fail-closed)"}
            await self.on_step("decision", "completed", "Decision", "escalate (fail-closed)", findings)
            return findings

        # independent adversarial judge
        verdict = await _run_judge(self.llm, found)
        _stamp_judge_step(case_id, verdict)

        # bounded-agency gate (deterministic): SAR-candidate always routed; strong challenge tightens.
        rec = found["recommendation"]
        routed = rec in ("file_sar", "exit_relationship") or verdict.get("challenge_strong") \
            or found.get("investigation_risk") in (None, "unknown") or float(found.get("confidence", 0)) < 0.80
        tightened = False
        if verdict.get("challenge_strong") and rec == "proceed":
            rec = "escalate"; tightened = True
        # capture any override the human made at the determine_nba gate
        override = self.gate_outcomes.get("determine_nba")
        findings = {
            "recommendation": rec, "confidence": float(found.get("confidence", 0.0)),
            "routed_for_review": bool(routed), "tightened": tightened,
            "investigation_risk": found.get("investigation_risk"),
            "rationale": found.get("rationale", ""), "narrative": found.get("narrative", ""),
            "evidence_gaps": found.get("evidence_gaps", []),
            "identity_gate": self.gate_outcomes.get("resolve_identity"),
            "action_gate": override,
            "judge": {"challenge_strength": verdict.get("challenge_strength"),
                      "counter_action": verdict.get("counter_action"), "reason": verdict.get("reason")},
        }
        _stamp_decision_span(case_id, recommendation=rec, confidence=findings["confidence"],
                             risk=found.get("investigation_risk") or "unknown", routed=bool(routed),
                             reason="; ".join(_reasons(rec, verdict, found)), tightened=tightened)
        await self.on_step("decision", "completed", "Recommended disposition",
                           f"{rec} (routed for human review)" if routed else rec, findings)
        return findings


# ── helpers ───────────────────────────────────────────────────────────────────────────────────────
def _reasons(rec: str, verdict: dict, found: dict) -> list[str]:
    out = []
    if rec in ("file_sar", "exit_relationship"):
        out.append("SAR-candidate outcome — four-eyes human review (INV-003)")
    if verdict.get("challenge_strong"):
        out.append(f"adversarial review raised a strong challenge: {verdict.get('reason', '')}")
    if found.get("investigation_risk") in (None, "unknown"):
        out.append("risk tier unresolved — escalate")
    return out


async def _ainvoke(model, messages):
    import asyncio
    return await asyncio.to_thread(model.invoke, messages)


async def _ainvoke_tool(tool, call, state) -> str:
    import asyncio
    args = dict(call.get("args") or {})
    args["state"] = state
    return await asyncio.to_thread(tool.invoke, args)


def _safe_json(s: str) -> dict:
    try:
        d = json.loads(s)
        return d if isinstance(d, dict) else {"value": d}
    except (json.JSONDecodeError, TypeError):
        return {}


async def _record_findings(llm, messages) -> dict | None:
    import asyncio
    from pydantic import BaseModel, Field
    from typing import Literal

    class _Findings(BaseModel):
        recommendation: Literal["proceed", "escalate", "file_sar", "exit_relationship"] = Field(
            description="Your recommended disposition. When unsure, escalate.")
        confidence: float = Field(description="0.0-1.0 confidence in this recommendation.")
        investigation_risk: str = Field(description="low|medium|substantial|high|unknown")
        rationale: str = Field(description="What you established and why, naming the specific evidence.")
        evidence_gaps: list[str] = Field(default_factory=list)
        narrative: str = Field(default="", description="2-4 sentence decision narrative for the reviewer/SAR.")

    try:
        structured = llm.with_structured_output(_Findings)
        result = await asyncio.to_thread(structured.invoke, list(messages) + [HumanMessage(content=(
            "Your investigation is complete. Record your findings for the audit record: recommendation, "
            "confidence, risk tier, rationale naming the evidence, and a decision narrative."))])
        found = result if isinstance(result, _Findings) else _Findings.model_validate(result)
        return found.model_dump()
    except Exception as exc:  # noqa: BLE001
        logger.error("could not record findings (%s) — escalating fail-closed", exc, exc_info=True)
        return None


async def _run_judge(llm, found: dict) -> dict:
    """The independent adversarial judge — a separate model turn arguing the other side. Fail-closed:
    on any error it returns a strong challenge (never a silent all-clear)."""
    import asyncio
    from pydantic import BaseModel, Field
    from typing import Literal

    class _Verdict(BaseModel):
        challenge_strength: Literal["none", "weak", "strong"] = Field(
            description="How strongly the evidence argues AGAINST the recommendation.")
        counter_action: str = Field(description="The action the counter-argument would support.")
        reason: str = Field(description="The strongest argument against the recommendation.")

    prompt = (f"You are an independent reviewer. The investigating agent recommends "
              f"'{found['recommendation']}' (confidence {found.get('confidence')}, risk "
              f"{found.get('investigation_risk')}). Its rationale: {found.get('rationale')}. Argue the "
              f"OTHER side as strongly as the evidence allows. Is there a material gap or a more "
              f"conservative action the evidence supports?")
    try:
        structured = llm.with_structured_output(_Verdict)
        v = await asyncio.to_thread(structured.invoke, [HumanMessage(content=prompt)])
        vd = v if isinstance(v, _Verdict) else _Verdict.model_validate(v)
        d = vd.model_dump()
        d["challenge_strong"] = d.get("challenge_strength") == "strong"
        return d
    except Exception as exc:  # noqa: BLE001
        logger.error("adversarial judge failed (%s) — returning strong challenge (fail-closed)", exc)
        return {"challenge_strength": "strong", "counter_action": "escalate",
                "reason": "independent review could not run — escalate (fail-closed)",
                "challenge_strong": True}


def _stamp_decision_span(case_id: str, *, recommendation: str, confidence: float, risk: str,
                         routed: bool, reason: str, tightened: bool = False) -> None:
    try:
        import mlflow
        with mlflow.start_span(name="agent_decision") as span:
            attrs = {"decision.session": case_id, "decision.actor": "agent", "decision.event_seq": 1,
                     "decision.outcome": recommendation, "decision.confidence": float(confidence),
                     "decision.investigation_risk": risk,
                     "decision.routed_for_review": str(routed).lower()}
            if reason:
                attrs["decision.review_reason"] = reason[:900]
            if tightened:
                attrs["decision.gate_tightened"] = "true"
            for k, v in attrs.items():
                span.set_attribute(k, v)
    except Exception as exc:  # noqa: BLE001
        logger.error("could not stamp agent_decision span for %s: %s", case_id, exc)


def _stamp_judge_step(case_id: str, verdict: dict) -> None:
    try:
        import mlflow
        with mlflow.start_span(name="adversarial_review") as span:
            span.set_attribute("step.type", "guardrail")
            span.set_attribute("judge.challenge_strength", str(verdict.get("challenge_strength")))
            span.set_attribute("judge.counter_action", str(verdict.get("counter_action")))
            span.set_attribute("judge.reason", str(verdict.get("reason"))[:900])
    except Exception as exc:  # noqa: BLE001
        logger.error("could not stamp adversarial_review span for %s: %s", case_id, exc)


def _case_brief(case: dict) -> str:
    return "\n".join([
        "INVESTIGATION CASE",
        f"  case_id: {case.get('case_id')}",
        f"  customer_id: {case.get('customer_id') or 'none'}",
        f"  case_type: {case.get('case_type')}",
        f"  case_priority: {case.get('case_priority')}",
        "Gather the facts yourself with your tools; nothing has been assembled for you.",
    ])


def _title(tool: str) -> str:
    return {"gather_data": "Gather data", "analyse_network": "Analyse network",
            "resolve_identity": "Link analysis", "score_risk": "Score risk",
            "determine_nba": "Recommended disposition", "assemble_case": "Assemble case file"}.get(tool, tool)


def _running_summary(tool: str) -> str:
    return {"gather_data": "Assembling Customer 360, flow, screening, media",
            "analyse_network": "2-hop expansion, ownership chain resolution",
            "resolve_identity": "Alias linkage from device / phone / account reuse",
            "score_risk": "FFIEC two-factor re-score",
            "determine_nba": "Weighing the recommended disposition",
            "assemble_case": "Building the report and evidence index"}.get(tool, "…")


def _done_summary(tool: str, parsed: dict) -> str:
    if tool == "gather_data":
        f = parsed.get("transaction_flow_by_leg") or []
        return f"{len(f)} flow legs · {len(parsed.get('negative_media_hits') or [])} media hits"
    if tool == "analyse_network":
        return f"BO {parsed.get('effective_beneficial_ownership_pct')}% · {len(parsed.get('network_links') or [])} links"
    if tool == "resolve_identity":
        return f"alias '{parsed.get('alias')}' · confidence {parsed.get('confidence')} < {parsed.get('autonomy_floor')} floor"
    if tool == "score_risk":
        return f"residual {parsed.get('residual')} {parsed.get('band')}"
    if tool == "determine_nba":
        return f"{parsed.get('recommendation')} · {'human review' if parsed.get('gate_required') else 'routed'}"
    if tool == "assemble_case":
        return f"{len(parsed.get('evidence_index') or [])} evidence items"
    return parsed.get("status", "done")


def _gate_question(tool: str, parsed: dict) -> str:
    if tool == "resolve_identity":
        return (f"The platform links the alias \"{parsed.get('alias')}\" to this subject at confidence "
                f"{parsed.get('confidence')}, below the {parsed.get('autonomy_floor')} floor. Confirm the link?")
    return (f"The agent recommends {parsed.get('recommendation')}. This is a SAR-candidate outcome that "
            f"requires four-eyes human review. Approve, override, or reject?")


def _decision_summary(tool: str, decision: dict) -> str:
    d = decision.get("decision") or decision.get("action") or json.dumps(decision)
    return f"{d}" + (f" — {decision.get('reason')}" if decision.get("reason") else "")


def build_runner(llm, *, case: dict, on_step, on_gate, sql_runner) -> InvestigationRunner:
    if not TOOL_REGISTRY:
        init_tools()
    from .tools import set_sql_runner
    set_sql_runner(sql_runner)
    return InvestigationRunner(llm, case=case, on_step=on_step, on_gate=on_gate, sql_runner=sql_runner)
