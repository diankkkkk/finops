"""Live-persist tests — the SQL-warehouse write path for a conversational decision.

The app has no Spark, so a live <decision> is written to the governed gold tables via bound-parameter
SQL. These verify the fail-loud contract (invalid decision / missing evidence / bad enum refuses to
write) and that EVERY caller-supplied value is passed as a BOUND parameter, never string-interpolated
into the SQL text (the injection class a review flagged). No warehouse: we capture the calls the
persist layer would make against a fake run_query.
"""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

import kyc.persist_live as lp


class _Capture:
    """Stand-in for agent_framework.sql.run_query — records (statement, parameters) per call."""

    def __init__(self):
        self.calls = []

    def __call__(self, statement, *, warehouse_id, parameters=None, workspace_client=None,
                 wait_timeout="30s"):
        self.calls.append((statement, parameters or []))
        return []


@pytest.fixture
def cap(monkeypatch):
    c = _Capture()
    monkeypatch.setattr("agent_framework.sql.run_query", c)
    return c


def _decision(**over):
    d = {"recommendation": "escalate", "confidence_score": 0.4, "risk_rating": "high",
         "evidence_summary": "wealth case routed to advisor"}
    d.update(over)
    return d


def _cdd_type_written(cap) -> str:
    """The cdd_type parameter the cdd_records INSERT carried."""
    for stmt, params in cap.calls:
        if "cdd_records" in stmt:
            return next(p["value"] for p in params if p["name"] == "cdd_type")
    raise AssertionError("no cdd_records INSERT was issued")


_GOOD_NL_PASSPORT = {
    "status": "parsed", "extraction_quality": "good",
    # a real ICAO 9303 zone: the issuing state sits at a fixed offset, which is what the gate confirms the
    # scored country against
    "fields": ("NETHERLANDS\nPASSPORT\n"
               "P<NLDBERGER<<THOMAS<<<<<<<<<<<<<<<<<<<<<<<\n"
               "NLC9930012<NLD820217<M320216<<<<<<<<<<<<<<<<<<"),
}


def _tool(name, payload):
    """A tool result as the graph records it — what the gate reads the conversation's evidence from."""
    import json
    from langchain_core.messages import ToolMessage
    return ToolMessage(content=json.dumps(payload), name=name, tool_call_id="1")


def _called(name, args):
    """The agent's own turn recording what it CALLED a tool with — where a check's subject appears.

    A result says what a check answered; only the call says who it answered about. The gate reads both, so a
    fixture supplying results alone describes checks with no established subject."""
    from langchain_core.messages import AIMessage
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": "1"}])


# The name as the document's machine-readable zone states it, so a fixture's screens are performed on the
# customer the passport describes.
_MRZ_NAME = "BERGER THOMAS"


# A screening function returns the UC envelope with a CSV body; a header alone means it found nothing. The
# battery is judged by what each screen ESTABLISHED, so a fixture carrying a shape no function emits
# establishes nothing — and a test built on one asserts about a case that cannot occur.
_SCREEN_HEADERS = {
    "sanctions_check": "matched_entry_id,designated_name,list_source,list_version,match_type,exact_active",
    "pep_screening": "matched_entry_id,entry_name,public_function,jurisdiction,pep_status,entry_type",
    "news_search": "matched_entry_id,subject_name,headline,publisher,published_date,risk_category",
    "check_fraud": "matched_entry_id,entry_name,entry_type,watch_reason",
    "check_sanctioned_country": ("matched_entry_id,country_code,risk_level,eu_high_risk_listed,"
                                 "on_fatf_grey_list,on_fatf_black_list"),
}


def _clean_screen(tool: str) -> dict:
    """The body a screening function returns when it found nothing."""
    return {"format": "CSV", "value": _SCREEN_HEADERS[tool], "truncated": False}


