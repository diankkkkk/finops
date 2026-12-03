"""Unit tests for the deterministic required-evidence check — which of a segment's mandatory
requirements the review actually established, read from its own tool results.

The point of the split: every requirement here is a row or a tool result, so none of them needs a model.
Only the wealth lane's source-of-wealth DEPTH is judged, and it arrives as a parameter.

Run: ``python3 -m pytest tests/test_kyc_required_evidence.py``.
"""
from __future__ import annotations

import json

from langchain_core.messages import AIMessage, ToolMessage

from kyc.core.required_evidence import check_required_evidence, country_from_documents


def _tool(name: str, payload: dict | list, *, uc: bool = False) -> ToolMessage:
    """A tool result as the graph records it. ``uc`` mimics a UC-qualified name the binding reports."""
    full = f"cat__gold__{name}" if uc else name
    return ToolMessage(content=json.dumps(payload), name=full, tool_call_id="1")


def _good_doc() -> dict:
    return {"status": "parsed", "extraction_quality": "good", "captured_on": "2026-01-01"}


# A screening function returns the UC envelope — {"format":"CSV","value":"<header>\n<rows>"} — with a header
# only when it found nothing. The battery is satisfied by what a screen ESTABLISHED, so a fixture has to
# carry a body the extractor can actually read: a shape no function emits satisfies nothing, and a test built
# on one passes while asserting about a case that cannot occur.
_SCREEN_HEADERS = {
    "sanctions_check": "matched_entry_id,designated_name,list_source,list_version,match_type,exact_active",
    "pep_screening": "matched_entry_id,entry_name,public_function,jurisdiction,pep_status,entry_type",
    "enhanced_pep_screening": "matched_entry_id,entry_name,public_function,jurisdiction,pep_status,entry_type",
    "news_search": "matched_entry_id,subject_name,headline,publisher,published_date,risk_category",
    "check_fraud": "matched_entry_id,entry_name,entry_type,watch_reason",
    "check_sanctioned_country": ("matched_entry_id,country_code,risk_level,eu_high_risk_listed,"
                                 "on_fatf_grey_list,on_fatf_black_list"),
}


def _screen(name: str, *rows: str) -> ToolMessage:
    """A screening result as the function returns it. No rows = screened, nothing found."""
    value = "\n".join([_SCREEN_HEADERS[name], *rows]) if rows else _SCREEN_HEADERS[name]
    return _tool(name, {"format": "CSV", "value": value, "truncated": False}, uc=True)


def _clean_battery() -> list:
    """The AMLR Art. 20 battery, every screen run and clean."""
    return [_screen(n) for n in ("sanctions_check", "pep_screening", "news_search", "check_fraud",
                                 "check_sanctioned_country")]


def _retail_complete() -> list:
    """A retail/SME file with every mandatory requirement established."""
    return [
        _tool("parse_id_document", _good_doc()),
        _tool("extract_proof_of_address", _good_doc()),
        *_clean_battery(),
        _tool("score_risk", {"risk_band": "low"}),
    ]


def _check(messages, segment="retail_sme", customer_type="individual", wealth=None):
    return check_required_evidence(messages, segment=segment, customer_type=customer_type,
                                   wealth_narrative_sufficient=wealth)


# ── the happy path, and that it is reachable at all ────────────────────────────
def test_a_complete_retail_file_has_everything_it_needs():
    all_present, missing = _check(_retail_complete())
    assert all_present and missing == []


def test_missing_is_empty_exactly_when_all_present():
    """The two returns cannot disagree — a reviewer reading `missing` must be reading the whole reason."""
    for messages in ([], _retail_complete(), _retail_complete()[:3]):
        all_present, missing = _check(messages)
        assert all_present == (not missing)


# ── nothing at all ────────────────────────────────────────────────────────────
def test_an_empty_review_establishes_nothing():
    all_present, missing = _check([AIMessage(content="I reviewed the file and it looks fine.")])
    assert not all_present
    # prose is not evidence: every requirement is still outstanding
    assert len(missing) >= 8


