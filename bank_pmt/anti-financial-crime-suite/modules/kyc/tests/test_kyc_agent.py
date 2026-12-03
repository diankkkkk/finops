"""Agent-layer tests — the conversational graph's control flow + pure ownership analysis.

No live warehouse / model: we stub the tool registry with plain @tool functions and drive the graph
with a scripted fake chat model, so these run offline. They exercise the graph's routing (tool turn →
tools → back to agent; a <decision> ends the conversation; otherwise it waits for the user), the
decision parser, and the pure ownership-chain analysis. The UC functions themselves are SQL, exercised
live in verify.py — not here.
"""
from __future__ import annotations

import json

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from kyc.agent.chat_graph import build_conversational_graph, extract_decision, extract_ownership
from kyc.core.ownership_analysis import analyse_ownership_chain
from kyc.agent.tools import TOOL_REGISTRY


# ── ownership block parsing (corporate lane) ────────────────────────────────────
def test_extract_ownership_parses_block():
    text = ('<say>All set, I\'ll be in touch.</say>\n'
            '<ownership>{"beneficial_owners": [{"full_name": "Thomas Berger", "ownership_percentage": 60, '
            '"control_type": "direct", "nationality": "Dutch"}], "has_nominees": false, '
            '"has_indirect_control": false}</ownership>\n'
            '<decision>{"recommendation": "escalate", "confidence_score": 0.8, "risk_rating": "low"}</decision>')
    o = extract_ownership(text)
    assert o["beneficial_owners"][0]["full_name"] == "Thomas Berger"
    assert o["has_nominees"] is False
    # the decision still parses independently from the same message
    assert extract_decision(text)["recommendation"] == "escalate"


def test_extract_ownership_strips_json_fence():
    # the model sometimes wraps the block in a ```json fence — the hardened parse must still read it
    text = '<ownership>```json\n{"beneficial_owners": [], "has_nominees": true}\n```</ownership>'
    o = extract_ownership(text)
    assert o is not None and o["has_nominees"] is True


def test_extract_ownership_absent_or_malformed_returns_none():
    assert extract_ownership("<say>Individual, no company.</say>") is None      # individual: no block
    assert extract_ownership("<ownership>not json at all</ownership>") is None  # malformed → fail-closed
    assert extract_ownership('<ownership>["a","list"]</ownership>') is None     # non-dict → None


# ── decision parsing ──────────────────────────────────────────────────────────
def test_extract_decision_parses_block():
    text = ('Thanks, all set. '
            '<decision>{"recommendation": "onboard", "confidence_score": 0.9, '
            '"risk_rating": "low", "evidence_summary": "clean"}</decision>')
    d = extract_decision(text)
    assert d["recommendation"] == "onboard"
    assert d["confidence_score"] == 0.9


def test_extract_decision_absent_returns_none():
    assert extract_decision("just a normal message") is None
    assert extract_decision("<decision>not json</decision>") is None


# ── graph wiring (offline, stubbed tools + scripted model) ──────────────────────
class _ScriptedModel(GenericFakeChatModel):
    """A fake chat model whose bind_tools is a no-op (returns self) so the graph can bind the stub
    tools offline — GenericFakeChatModel.bind_tools raises NotImplementedError otherwise."""

    def bind_tools(self, tools, *, tool_choice=None, **kwargs):  # noqa: ARG002
        return self


@tool
def _fake_sanctions(search_name: str) -> str:
    """stub"""
    return "no matches"


@pytest.fixture
def stub_tools(monkeypatch):
    """Populate TOOL_REGISTRY with one harmless stub so build_conversational_graph binds without a
    live warehouse."""
    monkeypatch.setitem(TOOL_REGISTRY, "sanctions_check", _fake_sanctions)
    yield
    TOOL_REGISTRY.pop("sanctions_check", None)


@pytest.mark.asyncio
async def test_graph_builds_and_greets(stub_tools):
    # A model that returns a plain greeting (no tool calls, no decision) → the agent should route to
    # wait_for_user (pause for the customer), i.e. the graph compiles and the entry node runs.
    model = _ScriptedModel(messages=iter([AIMessage(content="Hi! What's your full legal name?")]))
    g = build_conversational_graph(model).compile()
    # entry node produces the greeting; the graph then interrupts at wait_for_user.
    out = await g.ainvoke({"session_id": "s1", "segment": "retail_sme"})
    msgs = out["messages"]
    assert any("legal name" in getattr(m, "content", "") for m in msgs)