def _examined(tier="low", *, address=True, wealth=None, ubo=None, screened_name=_MRZ_NAME,
              screened_country="NL", scored_segment="retail_sme", scored_owners=None):
    """A conversation in which the agent ran the whole journey: identity, address, the battery, risk.

    Each check records the subject it was performed on, so the baseline is a customer whose checks were run
    on the customer their own document describes. ``screened_name`` / ``screened_country`` /
    ``scored_owners`` let a test describe a check performed on somebody, somewhere, or some structure other
    than the one on file.
    """
    good = {"status": "parsed", "extraction_quality": "good"}
    msgs = [_tool("parse_id_document", good)]
    if address:
        msgs.append(_tool("extract_proof_of_address", good))
    for t in ("sanctions_check", "pep_screening", "news_search", "check_fraud"):
        msgs.append(_called(f"cat__gold__{t}", {"search_name": screened_name}))
        msgs.append(_tool(f"cat__gold__{t}", _clean_screen(t)))
    msgs.append(_called("cat__gold__check_sanctioned_country", {"search_country": screened_country}))
    msgs.append(_tool("cat__gold__check_sanctioned_country", _clean_screen("check_sanctioned_country")))
    _score_args = {"country_code": screened_country, "segment": scored_segment}
    if scored_owners is not None:
        _score_args["beneficial_owner_count"] = scored_owners
    msgs.append(_called("score_risk", _score_args))
    msgs.append(_tool("score_risk", {"risk_band": tier}))
    if wealth is not None:
        msgs.append(_tool("assess_wealth_narrative_depth", {"sufficient": wealth}))
    if ubo is not None:
        msgs += [_tool("cat__gold__lookup_registry", {"found": True}),
                 _tool("resolve_ubo", {"ubo_resolved": ubo})]
    return msgs


def _persist(cap, decision, screens=None, messages=None, segment="retail_sme",
             customer_type="individual"):
    lp.persist_live_decision(catalog="c", warehouse_id="w", customer_id="KYC-1",
                             segment=segment, decision=decision, screens=screens,
                             messages=messages, customer_type=customer_type)
    return cap


def _written(cap, name) -> str:
    for stmt, params in cap.calls:
        if "cdd_records" in stmt:
            return next(p["value"] for p in params if p["name"] == name)
    raise AssertionError("no cdd_records INSERT was issued")


def test_cdd_type_follows_the_tier_on_an_examined_file(cap):
    for tier, expected in (("low", "sdd"), ("medium", "cdd"), ("substantial", "edd"), ("high", "edd")):
        cap.calls.clear()
        _persist(cap, _decision(recommendation="escalate", risk_rating=tier),
                 messages=_examined(tier))
        assert _cdd_type_written(cap) == expected


def test_an_unscored_tier_gets_the_deepest_diligence(cap):
    # fail-closed: the gate reads the tier from the agent's own score_risk result, and its absence is EDD
    _persist(cap, _decision(risk_rating="not-a-tier"), messages=_examined("unknown"))
    assert _cdd_type_written(cap) == "edd"


def test_a_conversation_with_no_evidence_never_straight_throughs(cap):
    """The gate reads what the tools established. Nothing to read means every requirement is unmet — the
    correct reading of "we cannot see what was done", never a pass."""
    _persist(cap, _decision(recommendation="onboard", risk_rating="low",
                            evidence_summary="looked fine"), messages=[])
    assert _written(cap, "rec") == "review"
    assert _written(cap, "blocked") == "true"
    assert _cdd_type_written(cap) == "edd"


def test_an_unexamined_file_carries_the_unchecked_deduction(cap):
    """Confidence measures what the evidence establishes, and a conversation with nothing in it did not
    establish that the sufficiency check ran — so the unchecked deduction applies on top of the missing
    identity and tier. Without it the figure lands at 0.350, which reads as a merely thin file rather
    than an unexamined one."""
    _persist(cap, _decision(recommendation="onboard", risk_rating="low",
                            evidence_summary="looked fine"), messages=[])
    assert float(_written(cap, "conf")) == 0.050
    cap.calls.clear()
    _persist(cap, _decision(recommendation="onboard", risk_rating="low", evidence_summary="clean"),
             messages=_examined("low"))
    assert float(_written(cap, "conf")) == 1.000     # fully evidenced, screened clean