# ── identity + address (AMLR Arts. 22/23) ─────────────────────────────────────
def test_an_unread_identity_document_is_a_gap():
    msgs = [m for m in _retail_complete() if "parse_id_document" not in (m.name or "")]
    all_present, missing = _check(msgs)
    assert not all_present and any("identity document not read" in r for r in missing)


def test_a_poor_parse_does_not_establish_identity():
    msgs = [_tool("parse_id_document", {"status": "parsed", "extraction_quality": "poor"})]
    msgs += [m for m in _retail_complete() if "parse_id_document" not in (m.name or "")]
    all_present, missing = _check(msgs)
    assert not all_present and any("did not establish identity" in r for r in missing)


def test_no_document_on_file_is_a_gap():
    msgs = [_tool("parse_id_document", {"status": "no_document", "message": "none on file"})]
    msgs += [m for m in _retail_complete() if "parse_id_document" not in (m.name or "")]
    all_present, missing = _check(msgs)
    assert not all_present and any("did not establish identity" in r for r in missing)


def test_a_passport_is_not_proof_of_address():
    """The defect that made `clear` structurally impossible ran the other way — identity standing in for
    address. Each is read from its OWN tool, so one can never satisfy the other."""
    msgs = [m for m in _retail_complete() if "extract_proof_of_address" not in (m.name or "")]
    all_present, missing = _check(msgs)
    assert not all_present and any("proof of address not read" in r for r in missing)


# ── the AMLR Art. 20 battery ──────────────────────────────────────────────────
def test_every_mandatory_screen_is_named_when_it_established_nothing():
    for tool, label in (("sanctions_check", "sanctions"), ("pep_screening", "PEP"),
                        ("news_search", "adverse media"), ("check_fraud", "fraud"),
                        ("check_sanctioned_country", "sanctioned-country")):
        msgs = [m for m in _retail_complete() if tool not in (m.name or "")]
        all_present, missing = _check(msgs)
        assert not all_present, f"{tool} missing was not caught"
        assert any(label in r for r in missing), f"{tool} not named in {missing}"


def test_a_screen_that_errored_established_nothing():
    """Fail-closed: a failed check never reads as a passed one."""
    msgs = [m for m in _retail_complete() if "sanctions_check" not in (m.name or "")]
    msgs.append(_tool("sanctions_check", {"error": "endpoint timeout"}, uc=True))
    all_present, missing = _check(msgs)
    assert not all_present and any("sanctions screening did not establish" in r for r in missing)


def test_a_screen_that_ran_but_returned_an_unreadable_body_establishes_nothing():
    """The reason must say what happened. A screen whose body nobody could parse HAS run, so reporting it as
    "did not run" sends a reviewer looking for a check that was never attempted rather than for a result that
    could not be read — and the requirement would disagree with the gate, which judges the same screens by
    what they established."""
    msgs = [m for m in _retail_complete() if "pep_screening" not in (m.name or "")]
    msgs.append(_tool("pep_screening", {"format": "CSV", "value": "not a screening result at all"},
                      uc=True))
    all_present, missing = _check(msgs)
    assert not all_present
    pep = [r for r in missing if "PEP" in r]
    assert pep and all("did not run" not in r for r in pep), \
        f"a screen that ran was reported as not having run: {pep}"
    assert any("did not establish a result" in r for r in pep), pep


def test_a_screen_whose_result_was_not_json_established_nothing():
    msgs = [m for m in _retail_complete() if "pep_screening" not in (m.name or "")]
    msgs.append(ToolMessage(content="Sorry, I could not check.", name="cat__gold__pep_screening",
                            tool_call_id="1"))
    all_present, missing = _check(msgs)
    assert not all_present and any("PEP screening did not establish" in r for r in missing)


def test_a_rerun_screen_supersedes_the_earlier_attempt():
    msgs = [m for m in _retail_complete() if "sanctions_check" not in (m.name or "")]
    msgs.append(_tool("sanctions_check", {"error": "timeout"}, uc=True))
    msgs.append(_screen("sanctions_check"))
    all_present, _ = _check(msgs)
    assert all_present, "the successful re-run did not supersede the failed attempt"


def test_an_unscored_risk_tier_is_a_gap():
    msgs = [m for m in _retail_complete() if "score_risk" not in (m.name or "")]
    all_present, missing = _check(msgs)
    assert not all_present and any("risk was not scored" in r for r in missing)


