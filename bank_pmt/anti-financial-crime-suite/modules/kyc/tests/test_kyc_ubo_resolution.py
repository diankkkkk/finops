"""Unit tests for the pure UBO resolver — walking an ownership graph to the natural persons who own
or control a legal entity, across the AMLR Art. 52 (ownership) / AMLR Art. 53 (control) / AMLR Art. 22(2) (SMO
fallback) limbs. No Spark, no I/O.

Run: ``python3 -m pytest tests/test_kyc_ubo_resolution.py``.
"""
from __future__ import annotations

from decimal import Decimal as D

from kyc.core.ubo_resolution import OwnershipEdge as E, resolve_beneficial_ownership  # noqa: E402
# _entity_edges is the batch adapter that turns the stored ownership_graph (or the legal_representatives
# fallback) into resolver edges. It is pure (no Spark), so it is exercised here alongside the resolver —
# this is the seam a resolver-only test misses (a module-level import bug lives here, not in the resolver).
from kyc.orchestration.batch_onboard import _entity_edges  # noqa: E402

T25 = D("25.00")   # AMLR baseline threshold
T15 = D("15.00")   # tightened threshold for higher-risk categories


def _names(res):
    return {u.name for u in res.ubos}


# ── AMLR Art. 52 ownership limb ──────────────────────────────────────────────────────
def test_direct_owner_above_threshold_is_ubo():
    res = resolve_beneficial_ownership([E("P1", "Alice", "individual", "ENT", D("60"))], "ENT", threshold=T25)
    assert res.ubo_resolved is True
    assert res.resolution_basis == "ownership"
    assert _names(res) == {"Alice"}
    u = res.ubos[0]
    assert u.control_type == "direct" and u.effective_pct == D("60.00")


def test_indirect_stake_multiplied_down_the_chain():
    # Bob owns 50% of HoldCo, HoldCo owns 80% of ENT -> Bob's effective stake is 40% (>= 25).
    edges = [E("H", "HoldCo", "legal_entity", "ENT", D("80")), E("P2", "Bob", "individual", "H", D("50"))]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25)
    assert res.ubo_resolved is True
    assert _names(res) == {"Bob"}
    u = res.ubos[0]
    assert u.effective_pct == D("40.00") and u.control_type == "indirect"


def test_effective_stake_aggregated_across_multiple_paths():
    # Carol reaches ENT two ways: 30% of H1 (H1 owns 50% -> 15%) and 40% of H2 (H2 owns 50% -> 20%).
    # Neither path alone clears 25, but aggregated 35% does.
    edges = [
        E("H1", "Hold1", "legal_entity", "ENT", D("50")),
        E("H2", "Hold2", "legal_entity", "ENT", D("50")),
        E("P", "Carol", "individual", "H1", D("30")),
        E("P", "Carol", "individual", "H2", D("40")),
    ]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25)
    assert res.ubo_resolved is True
    assert res.ubos[0].effective_pct == D("35.00")


# ── threshold flip (KYC-006 configurability) ────────────────────────────────────
def test_threshold_flip_25_vs_15():
    # Carol 30% of HoldCo, HoldCo 60% of ENT -> 18% effective: below 25, at/above 15.
    edges = [E("H", "HoldCo", "legal_entity", "ENT", D("60")), E("P3", "Carol", "individual", "H", D("30"))]
    at15 = resolve_beneficial_ownership(edges, "ENT", threshold=T15)
    assert at15.ubo_resolved is True and at15.resolution_basis == "ownership" and _names(at15) == {"Carol"}
    # at 25 no natural person qualifies -> SMO fallback (a person on record), not "unresolved".
    at25 = resolve_beneficial_ownership(edges, "ENT", threshold=T25, smo_name="CFO Dan")
    assert at25.ubo_resolved is True and at25.resolution_basis == "smo_fallback"


# ── AMLR Art. 53 control limb ────────────────────────────────────────────────────────
def test_control_by_other_means_below_threshold_is_ubo():
    edges = [E("P4", "Eve", "individual", "ENT", D("5"), control_via_other_means=True)]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25)
    assert res.ubo_resolved is True and res.resolution_basis == "control"
    assert res.ubos[0].control_via_other_means is True


def test_ownership_and_control_together_report_mixed_basis():
    edges = [
        E("P5", "Fran", "individual", "ENT", D("40")),                                 # ownership
        E("P6", "Gil", "individual", "ENT", D("2"), control_via_other_means=True),     # control
    ]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25)
    assert res.ubo_resolved is True and res.resolution_basis == "mixed"
    assert _names(res) == {"Fran", "Gil"}