def test_a_sanctions_hit_floors_the_depth_at_enhanced_even_when_the_tier_says_low(cap):
    """A confirmed designation dilutes to 'low' in the Risk Engine's weighted composite when nothing else
    about the party is unusual, so reading the tier alone records a sanctioned walk-in at SIMPLE due
    diligence — an unauditable contradiction (AMLR Arts. 34-41 sets its own floor)."""
    _persist(cap, _decision(recommendation="reject", risk_rating="low",
                            evidence_summary="confirmed designation"),
             screens=[{"list_type": "sanctions", "match_status": "hit", "match_score": 1.0}],
             messages=_examined("low"))
    assert _cdd_type_written(cap) == "edd"


def test_a_pep_hit_also_floors_the_depth(cap):
    _persist(cap, _decision(risk_rating="low"),
             screens=[{"list_type": "pep", "match_status": "hit"}], messages=_examined("low"))
    assert _cdd_type_written(cap) == "edd"


def test_a_clean_screen_leaves_the_tier_depth_alone(cap):
    # the floor only ever deepens: a no_match screen, and a hit on a non-EDD list, keep the tier's depth
    _persist(cap, _decision(risk_rating="low"),
             screens=[{"list_type": "sanctions", "match_status": "no_match"},
                      {"list_type": "country", "match_status": "hit"}], messages=_examined("low"))
    assert _cdd_type_written(cap) == "sdd"


def test_the_live_path_applies_the_same_gate_as_the_headless_ones(cap):
    """One rule, not two. A second copy is how the paths drift apart — which is how a sanctioned walk-in
    came to be labelled simple due diligence."""
    src = Path(lp.__file__).read_text()
    assert "apply_gate(" in src, "persist_live must apply the gate"
    assert "resolve_verdict(" in src, "persist_live must let the gate decide whether the agent's call stands"
    assert "_VERDICT_BY_RECOMMENDATION" not in src, "persist_live still maps the agent's call to a verdict"
    assert "CDD_TYPE_BY_TIER" not in src, "persist_live must not map tier → depth locally"


def test_a_re_review_clear_is_recorded_as_review(cap, monkeypatch):
    """A pass a reviewer asked for (cdd_trigger_type='manual') cannot clear the case by itself.

    The gate is forced to a clear here, so the test isolates ONE thing: whether the trigger type turns that
    clear into a review. On an 'onboarding' pass the clear stands (straight-through preserved); on a 'manual'
    pass — one a reviewer sent back — it becomes 'review' and returns to the person, because the reviewer's
    free-text request cannot be machine-checked and a passing gate does not prove the doubt was answered.
    """
    from kyc.core.schemas import GateResult

    # Force the gate to a clean pass, so the ONLY variable left is the trigger type.
    clearing_gate = GateResult(result="pass", cdd_type="sdd", confidence=Decimal("1.000"),
                               block_kind=None, routed_to=None, block_reasons=[], pass_basis="clean file")
    monkeypatch.setattr(lp, "_gate_live", lambda **kw: clearing_gate)

    cap.calls.clear()
    lp.persist_live_decision(catalog="c", warehouse_id="w", customer_id="KYC-1",
                             segment="retail_sme", decision=_decision(recommendation="onboard"),
                             messages=_examined("low"), customer_type="individual",
                             cdd_trigger_type="onboarding")
    assert _written(cap, "rec") == "clear", "a FIRST pass on a clean file must clear (STP preserved)"

    cap.calls.clear()
    lp.persist_live_decision(catalog="c", warehouse_id="w", customer_id="KYC-1",
                             segment="retail_sme", decision=_decision(recommendation="onboard"),
                             messages=_examined("low"), customer_type="individual",
                             cdd_trigger_type="manual")
    assert _written(cap, "rec") == "review", (
        "a re-review cleared the case on its own — the reviewer's request was never confirmed as met")