# ── the wealth lane: the one model-judged requirement ─────────────────────────
def test_wealth_needs_enhanced_pep_and_a_source_of_wealth_judgement():
    all_present, missing = _check(_retail_complete(), segment="wealth", wealth=True)
    assert not all_present and any("enhanced PEP" in r for r in missing)

    complete = _retail_complete() + [_screen("enhanced_pep_screening")]
    all_present, missing = _check(complete, segment="wealth", wealth=True)
    assert all_present and missing == []


def test_the_enhanced_pep_screen_stands_in_for_the_basic_one():
    """The enhanced screen searches the SAME list with wider fuzzy matching, so it catches everything the
    basic screen would and more — the wealth lane runs it IN PLACE OF the basic one. Requiring both reports
    a lane that screened more thoroughly as having skipped a check, which is what blocked a real wealth
    walk-in on 'PEP screening did not run' after it had run the stronger screen."""
    base = [m for m in _retail_complete()
            if "pep_screening" not in (getattr(m, "name", "") or "")]
    enhanced_only = base + [_screen("enhanced_pep_screening")]
    all_present, missing = _check(enhanced_only, segment="wealth", wealth=True)
    assert all_present, f"the enhanced screen did not satisfy the battery: {missing}"

    # neither screen is still a gap, and it names both
    all_present, missing = _check(base, segment="wealth", wealth=True)
    assert not all_present
    assert any("PEP screening did not establish" in r for r in missing)


def test_an_unassessed_source_of_wealth_is_a_gap_not_a_pass():
    """Fail-closed, and distinct from assessed-and-insufficient: 'we did not look' and 'we looked and it
    is thin' are different findings, and neither satisfies the requirement."""
    complete = _retail_complete() + [_screen("enhanced_pep_screening")]
    unassessed, missing_unassessed = _check(complete, segment="wealth", wealth=None)
    assert not unassessed and any("was not assessed" in r for r in missing_unassessed)

    thin, missing_thin = _check(complete, segment="wealth", wealth=False)
    assert not thin and any("not established in depth" in r for r in missing_thin)
    assert missing_unassessed != missing_thin


def test_the_source_of_wealth_judgement_is_irrelevant_outside_the_wealth_lane():
    """A model judgement must not be a necessary condition on a straight-through path. Retail is the only
    lane that straight-throughs, and it passes with the judgement absent."""
    all_present, _ = _check(_retail_complete(), wealth=None)
    assert all_present


# ── corporate / legal entity ──────────────────────────────────────────────────
def test_a_legal_entity_needs_the_registry_and_a_resolved_ubo():
    all_present, missing = _check(_retail_complete(), segment="corporate",
                                  customer_type="legal_entity")
    assert not all_present
    assert any("registry" in r for r in missing)
    assert any("beneficial ownership was not resolved" in r for r in missing)

    complete = _retail_complete() + [
        _tool("lookup_registry", {"found": True}, uc=True),
        _tool("resolve_ubo", {"ubo_resolved": True, "identified_ubos": ["A B"]}),
    ]
    all_present, missing = _check(complete, segment="corporate", customer_type="legal_entity")
    assert all_present and missing == []


def test_an_unresolved_ubo_names_its_reason():
    msgs = _retail_complete() + [
        _tool("lookup_registry", {"found": True}, uc=True),
        _tool("resolve_ubo", {"ubo_resolved": False, "unresolved_reason": "circular ownership"}),
    ]
    all_present, missing = _check(msgs, segment="corporate", customer_type="legal_entity")
    assert not all_present and any("circular ownership" in r for r in missing)


def test_an_entity_in_a_retail_segment_still_needs_its_ownership_resolved():
    """The seed can produce segment/customer_type combinations that disagree; ownership follows the TYPE,
    because an entity has beneficial owners whatever lane it was filed under."""
    all_present, missing = _check(_retail_complete(), customer_type="legal_entity")
    assert not all_present and any("beneficial ownership" in r for r in missing)