# ── AMLR Art. 22(2) senior-managing-official fallback ────────────────────────────────
def test_smo_fallback_when_no_owner_or_controller_qualifies():
    # A single sub-threshold owner, no control -> the chain reaches a person but none qualify -> SMO.
    edges = [E("P7", "Hank", "individual", "ENT", D("10"))]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25, smo_name="MD Iris")
    assert res.ubo_resolved is True and res.resolution_basis == "smo_fallback"
    assert res.ubos[0].is_senior_managing_official is True and _names(res) == {"MD Iris"}


def test_smo_due_but_none_on_record_is_unresolved_not_fabricated():
    edges = [E("P8", "Jo", "individual", "ENT", D("10"))]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25, smo_name=None)
    assert res.ubo_resolved is False
    assert "senior managing official" in res.unresolved_reason


# ── genuinely opaque structures — hard blocker (fail-loud, never a silent pass) ──
def test_circular_ownership_is_unresolved():
    edges = [
        E("A", "ACo", "legal_entity", "ENT", D("100")),
        E("ENT", "EntCo", "legal_entity", "A", D("100")),   # cycle back to the entity
    ]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25)
    assert res.ubo_resolved is False and "circular" in res.unresolved_reason


def test_nominee_terminal_is_unresolved():
    edges = [E("N", "NomineeCo", "legal_entity", "ENT", D("100"), is_nominee=True)]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25)
    assert res.ubo_resolved is False and "nominee" in res.unresolved_reason


def test_no_edges_is_unresolved():
    res = resolve_beneficial_ownership([], "ENT", threshold=T25)
    assert res.ubo_resolved is False


# ── threshold boundary (the >= edge) ────────────────────────────────────────────
def test_exactly_at_threshold_is_ubo():
    # 25.00 exactly must qualify — the limb is "at or above" (>=), not "above".
    res = resolve_beneficial_ownership([E("P", "Exact", "individual", "ENT", D("25"))], "ENT", threshold=T25)
    assert res.ubo_resolved is True and res.ubos[0].effective_pct == D("25.00")


def test_just_below_threshold_is_not_ownership_ubo():
    # 24.99 must NOT qualify by ownership (and with no control/SMO → unresolved).
    res = resolve_beneficial_ownership([E("P", "JustUnder", "individual", "ENT", D("24.99"))],
                                       "ENT", threshold=T25)
    assert res.ubo_resolved is False


def test_indirect_lands_exactly_on_threshold():
    # 50% of HoldCo, HoldCo owns 50% of ENT -> exactly 25.00 after multiply-down: a UBO.
    edges = [E("H", "HoldCo", "legal_entity", "ENT", D("50")), E("P", "OnTheLine", "individual", "H", D("50"))]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25)
    assert res.ubo_resolved is True and res.ubos[0].effective_pct == D("25.00")


# ── deep chain (multiply-down proven beyond 2 layers) ───────────────────────────
def test_four_layer_chain_multiplies_down():
    # 90% -> 80% -> 70% -> person 60%  = 0.9*0.8*0.7*0.6 = 0.3024 -> 30.24% (> 25).
    edges = [
        E("L1", "L1 BV", "legal_entity", "ENT", D("90")),
        E("L2", "L2 BV", "legal_entity", "L1", D("80")),
        E("L3", "L3 BV", "legal_entity", "L2", D("70")),
        E("P", "DeepOwner", "individual", "L3", D("60")),
    ]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25)
    assert res.ubo_resolved is True and res.ubos[0].effective_pct == D("30.24")
    assert res.ubos[0].control_type == "indirect"


# ── diamond: same person via two intermediates, each path sub-threshold, sum clears ─
def test_diamond_two_intermediates_aggregate_over_threshold():
    # Person owns 40% of each of two holdcos; each holdco owns 40% of ENT.
    # Per path 0.4*0.4 = 16% (< 25); aggregated 32% (>= 25) — the multi-path AND multi-layer case.
    edges = [
        E("HA", "HoldA", "legal_entity", "ENT", D("40")),
        E("HB", "HoldB", "legal_entity", "ENT", D("40")),
        E("P", "Diamond", "individual", "HA", D("40")),
        E("P", "Diamond", "individual", "HB", D("40")),
    ]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25)
    assert res.ubo_resolved is True and res.ubos[0].effective_pct == D("32.00")


# ── nominee that has a disclosed principal behind it — walk THROUGH, don't block ──
def test_nominee_with_principal_behind_resolves_through():
    # NomineeCo is flagged is_nominee but has an owner (the real principal) -> not a terminal;
    # the walk continues through it to the natural person, who is the UBO.
    edges = [
        E("N", "NomineeCo", "legal_entity", "ENT", D("100"), is_nominee=True),
        E("P", "RealPrincipal", "individual", "N", D("100")),
    ]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25)
    assert res.ubo_resolved is True and _names(res) == {"RealPrincipal"}


