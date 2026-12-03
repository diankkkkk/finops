"""Extract the beneficial owners an agent resolved into ``beneficial_owners`` rows.

The corporate lane resolves ownership by calling ``ownership_lookup`` for the registry's stated chain and
then ``resolve_ubo`` to walk it to natural persons (AMLR Arts. 22(2), 51-53). ``resolve_ubo`` is pure — it
returns the resolution and writes nothing — so at persist time the result is reconstructed from the tool
message it produced, exactly as :mod:`kyc.extract_screens` reconstructs the screens.

A chain that resolved to nobody (circular ownership, nominee shareholders) yields NO owner rows. That
absence is the hard blocker the decision reads (AMLR Arts. 51-68) — never a fabricated owner.

Pure and offline — no Spark, no I/O.
"""
from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


def _msg_attr(m: Any, name: str, default=None):
    if isinstance(m, dict):
        return m.get(name, default)
    return getattr(m, name, default)


def _is_tool_message(m: Any) -> bool:
    return _msg_attr(m, "type", None) == "tool" or m.__class__.__name__ == "ToolMessage"


def _short_name(raw: str) -> str:
    if not raw:
        return ""
    if "__" in raw:
        return raw.rsplit("__", 1)[-1]
    if "." in raw:
        return raw.rsplit(".", 1)[-1]
    return raw


def declared_ownership(messages: list[Any]) -> dict | None:
    """The ``<ownership>`` block the AGENT emitted, or ``None``.

    The corporate lane's declared-ownership picture, read from the review's own turns only. This block
    decides whether the customer is treated as a legal entity at all and what enters the beneficial-owner
    audit trail, so reading it from anywhere else would let the applicant declare their own owners into the
    record. Scans from the end so the closing block (emitted with the decision) supersedes an earlier one.
    """
    from kyc.agent import extract_ownership
    from kyc.core.required_evidence import agent_authored

    for m in reversed(agent_authored(messages)):
        content = _msg_attr(m, "content", None)
        if isinstance(content, str) and "<ownership>" in content:
            return extract_ownership(content)
    return None


def extract_resolved_ubos(messages: list[Any], *, legal_entity_customer_id: str) -> list[dict]:
    """The beneficial owners the agent resolved, as ``beneficial_owners`` row dicts.

    Reads the LAST ``resolve_ubo`` result in the transcript (a re-resolution supersedes an earlier one).
    Returns [] when the tool never ran, errored, or reported ``ubo_resolved=false`` — the row shape
    mirrors ``orchestration.batch_onboard`` field-for-field so the two paths are indistinguishable.
    """
    resolution = None
    for m in messages:
        if not _is_tool_message(m):
            continue
        if _short_name(str(_msg_attr(m, "name", "") or "")) != "resolve_ubo":
            continue
        content = _msg_attr(m, "content", "")
        if not isinstance(content, str) or not content.strip():
            continue
        try:
            parsed = json.loads(content)
        except (json.JSONDecodeError, ValueError):
            logger.warning("extract_resolved_ubos: resolve_ubo result for %s was not JSON — no owners "
                           "recorded (fail-closed)", legal_entity_customer_id)
            continue
        if isinstance(parsed, dict):
            resolution = parsed

    if not resolution or not resolution.get("ubo_resolved"):
        return []

    rows: list[dict] = []
    for i, u in enumerate(resolution.get("ubos") or []):
        if not isinstance(u, dict) or not str(u.get("name", "")).strip():
            continue
        basis = str(u.get("basis") or "")
        pct = u.get("effective_pct")
        rows.append({
            "beneficial_owner_id": f"BO-{legal_entity_customer_id}-{i}",
            "legal_entity_customer_id": legal_entity_customer_id,
            "full_name": str(u["name"]).strip(),
            "control_type": str(u.get("control_type") or "direct"),
            "ownership_percentage": (float(pct) if isinstance(pct, (int, float)) else None),
            "control_via_other_means": basis == "control",
            "is_senior_managing_official": basis == "smo_fallback",
            "relationship_source": "public_register",
        })
    return rows