# ── enhanced screening a finding makes mandatory ───────────────────────────────
_PEP_HDR = "matched_entry_id,entry_name,public_function,jurisdiction,pep_status,entry_type"


def _screen_result(header: str, *rows: str) -> dict:
    """A screening tool's result in the shape a UC function actually returns: a CSV envelope whose ROWS are
    the findings. A dict carrying a ``match_status`` is not a shape any screen produces — a rule that reads
    one off a tool result can never fire, and a test supplying one cannot tell that it doesn't."""
    return {"format": "CSV", "value": "\n".join([header, *rows])}


def test_a_pep_hit_makes_enhanced_screening_mandatory_in_any_lane():
    msgs = [m for m in _retail_complete() if "pep_screening" not in (m.name or "")]
    msgs.append(_tool("pep_screening",
                      _screen_result(_PEP_HDR, "PEP-1,Jane Politician,Minister,NL,current,pep"),
                      uc=True))
    all_present, missing = _check(msgs)
    assert not all_present and any("after a PEP hit" in r for r in missing)

    msgs.append(_tool("enhanced_pep_screening", _screen_result(_PEP_HDR), uc=True))
    all_present, _ = _check(msgs)
    assert all_present


def test_a_clean_pep_screen_does_not_demand_enhanced_screening():
    """The rule fires on a HIT, not on the screen having run — otherwise every clean retail case acquires a
    requirement it has no reason to meet."""
    msgs = [m for m in _retail_complete() if "pep_screening" not in (m.name or "")]
    msgs.append(_tool("pep_screening", _screen_result(_PEP_HDR), uc=True))
    all_present, missing = _check(msgs)
    assert all_present, missing


# ── the invariant that keeps straight-through processing rule-authorised ───────
def test_no_model_judgement_is_a_necessary_condition_on_a_straight_through_path():
    """STP has no human in it, so it is an automated decision with legal effect — defensible only where
    deterministic logic authorised it. Retail/SME is the only lane that straight-throughs (KYC-012 sends
    wealth and corporate to a human regardless), so no model judgement may gate it. Today that holds
    because the single judged requirement belongs to the wealth lane; this pins it, so a future lane
    cannot quietly acquire both a qualitative requirement and STP eligibility."""
    import inspect
    from kyc.core import required_evidence as re_mod

    # the module itself must reach no model and no I/O
    src = inspect.getsource(re_mod)
    for forbidden in ("ChatDatabricks", "invoke(", "requests.", "spark", "run_query"):
        assert forbidden not in src, f"the deterministic check reached for {forbidden}"

    # and the retail lane passes with every model-judged input absent
    for wealth in (None, False):
        all_present, missing = _check(_retail_complete(), wealth=wealth)
        assert all_present, f"retail STP blocked by a model judgement ({wealth}): {missing}"


# ── the country the tier was scored against, re-derived from the document ──────
_MRZ = ("P<NLDVANDERMEER<<LISE<<<<<<<<<<<<<<<<<<<<<<\n"
        "NLX7788221<NLD900412<F310411<<<<<<<<<<<<<<<<<<")
_PROSE = "NETHERLANDS\nPASSPORT\nSURNAME\nVandermeer\nNATIONALITY\nDutch\n"


def _passport(fields: str) -> list:
    return [_tool("parse_id_document", {"status": "parsed", "extraction_quality": "good",
                                        "fields": fields})]


def test_the_country_is_read_from_the_documents_machine_readable_zone():
    """The tier that gates straight-through turns on the country, and the country reaching the Risk Engine
    is one the agent typed from an address it read — so an approval would rest on a model judgement. This
    re-derives it from the passport's machine-readable zone, whose issuing-state code sits at a fixed
    offset, so the gate can confirm the two agree before the tier authorises anything."""
    assert country_from_documents(_passport(_PROSE + _MRZ)) == "NL"
    assert country_from_documents(_passport(_MRZ + "\n" + _PROSE)) == "NL"   # order does not matter
    assert country_from_documents(_passport(_PROSE + _MRZ.replace("NLD", "SYR"))) == "SY"


