"""The governed tool surface the app publishes, one kit `ToolRegistry` for the UI and MCP (gate 3, CS-11).

`SURFACE` declares every tool an outside client may see: read tools (`ToolEffect.READ`), two advisory tools
(`ToolEffect.PROPOSE`, they draft and write nothing) and the one consequential tool, `apply_routing_change`
(governance.APPLY_ROUTING_CHANGE, the broker's write). The kit generates the UI and MCP descriptors from it, so
both surfaces carry one `registry_digest` (`SURFACE_DIGEST`). MCP serves only the non-consequential tools:
the routing write stays behind the app's approval broker, and no approve tool exists on any surface but the
app's own approval card.

The broker's own registry (governance.REGISTRY, one tool) is unchanged, so proposals already bound to
governance.REGISTRY_DIGEST keep dispatching.
"""

from __future__ import annotations

from typing import Any

from fins_coworker import Capability, ToolEffect, ToolRegistry, ToolSpec

from .governance import APPLY_ROUTING_CHANGE

# Every tool returns its result as JSON text plus an audit id the server logs with the caller's identity.
_OUTPUT: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["audit_id", "result"],
    "properties": {
        "audit_id": {"type": "string", "minLength": 1},
        "result": {"type": "string", "description": "The tool's result as JSON text."},
    },
}
_NONE: dict[str, Any] = {"type": "object", "additionalProperties": False, "properties": {}}
_PROPOSAL_ID: dict[str, Any] = {"type": "string", "pattern": "^prop-[0-9][0-9-]{0,31}$"}
_SEGMENT: dict[str, Any] = {"type": "string", "pattern": "^[A-Z0-9]{3,12}$"}


def _input(**props: dict[str, Any]) -> dict[str, Any]:
    if not props:
        return _NONE
    return {"type": "object", "additionalProperties": False, "required": sorted(props), "properties": props}


def _read(name: str, description: str, input_schema: dict[str, Any], capability: Capability = Capability.INVESTIGATE) -> ToolSpec:
    return ToolSpec(name=name, description=description, effect=ToolEffect.READ, input_schema=input_schema,
                    output_schema=_OUTPUT, identity_mode="obo", idempotent=True, required_capability=capability,
                    audit_fields=("audit_id",))


def _advise(name: str, description: str, input_schema: dict[str, Any]) -> ToolSpec:
    return ToolSpec(name=name, description=description, effect=ToolEffect.PROPOSE, input_schema=input_schema,
                    output_schema=_OUTPUT, identity_mode="obo", idempotent=True,
                    required_capability=Capability.INVESTIGATE, audit_fields=("audit_id",))


READ_TOOLS = (
    _read("list_feed", "The newest scored authorizations on the feed, with the decision and the source that made it.",
          _input(limit={"type": "integer", "minimum": 1, "maximum": 200})),
    _read("get_authorization", "One authorization: the request, every source's score, the decision and its reasons.",
          _input(authorization_id={"type": "integer", "minimum": 1})),
    _read("get_comparison", "False declines and fraud catch per segment and score source, last 15 days.", _NONE),
    _read("get_source_matrix", "Each source at 80% fraud catch per segment, from one T4 gate run: which source "
          "declines the fewest good customers.", _NONE),
    _read("get_segment_cases", "The T4 rows behind one segment ('cases like it').", _input(segment_code=_SEGMENT)),
    _read("get_routing", "The live routing: which source decides each segment, at which threshold and version.", _NONE),
    _read("list_proposals", "The portfolio agent's routing proposals with their status.", _NONE),
    _read("get_proposal_record", "One proposal's record: every read, model call, approval and write, by identity.",
          _input(proposal_id=_PROPOSAL_ID), Capability.AUDIT),
    _read("reconstruct_change", "Rebuild one approved routing change from its durable records: who proposed, "
          "who approved, the exact rows, the versions before and after.", _input(proposal_id=_PROPOSAL_ID),
          Capability.AUDIT),
    _read("get_gate_rows", "The latest unplanted T4 gate record and its matrix rows (fraud_ops.gate_run).", _NONE,
          Capability.AUDIT),
)

ADVISORY_TOOLS = (
    _advise("draft_proposal_note", "Draft a reviewer note on a proposal. Advisory: returns the draft, writes nothing.",
            _input(proposal_id=_PROPOSAL_ID, note={"type": "string", "minLength": 1, "maxLength": 2000})),
    _advise("request_approval", "Prepare an approval request for a pending proposal: the exact digest and where a "
            "person approves it in the app. Advisory: approves nothing, writes nothing.", _input(proposal_id=_PROPOSAL_ID)),
)

SURFACE = ToolRegistry([*READ_TOOLS, *ADVISORY_TOOLS, APPLY_ROUTING_CHANGE])
SURFACE_BUNDLE = SURFACE.generate_surfaces()
SURFACE_DIGEST = SURFACE_BUNDLE.registry_digest

# What MCP serves: the kit's own MCP descriptors, every tool but the consequential write.
MCP_TOOLS = tuple(t for t in SURFACE_BUNDLE.mcp_tools if t.governance.effect is not ToolEffect.CONSEQUENTIAL)
MCP_TOOL_NAMES = frozenset(t.name for t in MCP_TOOLS)