# ── precedence: a resolvable owner wins even if another branch is circular ───────
def test_resolvable_owner_wins_over_cycle_on_other_branch():
    # One branch: a clean 60% direct owner. Another branch: a circular holding loop.
    # A qualifying UBO exists, so resolution succeeds — the cycle does not block it.
    edges = [
        E("P", "CleanOwner", "individual", "ENT", D("60")),
        E("C1", "LoopCo", "legal_entity", "ENT", D("40")),
        E("ENT", "self", "legal_entity", "C1", D("100")),
    ]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25)
    assert res.ubo_resolved is True and "CleanOwner" in _names(res)


# ── multiple owners each over threshold — all returned, single basis ─────────────
def test_two_owners_both_over_threshold():
    edges = [E("P1", "Ann", "individual", "ENT", D("50")), E("P2", "Ben", "individual", "ENT", D("50"))]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25)
    assert res.ubo_resolved is True and _names(res) == {"Ann", "Ben"}
    assert res.resolution_basis == "ownership"


# ── undisclosed stake (pct=None) contributes 0, is not a UBO on its own ──────────
def test_none_pct_individual_no_control_is_not_ubo():
    # A named individual owner with an undisclosed stake and no control → 0% effective, no limb met.
    res = resolve_beneficial_ownership([E("P", "Unknown", "individual", "ENT", None)],
                                       "ENT", threshold=T25, smo_name="MD OnRecord")
    # resolves to a person (0%) but none qualify → SMO fallback, never a 0% "owner".
    assert res.ubo_resolved is True and res.resolution_basis == "smo_fallback"


def test_none_pct_midchain_zeroes_that_path():
    # An undisclosed stake mid-chain zeroes the effective ownership flowing down it.
    edges = [E("H", "HoldCo", "legal_entity", "ENT", None), E("P", "Behind", "individual", "H", D("100"))]
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25, smo_name="MD OnRecord")
    # Behind's effective stake is 0% → not an ownership UBO → SMO fallback.
    assert res.ubo_resolved is True and res.resolution_basis == "smo_fallback"


# ── _entity_edges adapter — the graph→edges seam the batch feeds the resolver ────
def test_entity_edges_parses_json_graph_and_resolves():
    import json
    graph = json.dumps([
        {"owner_ref": "H", "owner_name": "Kestrel", "owner_type": "legal_entity", "owns_ref": "ENT", "pct": 80},
        {"owner_ref": "P", "owner_name": "Willem", "owner_type": "individual", "owns_ref": "H", "pct": 50},
    ])
    edges = _entity_edges("ENT", "Meridian BV", graph, ["Director X"])
    assert len(edges) == 2
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25, smo_name="Director X")
    assert res.ubo_resolved is True and res.ubos[0].effective_pct == D("40.00")


def test_entity_edges_accepts_already_parsed_graph():
    # a VARIANT read back can arrive as a Python list, not a JSON string — must not re-parse.
    graph = [{"owner_ref": "P", "owner_name": "Direct", "owner_type": "individual", "owns_ref": "ENT", "pct": 60}]
    edges = _entity_edges("ENT", "BV", graph, [])
    assert len(edges) == 1 and edges[0].owner_name == "Direct"


def test_entity_edges_decodes_double_encoded_variant_string():
    import json
    # A VARIANT that stored a JSON STRING, read via to_json, arrives double-encoded: json.loads once
    # yields a STRING (the inner array as text), not a list. The reader must decode until it is a list.
    inner = json.dumps([{"owner_ref": "P", "owner_name": "Deep", "owner_type": "individual",
                         "owns_ref": "ENT", "pct": 30}])
    double = json.dumps(inner)   # to_json of a VARIANT-string wraps the JSON string again
    edges = _entity_edges("ENT", "BV", double, [])
    assert len(edges) == 1 and edges[0].owner_name == "Deep" and edges[0].pct == D("30")


def test_entity_edges_falls_back_to_representatives_as_control():
    # no graph on record → the named representatives are direct owners on the control limb.
    edges = _entity_edges("ENT", "Simple BV", None, ["Rep One", "Rep Two"])
    assert [e.owner_name for e in edges] == ["Rep One", "Rep Two"]
    assert all(e.control_via_other_means for e in edges)
    res = resolve_beneficial_ownership(edges, "ENT", threshold=T25)
    assert res.ubo_resolved is True and res.resolution_basis == "control"


# ── the round trip through ownership_structures ───────────────────────────────────────
# Production does NOT hand resolver edges straight to the resolver: the batch writes them to
# gold.ownership_structures, and the agent reads them back through the ownership_lookup UC function
# before calling resolve_ubo. Passing objects from producer to consumer in one process therefore tests a
# path nothing takes — every fact the resolver needs has to survive being stored as a ROW and read back
# under the REGISTRY's column names. These tests stand in for that hop.

