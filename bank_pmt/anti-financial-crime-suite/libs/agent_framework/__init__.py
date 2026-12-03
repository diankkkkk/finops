"""Generic conversational-agent engine plumbing — domain-agnostic, reusable by any AFC module.

Deliberately free of any ``modules.*`` import: a module (KYC today, screening/monitoring tomorrow)
wires its own graph, message-rendering, decision parsing, and persistence into the generic
``ChatService`` via ``ChatServiceHooks`` — the framework never reaches into a module.

  * ``warehouses`` — the dedicated-SQL-warehouse resolver (fail-loud).
  * ``db`` — Lakebase connection + chat-schema bootstrap (chat_sessions/chat_messages only).
  * ``checkpointer`` — the Lakebase-backed LangGraph AsyncPostgresSaver (fresh-token pool).
  * ``sql`` — parameterized SQL execution over a SQL warehouse.
  * ``document_parsing`` — ``ai_parse_document`` over the warehouse (any uploaded document).
  * ``mlflow_tracing`` — MLflow 3 UC-backed trace setup (the Agent Ledger's feed).
  * ``chat_service`` — the SSE-streaming chat-session service: manages Lakebase sessions, streams a
    LangGraph agent, and delegates the domain behaviour to injected ``ChatServiceHooks``.

Domain-specific pieces live in their module, not here — e.g. KYC's ``scrub_output`` (its tool
vocabulary), ``extract_screens`` (its ``screening_checks`` reconstruction), and ``persist_live``.
"""