@pytest.mark.asyncio
async def test_graph_ends_on_decision(stub_tools):
    decision = ('All done. <decision>{"recommendation": "escalate", "confidence_score": 0.4, '
                '"risk_rating": "high", "evidence_summary": "wealth case routed to advisor"}</decision>')
    model = _ScriptedModel(messages=iter([AIMessage(content=decision)]))
    # A writer is supplied because the graph routes THROUGH the governed write to reach its end, and a graph
    # that records a verdict nowhere is not the one the app runs. It records a cleared case, so the run ends
    # rather than continuing into the review path.
    async def record(state):
        return {"cdd_id": "cdd-test", "awaiting_human_review": False}

    g = build_conversational_graph(model, record_decision=record).compile()
    out = await g.ainvoke({"session_id": "s2", "segment": "wealth"})
    assert out["conversation_complete"] is True
    assert out["recommendation"] == "escalate"
    assert out["risk_rating"] == "high"


@pytest.mark.asyncio
async def test_reaching_the_write_with_no_writer_raises(stub_tools):
    """A graph that routes into the governed write with no writer must fail, not end quietly.

    None is a legitimate way to build this graph — a cohort review's verdicts are written set-based by its
    driver, so its graph needs no writer and never routes here. That makes ARRIVING here without one a wiring
    mistake, and the failure mode it used to have was the dangerous one: the node returned nothing and the case
    left through the closing edge as though its verdict had been recorded.
    """
    decision = ('Done. <decision>{"recommendation": "onboard", "confidence_score": 0.9, '
                '"risk_rating": "low", "evidence_summary": "retail case"}</decision>')
    model = _ScriptedModel(messages=iter([AIMessage(content=decision)]))
    g = build_conversational_graph(model).compile()
    with pytest.raises(RuntimeError, match="no writer"):
        await g.ainvoke({"session_id": "s3", "segment": "retail_sme"})


# ── pure ownership analysis ─────────────────────────────────────────────────────
def test_ownership_analysis_clean_chain():
    chain = json.dumps([
        {"level": 1, "owner_name": "Jane Roe", "owner_jurisdiction": "netherlands",
         "ownership_pct": 100, "owner_entity_type": "individual",
         "verification_status": "verified", "ubo_identified": True},
    ])
    out = analyse_ownership_chain(chain)
    assert out["ubo_identified"] is True
    assert out["high_risk_jurisdiction_count"] == 0
    assert out["opacity_score"] <= 0.2


def test_ownership_analysis_flags_offshore_unresolved_ubo():
    chain = json.dumps([
        {"level": 1, "owner_name": "Holdco Ltd", "owner_jurisdiction": "bvi", "ownership_pct": 60,
         "owner_entity_type": "nominee company", "verification_status": "unverified",
         "ubo_identified": False},
        {"level": 2, "owner_name": "Trust X", "owner_jurisdiction": "cayman islands",
         "ownership_pct": 40, "owner_entity_type": "trust", "verification_status": "pending",
         "ubo_identified": False},
    ])
    out = analyse_ownership_chain(chain)
    assert out["ubo_identified"] is False
    assert out["high_risk_jurisdiction_count"] >= 1
    flags = " ".join(out["risk_flags"]).lower()
    assert "ubo" in flags or "beneficial owner" in flags
    assert "nominee" in flags or "trust" in flags
    assert out["opacity_score"] > 0.4


def test_every_tool_whose_argument_is_mandatory_says_so_in_the_prompt():
    """A tool with a required argument must be described as required, or the agent calls it before it can.

    ``check_sanctioned_country`` takes an ISO country code and has no default, so a call carrying none is
    rejected outright. The prompt said which argument to pass but never that the call is impossible without
    it — and the agent, screening "in the background" as instructed, ran the geographic screen before the
    customer had given a nationality. It sent `{}`, the call was refused, and it retried the same empty call:
    12 rejected screens across the run, none of them recorded, and no assertion noticed because a tool span is
    not a graph step.

    The tools that take NO arguments are the precedent this follows: each already states that it reads an
    upload and must be called only AFTER one arrives. A mandatory argument needs the same treatment.
    """
    from kyc.agent.chat_graph import _SYSTEM_PROMPT

    line = next((l for l in _SYSTEM_PROMPT.splitlines()
                 if l.startswith("- check_sanctioned_country")), None)
    assert line, "the prompt does not tell the agent what to pass to check_sanctioned_country"
    lowered = line.lower()
    assert "required" in lowered, (
        "the country argument is not stated as required, so the screen gets called before the customer has "
        "given a country and the call is rejected")
    assert "ask" in lowered or "only call" in lowered or "once" in lowered, (
        "the prompt does not say what to do when the country is not known yet, which is when the empty call "
        "happens")