def test_invalid_decision_refuses(cap):
    with pytest.raises(ValueError):
        lp.persist_live_decision(catalog="c", warehouse_id="w", customer_id="CUST-1",
                                 segment="retail_sme", decision=_decision(recommendation="maybe"))
    assert cap.calls == []                      # nothing written


def test_adverse_decision_needs_evidence(cap):
    with pytest.raises(ValueError):
        lp.persist_live_decision(catalog="c", warehouse_id="w", customer_id="CUST-1",
                                 segment="wealth", decision=_decision(evidence_summary=""))
    assert cap.calls == []


def test_missing_customer_id_refuses(cap):
    with pytest.raises(ValueError):
        lp.persist_live_decision(catalog="c", warehouse_id="w", customer_id="",
                                 segment="retail_sme", decision=_decision())
    assert cap.calls == []


def test_bad_catalog_identifier_refuses(cap):
    with pytest.raises(ValueError):
        lp.persist_live_decision(catalog="c; DROP TABLE x", warehouse_id="w", customer_id="CUST-1",
                                 segment="retail_sme", decision=_decision())


def test_values_are_bound_not_interpolated(cap):
    # a customer_id containing SQL metacharacters must appear ONLY as a bound parameter value,
    # never inside the statement text.
    nasty = "CUST-1'; DROP TABLE gold.cdd_records; --"
    out = lp.persist_live_decision(
        catalog="afc_suite_dev_x", warehouse_id="w", customer_id=nasty, segment="retail_sme",
        decision=_decision(recommendation="onboard", risk_rating="low", evidence_summary="clean"),
        screens=[{"list_type": "sanctions", "match_status": "hit",
                  "matched_entry_id": "S-1", "match_score": 0.5}])
    assert out["screens_written"] == 1
    # EVERY statement this write issues must keep the id out of its text
    for stmt, _params in cap.calls:
        assert nasty not in stmt, f"the id reached the SQL text of: {stmt[:80]}"
    cdd = next(p for stmt, ps in cap.calls if "cdd_records" in stmt for p in ps if p["value"] == nasty)
    assert cdd                                          # present, but only as a bound value
    # the screen row is a separate call, also parameterized (list_type bound, not inline)
    screens_call = next(ps for stmt, ps in cap.calls if "screening_checks" in stmt)
    assert any(p["value"] == "sanctions" for p in screens_call)


def test_bad_screen_enum_refuses(cap):
    with pytest.raises(ValueError):
        lp.persist_live_decision(
            catalog="c", warehouse_id="w", customer_id="CUST-1", segment="retail_sme",
            decision=_decision(recommendation="onboard", risk_rating="low", evidence_summary="ok"),
            screens=[{"list_type": "not_a_list", "match_status": "hit"}])


def test_decision_writes_a_profile(cap):
    # a decided customer must get a customer_profiles row (verify.py decided_without_profile).
    out = lp.persist_live_decision(
        catalog="c", warehouse_id="w", customer_id="KYC-1", segment="retail_sme",
        decision=_decision(recommendation="onboard", risk_rating="low", evidence_summary="clean"))
    assert out["profile_written"] is True
    prof = [c for c in cap.calls if "customer_profiles" in c[0]]
    assert len(prof) == 1
    stmt, params = prof[0]
    vals = {p["name"]: p["value"] for p in params}
    assert vals["cid"] == "KYC-1"
    assert vals["purpose"] == "Everyday banking and business payments"
    assert vals["sof"] == "Salary / business income"
    assert "KYC-1" not in stmt                    # bound, never interpolated


