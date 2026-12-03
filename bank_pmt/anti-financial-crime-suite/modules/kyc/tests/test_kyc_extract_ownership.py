"""Ownership-extraction tests — reconstructing beneficial_owners rows from a review's tool results.

``resolve_ubo`` is pure: it walks the registry chain to natural persons and RETURNS the resolution,
writing nothing. So at persist time the owners are rebuilt from the tool message it produced, the same way
:mod:`kyc.extract_screens` rebuilds the screens. These lock: the row shape (so a batch-reviewed entity is
indistinguishable from a live-onboarded one), the ownership/control/SMO basis mapping, "a re-resolution
supersedes an earlier one", and — critically — that an UNRESOLVED chain writes nothing rather than a
fabricated owner (the AMLR Arts. 51-68 hard blocker).
"""
from __future__ import annotations

import json

from kyc.extract_ownership import extract_resolved_ubos


class _ToolMsg:
    type = "tool"

    def __init__(self, name: str, content: str):
        self.name = name
        self.content = content


class _AIMsg:
    type = "ai"

    def __init__(self, content=""):
        self.content = content


def _resolution(**over) -> str:
    return json.dumps({"ubo_resolved": True, "resolution_basis": "ownership",
                       "identified_ubos": ["Anna Bakker"],
                       "ubos": [{"name": "Anna Bakker", "basis": "ownership", "effective_pct": 60.0,
                                 "control_type": "direct"}],
                       "unresolved_reason": None, **over})


def test_resolved_owners_become_rows_in_the_batch_shape():
    [row] = extract_resolved_ubos([_ToolMsg("resolve_ubo", _resolution())],
                                  legal_entity_customer_id="CUST-1")
    assert row["beneficial_owner_id"] == "BO-CUST-1-0"
    assert row["legal_entity_customer_id"] == "CUST-1"
    assert row["full_name"] == "Anna Bakker"
    assert row["control_type"] == "direct"
    assert row["ownership_percentage"] == 60.0
    assert row["control_via_other_means"] is False
    assert row["is_senior_managing_official"] is False
    assert row["relationship_source"] == "public_register"


def test_the_qualifying_basis_is_carried_onto_the_row():
    """An auditor must see HOW ownership was established — a control-limb or senior-managing-official
    resolution is not the same evidence as a direct shareholding."""
    control = _resolution(ubos=[{"name": "C D", "basis": "control", "effective_pct": None,
                                 "control_type": "indirect"}])
    [row] = extract_resolved_ubos([_ToolMsg("resolve_ubo", control)],
                                  legal_entity_customer_id="CUST-2")
    assert row["control_via_other_means"] is True and row["is_senior_managing_official"] is False
    assert row["ownership_percentage"] is None

    smo = _resolution(ubos=[{"name": "E F", "basis": "smo_fallback", "effective_pct": None,
                             "control_type": "direct"}])
    [row] = extract_resolved_ubos([_ToolMsg("resolve_ubo", smo)], legal_entity_customer_id="CUST-3")
    assert row["is_senior_managing_official"] is True and row["control_via_other_means"] is False


def test_an_unresolved_chain_writes_no_owner():
    """Circular ownership or nominee shareholders mean no natural person was reached. That absence IS the
    hard blocker the decision reads — inventing an owner would hide it."""
    unresolved = json.dumps({"ubo_resolved": False, "identified_ubos": [], "ubos": [],
                             "unresolved_reason": "circular ownership"})
    assert extract_resolved_ubos([_ToolMsg("resolve_ubo", unresolved)],
                                 legal_entity_customer_id="CUST-4") == []


def test_a_review_that_never_resolved_ownership_writes_nothing():
    assert extract_resolved_ubos([_AIMsg("no entity to resolve")],
                                 legal_entity_customer_id="CUST-5") == []


def test_a_re_resolution_supersedes_the_earlier_one():
    """The agent may look again after finding more of the chain; the LAST resolution is the one that holds."""
    first = _resolution(ubos=[{"name": "Stale Owner", "basis": "ownership", "effective_pct": 30.0,
                              "control_type": "direct"}])
    second = _resolution(ubos=[{"name": "Real Owner", "basis": "ownership", "effective_pct": 55.0,
                                "control_type": "direct"}])
    rows = extract_resolved_ubos(
        [_ToolMsg("resolve_ubo", first), _AIMsg("looking deeper"), _ToolMsg("resolve_ubo", second)],
        legal_entity_customer_id="CUST-6")
    assert [r["full_name"] for r in rows] == ["Real Owner"]


def test_an_unparseable_result_writes_nothing():
    """Fail closed: a malformed resolution is not evidence of ownership."""
    assert extract_resolved_ubos([_ToolMsg("resolve_ubo", "not json at all")],
                                 legal_entity_customer_id="CUST-7") == []


def test_a_uc_prefixed_tool_name_is_still_recognised():
    """The UC toolkit prefixes a function's name with its catalog and schema; the local resolve_ubo is not
    prefixed, but the matcher must not depend on that."""
    [row] = extract_resolved_ubos([_ToolMsg("afc__gold__resolve_ubo", _resolution())],
                                  legal_entity_customer_id="CUST-8")
    assert row["full_name"] == "Anna Bakker"


def test_a_nameless_owner_is_skipped_not_written_blank():
    blank = _resolution(ubos=[{"name": "  ", "basis": "ownership"},
                              {"name": "Real One", "basis": "ownership"}])
    rows = extract_resolved_ubos([_ToolMsg("resolve_ubo", blank)],
                                 legal_entity_customer_id="CUST-9")
    assert [r["full_name"] for r in rows] == ["Real One"]
