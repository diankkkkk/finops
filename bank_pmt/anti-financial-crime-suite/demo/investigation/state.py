"""The investigation graph state."""
from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from langchain_core.messages import BaseMessage


class InvState(TypedDict, total=False):
    messages: Annotated[list[BaseMessage], operator.add]
    session_id: str          # == case_id (the Agent Ledger join key)
    case_id: str
    customer_id: str | None
    case_type: str
    turns: int
    gather_reminded: bool
    # gate handling — set when a tool result requires human confirmation
    findings: dict[str, Any]
    investigation_complete: bool