def test_profile_purpose_by_segment(cap):
    lp.write_profile_live(catalog="c", warehouse_id="w", customer_id="KYC-2", segment="wealth")
    _, params = cap.calls[0]
    vals = {p["name"]: p["value"] for p in params}
    assert vals["purpose"] == "Wealth management and private banking"
    assert vals["sof"].startswith("Accumulated wealth")


def test_profile_missing_customer_id_refuses(cap):
    with pytest.raises(ValueError):
        lp.write_profile_live(catalog="c", warehouse_id="w", customer_id="", segment="retail_sme")
    assert cap.calls == []


# ── beneficial owners the corporate declared (AMLR Arts. 51-68) ──────────────────────
def test_beneficial_owners_written_per_owner(cap):
    n = lp.write_beneficial_owners_live(
        catalog="afc_x", warehouse_id="w", legal_entity_customer_id="KYC-CO",
        owners=[{"full_name": "Thomas Berger", "ownership_percentage": 60, "control_type": "direct",
                 "nationality": "Dutch"},
                {"full_name": "Sofia Klein", "ownership_percentage": 40, "control_type": "direct",
                 "nationality": "Dutch"}])
    assert n == 2
    bo = [c for c in cap.calls if "beneficial_owners" in c[0]]
    edges = [c for c in cap.calls if "ownership_structures" in c[0]]
    inserts = [c for c in bo if "INSERT" in c[0]]
    assert len(inserts) == 2 and len(edges) == 2   # one BO row + one edge per owner
    # names bound, never interpolated
    stmt, params = inserts[0]
    assert "Thomas Berger" not in stmt
    assert any(p["value"] == "Thomas Berger" for p in params)


def test_beneficial_owners_closes_the_previous_versions_after_writing_the_new_ones(cap):
    """The table is effective-dated and every reader takes ``effective_to IS NULL`` as the ownership picture
    NOW, so exactly one generation must be current once the write is done — and appending without closing left
    a re-reviewed file showing each owner twice, with nothing to tell a duplicate from a genuine second holding.

    The close is LAST because these are separate statements with no transaction around them, so the ordering
    decides how a half-finished write reads. Closing first and failing midway leaves a company with no current
    owners at all, which reads exactly like a resolved clean file. Writing first leaves the old picture current
    beside a partial new one: contradictory, over-inclusive, and repairable.
    """
    lp.write_beneficial_owners_live(
        catalog="afc_x", warehouse_id="w", legal_entity_customer_id="KYC-CO",
        owners=[{"full_name": "Thomas Berger", "ownership_percentage": 100, "control_type": "direct"}])
    first, _ = cap.calls[0]
    assert "INSERT" in first, "the new generation must land before anything is closed"
    close, params = cap.calls[-1]
    assert "UPDATE" in close and "effective_to" in close
    assert "KYC-CO" not in close                              # bound, never interpolated
    assert any(p["value"] == "KYC-CO" for p in params)


def test_beneficial_owners_close_spares_exactly_the_versions_it_just_wrote(cap):
    """The close must not close the rows this same call wrote, and it identifies them by id.

    A timestamp cutoff was the alternative, and it has no correct value: the warehouse's clock, this process's,
    and the row timestamps are three different things, so a boundary off by a second either closes what was
    just written — leaving the entity with no current owners — or spares an old row, leaving two generations
    current. The ids are exact and need no clock.
    """
    lp.write_beneficial_owners_live(
        catalog="afc_x", warehouse_id="w", legal_entity_customer_id="KYC-CO",
        owners=[{"full_name": "Thomas Berger", "ownership_percentage": 60, "control_type": "direct"},
                {"full_name": "Sofia Klein", "ownership_percentage": 40, "control_type": "direct"}])
    written = [p for stmt, p in cap.calls if "INSERT INTO afc_x.gold.beneficial_owners" in stmt]
    version_ids = {next(x["value"] for x in p if x["name"] == "vid") for p in written}
    assert len(version_ids) == 2

    close, params = cap.calls[-1]
    assert "NOT IN" in close and "beneficial_owner_version_id" in close
    spared = {p["value"] for p in params if p["name"].startswith("v") and p["name"] != "vid"}
    assert spared == version_ids, "the close must spare every version this call wrote, and only those"