def _as_stored_rows(edges, entity_customer_id, legal_name):
    """The edges as ``ownership_structures`` holds them, keyed as ``ownership_lookup`` returns them.

    Mirrors the projection in ``_registry_pass`` and the SELECT in the ownership_lookup function, so a
    column either of them drops shows up here as a missing fact rather than as a passing test.
    """
    return [{"resolution_id": "res-1",
             "chain_depth": 1 if e.owns_ref == entity_customer_id else 2,
             "parent_party_name": e.owner_name, "parent_party_type": e.owner_type,
             "child_party_name": (legal_name if e.owns_ref == entity_customer_id else e.owns_ref),
             "child_party_type": "legal_entity",
             "ownership_percentage": (float(e.pct) if e.pct is not None else None),
             "control_via_other_means": bool(e.control_via_other_means),
             "is_nominee": bool(e.is_nominee)}
            for e in edges]


def _resolve_via_tool(rows):
    import json as _json

    from kyc.agent.tools import resolve_ubo
    return resolve_ubo.invoke({"ownership_chain": _json.dumps(rows)})


def test_control_limb_survives_the_ownership_structures_round_trip():
    # The rep fallback qualifies people by CONTROL with no stake, so the control flag is the only thing
    # making them beneficial owners. Stored without it, the chain reads back as a nil stake and no
    # control — nobody qualifies, and every entity of this (most common) shape reports unresolved.
    edges = _entity_edges("CUST-1", "Simple BV", None, ["Rep One"])
    res = _resolve_via_tool(_as_stored_rows(edges, "CUST-1", "Simple BV"))
    assert res["ubo_resolved"] is True
    assert res["identified_ubos"] == ["Rep One"]
    assert res["resolution_basis"] == "control"


def test_ownership_limb_survives_the_ownership_structures_round_trip():
    graph = [{"owner_ref": "P", "owner_name": "Margriet de Vries", "owner_type": "individual",
              "owns_ref": "CUST-2", "pct": 55}]
    edges = _entity_edges("CUST-2", "Aldermere BV", graph, [])
    res = _resolve_via_tool(_as_stored_rows(edges, "CUST-2", "Aldermere BV"))
    assert res["ubo_resolved"] is True
    assert res["identified_ubos"] == ["Margriet de Vries"]
    assert res["resolution_basis"] == "ownership"


def test_nominee_still_blocks_after_the_round_trip():
    # A nominee holding for an undisclosed principal is a HARD blocker. Stored without its flag it looks
    # like a genuine 100% corporate owner with nothing behind it, which is a different (weaker) finding.
    graph = [{"owner_ref": "N", "owner_name": "Nominee Trust", "owner_type": "legal_entity",
              "owns_ref": "CUST-3", "pct": 100, "is_nominee": True}]
    edges = _entity_edges("CUST-3", "Opaque BV", graph, [])
    res = _resolve_via_tool(_as_stored_rows(edges, "CUST-3", "Opaque BV"))
    assert res["ubo_resolved"] is False
    assert "nominee" in res["unresolved_reason"]


def test_a_chain_with_unnameable_parties_reports_unreadable_not_concealed():
    # A row whose owning party has no name must not be walked as an anonymous node: every such node
    # collapses onto every other, the walk revisits one, and the resolver reports CIRCULAR ownership —
    # a specific finding about a structure, invented from a data defect. Unreadable must say unreadable.
    res = _resolve_via_tool([{"parent_party_name": "", "parent_party_type": "individual",
                              "child_party_name": "X BV", "ownership_percentage": 10}])
    assert res["ubo_resolved"] is False
    assert "unreadable" in res["unresolved_reason"]
    assert "circular" not in res["unresolved_reason"]


def test_a_genuine_cycle_is_still_reported_as_circular():
    rows = [{"parent_party_name": "A BV", "parent_party_type": "legal_entity",
             "child_party_name": "B BV", "ownership_percentage": 100},
            {"parent_party_name": "B BV", "parent_party_type": "legal_entity",
             "child_party_name": "A BV", "ownership_percentage": 100}]
    res = _resolve_via_tool(rows)
    assert res["ubo_resolved"] is False
    assert "circular" in res["unresolved_reason"]


def test_resolver_native_field_names_still_resolve():
    # The resolver's own spelling stays valid: a caller holding edges (a test, a future in-process path)
    # must not have to rename them to the registry's columns to be understood.
    res = _resolve_via_tool([{"owner_name": "Alice", "owner_type": "individual",
                              "owns_name": "ENT", "ownership_percentage": 60}])
    assert res["ubo_resolved"] is True and res["identified_ubos"] == ["Alice"]


if __name__ == "__main__":
    import sys
    import pytest
    sys.exit(pytest.main([__file__, "-q"]))