def test_a_heading_is_not_mistaken_for_a_country():
    """The zone's shape alone is not distinctive: the word PASSPORT on its own line reads as 'P', subtype
    'A', issuing state 'SSP'. Matching the first line of that shape and stopping would read a heading as a
    country — and on a document whose heading happened to spell a real code, the WRONG country. Requiring
    the code to resolve to a known state is what makes the read reliable."""
    assert country_from_documents(_passport("PASSPORT\nPIRLAND\nPARIS")) is None
    # the heading precedes the real zone in every document we issue, so it must not win
    assert country_from_documents(_passport("PASSPORT\n" + _MRZ)) == "NL"


def test_an_unreadable_or_unknown_country_is_not_a_confirmed_one():
    """Fail-closed: unconfirmable is not confirmed. The gate blocks on None rather than falling back to the
    value it was handed, so anything this reader cannot resolve costs a human review, never a wrong pass."""
    assert country_from_documents(_passport(_PROSE)) is None            # prose only, no zone
    assert country_from_documents(_passport("")) is None                # nothing parsed
    assert country_from_documents([]) is None                           # no document at all
    assert country_from_documents(_passport(_MRZ.replace("NLD", "XXX"))) is None   # not a known state
    assert country_from_documents(_passport(_MRZ.lower())) is None      # a real zone is upper-case
    # an errored parse carries no confirmed country even where a zone would have been
    assert country_from_documents(
        [_tool("parse_id_document", {"error": "unreadable scan", "fields": _MRZ})]) is None

    # nor does a scan the parser judged too poor to establish identity — a bad scan can still yield
    # characters in the shape of a zone, and reading those as a confirmation would let the quality of the
    # parse and the trust placed in it come apart
    for quality in ("poor", "unreadable"):
        assert country_from_documents(
            [_tool("parse_id_document", {"status": "parsed", "extraction_quality": quality,
                                         "fields": _PROSE + _MRZ})]) is None, \
            f"a {quality} scan confirmed a country"
    # and a tool that found no document on file confirms nothing, whatever it echoes
    assert country_from_documents(
        [_tool("parse_id_document", {"status": "no_document", "extraction_quality": "good",
                                     "fields": _MRZ})]) is None


def test_every_named_check_matches_a_tool_the_agent_actually_has():
    """This module reads whether a specific tool ran to decide whether a requirement was established, so its
    names and the agent's registry must agree. A name that matches nothing can never be satisfied — every
    customer blocks for a check that ran, exactly as happened when the battery asked for a 'fraud' screen no
    tool records. Fail-closed, so safe, but total and invisible until a customer hits it."""
    from kyc.agent.tools import UC_FUNCTION_NAMES, _LOCAL_TOOLS
    from kyc.core import required_evidence as re_mod

    available = set(UC_FUNCTION_NAMES) | set(_LOCAL_TOOLS)
    named = {
        re_mod._ENHANCED_PEP_TOOL, re_mod._IDENTITY_TOOL, re_mod._ADDRESS_TOOL,
        re_mod._REGISTRY_TOOL, re_mod._UBO_TOOL, re_mod._RISK_TOOL, re_mod._WEALTH_DEPTH_TOOL,
    }
    unreachable = named - available
    assert not unreachable, (f"required_evidence expects {sorted(unreachable)}, which the agent cannot call "
                             f"— those requirements can never be met. Available: {sorted(available)}")


def test_every_labelled_screen_is_one_the_battery_actually_requires():
    """The battery is named once, in policy; this module only supplies each type's wording. A label for a type
    the battery does not contain is dead, and a type the battery DOES contain with no label reports to a
    reviewer under its raw column name."""
    from kyc.core.policy import MANDATORY_SCREEN_TYPES
    from kyc.core import required_evidence as re_mod

    labelled = set(re_mod._SCREEN_LABELS)
    assert not (labelled - MANDATORY_SCREEN_TYPES), \
        f"labels for screens the battery does not require: {sorted(labelled - MANDATORY_SCREEN_TYPES)}"
    assert not (MANDATORY_SCREEN_TYPES - labelled), \
        f"mandatory screens with no reviewer-facing label: {sorted(MANDATORY_SCREEN_TYPES - labelled)}"


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"pass  {fn.__name__}")
    print(f"\nALL {len(fns)} TESTS PASSED")