def test_beneficial_owners_bad_control_type_refuses(cap):
    with pytest.raises(ValueError):
        lp.write_beneficial_owners_live(
            catalog="c", warehouse_id="w", legal_entity_customer_id="KYC-CO",
            owners=[{"full_name": "X", "control_type": "sideways"}])


def test_beneficial_owners_skips_nameless_and_empty(cap):
    # an owner with no name is dropped (never a blank audit row); an empty list writes nothing
    assert lp.write_beneficial_owners_live(catalog="c", warehouse_id="w",
                                           legal_entity_customer_id="KYC-CO", owners=[]) == 0
    assert lp.write_beneficial_owners_live(catalog="c", warehouse_id="w",
                                           legal_entity_customer_id="KYC-CO",
                                           owners=[{"full_name": "  ", "control_type": "direct"}]) == 0
    assert cap.calls == []


def test_declared_owners_are_established_ownership_not_unresolved_ownership(cap):
    """A new entity has no ownership chain on record for the registry walk to read — those edges are written
    from this conversation only after the decision. Reporting "ownership was not resolved" for an applicant
    who named every owner tells a reviewer the opposite of what happened, and a reviewer acts on that reason.

    The declared owners are the ownership this conversation established, recorded as the weaker ``declared``
    basis so the reviewer sees HOW. It never clears the case: corporate always goes to a human (KYC-012).
    """
    own = {"beneficial_owners": [{"full_name": "Thomas Berger", "ownership_percentage": 60,
                                  "control_type": "direct"},
                                 {"full_name": "Sofia Klein", "ownership_percentage": 40,
                                  "control_type": "direct"}]}
    # The tier is scored against the two owners the conversation declared — the count and the block agree,
    # so what is left for the gate to say is the ownership BASIS, which is what this test is about.
    msgs = _examined("low", ubo=None, scored_segment="corporate", scored_owners=2) + [
        _tool("cat__gold__lookup_registry", {"found": True}),
        _tool("score_risk", {"risk_band": "low", "scored_country_code": "NL"}),
        _tool("parse_id_document", _GOOD_NL_PASSPORT)]
    # the whole battery read clean, so nothing else is outstanding and the ownership reason stands alone
    clean = [{"list_type": t, "match_status": "no_match"}
             for t in ("sanctions", "pep", "adverse_media", "watchlist", "country")]
    gate = lp._gate_live(segment="corporate", customer_type="legal_entity", messages=msgs,
                         screens=clean, customer_id="KYC-CO", ownership=own)
    joined = "; ".join(gate.block_reasons)
    assert "not resolved" not in joined, f"declared owners still read as unresolved: {joined}"
    assert "declared" in joined, f"the reviewer cannot see the basis: {joined}"
    assert gate.result == "block" and gate.routed_to == "analyst"   # a human still decides

    # and an entity whose owners nobody established is still unresolved
    bare = lp._gate_live(segment="corporate", customer_type="legal_entity", messages=msgs,
                         screens=[], customer_id="KYC-CO", ownership=None)
    assert any("ownership" in r and "resolved" in r for r in bare.block_reasons)


def test_ownership_flows_through_persist_decision(cap):
    # the corporate lane: persist_live_decision writes BOs when an ownership block is supplied
    out = lp.persist_live_decision(
        catalog="c", warehouse_id="w", customer_id="KYC-CO", segment="corporate",
        decision=_decision(recommendation="escalate", risk_rating="low",
                           evidence_summary="corporate, resolved ownership"),
        ownership={"beneficial_owners": [{"full_name": "Thomas Berger", "ownership_percentage": 60,
                                          "control_type": "direct"}]})
    assert out["beneficial_owners_written"] == 1
