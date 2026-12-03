"""The conversational CDD intake agent — the live counterpart to the headless batch pipeline.

A single ReAct-style LangGraph chat agent that onboards one customer through natural conversation
(identity capture → screening → risk read → verdict), binding KYC's UC screening/enrichment functions
plus the local risk-tier read, compliance gate, and ownership analysis. The intake app (Phase 8)
builds the graph and streams it; ``cdd_records`` persistence of the live verdict lands with the app.

  build_conversational_graph(llm) — the uncompiled graph (compile with a checkpointer for multi-turn)
  init_tools(catalog, kyc_schema) — populate TOOL_REGISTRY before building the graph
  extract_decision(text)          — parse the agent's closing <decision> block
  extract_ownership(text)         — parse the corporate <ownership> block (beneficial owners)
"""
from __future__ import annotations

from kyc.agent.chat_graph import (build_conversational_graph, extract_decision,
                                     extract_ownership, make_chat_agent)
from kyc.agent.tools import TOOL_REGISTRY, build_tool_registry, init_tools

__all__ = [
    "build_conversational_graph",
    "extract_decision",
    "extract_ownership",
    "make_chat_agent",
    "init_tools",
    "build_tool_registry",
    "TOOL_REGISTRY",
]
