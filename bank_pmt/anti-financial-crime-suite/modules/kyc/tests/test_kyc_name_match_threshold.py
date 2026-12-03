"""The name-match threshold (KYC-020): how close a list entry must be to be reported, per lane.

A person is not screened against the spelling they happen to have been typed as. A machine-readable zone
transliterates, a scanner misreads a glyph, a registry abbreviates, a name arrives with the parts in another
order. Exact/substring matching answers "is this string in the list", which is a different question — and a
screen that misses a designated person because one letter was read differently has failed at the only job it
has. A live walk-in in this repo missed a sitting finance minister exactly that way.

The threshold is where the trade-off is STATED, so a bank can move it: lower surfaces more near-misses (a
missed exposure being the expensive error) at the cost of reviews; higher clears more automatically and
misses more. One number per lane, not a different function per lane.

Run: ``python3 -m pytest tests/test_kyc_name_match_threshold.py``.
"""
from __future__ import annotations

from decimal import Decimal

import pytest

from kyc.core.policy import LANES, name_match_threshold


def test_every_lane_states_a_threshold():
    """A lane without one would screen at somebody else's number, or at a literal buried in SQL."""
    for segment in LANES:
        t = name_match_threshold(segment)
        assert isinstance(t, Decimal)
        assert Decimal("0") < t <= Decimal("1"), f"{segment}: {t} is not a similarity"


def test_an_unknown_segment_fails_loud():
    """Defaulting would screen a lane at an unstated threshold, and the direction of that error is
    unknowable — it could apply the loose lane's number to a strict one or the reverse."""
    with pytest.raises(ValueError, match="unknown segment"):
        name_match_threshold("private_bank_v2")


def test_the_wealth_lane_screens_wider_than_the_baseline():
    """A wealth customer is likelier to be politically exposed and a missed exposure costs more than the
    extra review a looser threshold generates (AMLR Arts. 34-41). Expressed as a LOWER number, which is the
    point of making it a threshold: the difference between lanes is a calibration a compliance officer can
    read, not two code paths."""
    assert name_match_threshold("wealth") < name_match_threshold("retail_sme")


def test_the_screening_function_takes_the_threshold_and_scores_every_entry():
    """The DDL must expose the parameter and rank by similarity, or the lane threshold has nowhere to go and
    the requirement is satisfied on paper only."""
    from kyc.functions.screening import DEFAULT_NAME_MATCH_THRESHOLD, screening_function_ddl

    pep = next(s for s in screening_function_ddl("cat", "gold")
               if "FUNCTION cat.gold.pep_screening" in s)
    assert "match_threshold DOUBLE DEFAULT" in pep, "the threshold cannot be passed in"
    assert "levenshtein" in pep, "the screen is not similarity-based"
    assert "match_score" in pep and "match_type" in pep, "a near-miss is not distinguishable from an exact hit"
    # the SQL default must come FROM the lane config, so the two cannot state different numbers
    assert str(DEFAULT_NAME_MATCH_THRESHOLD) in pep
    assert DEFAULT_NAME_MATCH_THRESHOLD == float(name_match_threshold("retail_sme"))


def test_the_pep_screen_a_lane_is_TOLD_to_use_accepts_that_lane_s_threshold():
    """Every lane's instruction names a PEP tool, and that tool must accept the threshold the instruction
    passes it. The wealth lane is told to run ``enhanced_pep_screening`` instead of ``pep_screening``, and the
    enhanced one had no ``match_threshold`` parameter at all — so the instruction sent a wealth review to a
    tool that REJECTED the call, and the mandatory enhanced screen simply did not run. It also meant the
    enhanced screen was the one member of the battery not screening at its own lane's number: it hardcoded
    0.7 while the wealth lane states 0.75.

    Asserted per lane, from the instruction itself, so a lane that switches PEP tools again cannot switch to
    one that cannot be told the threshold.
    """
    import re

    from kyc.core.policy import LANES, lane_overlay
    from kyc.core.required_evidence import _ENHANCED_PEP_TOOL
    from kyc.functions.screening import screening_function_ddl

    ddl = screening_function_ddl("cat", "gold")
    for segment in LANES:
        # The GATE decides which PEP screen a lane must produce — for wealth it demands the enhanced one
        # (required_evidence: "enhanced PEP screening did not run"). Read from there rather than from the
        # prompt, because the prompt naming the wrong tool IS the defect: an assertion that checks the
        # instruction against itself passes happily while the lane's mandatory screen is being rejected.
        required_tool = _ENHANCED_PEP_TOOL if segment == "wealth" else "pep_screening"
        stmt = next((s for s in ddl if f"FUNCTION cat.gold.{required_tool}(" in s), None)
        assert stmt, f"the {segment} lane requires {required_tool!r}, which no DDL defines"
        assert "match_threshold DOUBLE DEFAULT" in stmt, (
            f"the {segment} lane's mandatory PEP screen {required_tool!r} does not accept match_threshold, so "
            f"the lane's configured threshold has nowhere to go and a caller passing it is REJECTED")

        overlay = lane_overlay(segment)
        named = re.search(r"When you call `(\w+)`, pass match_threshold=([\d.]+)", overlay)
        assert named, f"the {segment} lane's overlay does not tell the agent which screen takes the threshold"
        assert named.group(1) == required_tool, (
            f"the {segment} lane is told to pass match_threshold to {named.group(1)!r} but the gate requires "
            f"{required_tool!r} — the instruction sends the threshold to a tool this lane does not call")
        assert float(named.group(2)) == float(name_match_threshold(segment)), (
            f"the {segment} overlay passes {named.group(2)}, not the lane's configured threshold")


def test_no_screen_hardcodes_a_similarity_number_the_caller_cannot_override():
    """A threshold written into the SQL is one number for every lane, which is the opposite of a per-segment
    threshold — and it disagrees silently: the enhanced screen filtered at a literal 0.7 while its own lane
    stated 0.75, so the lane's calibration was not what ran.

    The 3-edit typo radius is deliberately exempt: it is a distance in characters, not a similarity, and it is
    what makes the enhanced screen wider than the standard one.
    """
    import re

    from kyc.functions.screening import screening_function_ddl

    for stmt in screening_function_ddl("cat", "gold"):
        name = re.search(r"FUNCTION cat\.gold\.(\w+)\(", stmt)
        # Every function that SCORES similarity, not only those that already take a threshold. Skipping the
        # ones without the parameter would skip exactly the broken case: the enhanced screen scored names and
        # filtered them at a literal, and having no threshold to compare against is the defect rather than a
        # reason to exempt it.
        if not name or "levenshtein" not in stmt:
            continue
        comparisons = re.findall(r">=\s*(0?\.\d+)", stmt)
        assert not comparisons, (
            f"{name.group(1)} compares similarity against the literal(s) {comparisons} instead of "
            f"match_threshold, so the caller's lane threshold is not what the screen applies")


def test_the_extracted_screen_keeps_the_strongest_match_and_its_score():
    """A screen reporting several entries has found one subject at several confidences. Keeping the weakest
    would understate the finding, and dropping the score would make a confirmed exposure and a one-letter
    near-miss identical in the record — which is the difference a reviewer acts on."""
    from kyc.extract_screens import _screen_from_tool

    rows = [{"matched_entry_id": "PEPV-1", "match_score": "0.79"},
            {"matched_entry_id": "PEPV-2", "match_score": "0.95"},
            {"matched_entry_id": "PEPV-3", "match_score": "0.81"}]
    out = _screen_from_tool("pep", rows)
    assert out["match_status"] == "hit"
    assert out["matched_entry_id"] == "PEPV-2", "the strongest match was not the one recorded"
    assert out["match_score"] == 0.95


def test_an_unscored_screen_still_records_its_hit():
    """Not every list reports a score. A screen that found something must still record the finding rather
    than being dropped for lacking a number."""
    from kyc.extract_screens import _screen_from_tool

    out = _screen_from_tool("watchlist", [{"matched_entry_id": "WL-9"}])
    assert out["match_status"] == "hit" and out["matched_entry_id"] == "WL-9"
    assert out["match_score"] is None


def test_each_lane_instructs_its_own_threshold():
    """A threshold sitting in config that no caller passes is not a per-segment threshold — every lane would
    run at the function's single default, which is the opposite of the requirement. The overlay is how the
    number reaches the screen on both the live and the headless path (both build their prompt from it)."""
    from kyc.core.policy import lane_overlay

    for segment in LANES:
        overlay = lane_overlay(segment)
        expected = f"match_threshold={name_match_threshold(segment)}"
        assert expected in overlay, f"{segment} never states its threshold: {expected!r} missing"


def test_an_unknown_lane_gets_no_fabricated_threshold():
    """An unknown segment yields no overlay at all rather than a plausible default — a screen run at a
    threshold nobody configured is a screen whose sensitivity is unknown."""
    from kyc.core.policy import lane_overlay

    assert lane_overlay("private_bank_v2") == ""
    assert lane_overlay(None) == ""


def test_the_similarity_a_misread_letter_produces_clears_the_baseline_threshold():
    """The live case, as arithmetic: one transposed letter in a 20-character name. If the baseline threshold
    sat above this, the fix would not have changed the outcome that motivated it."""
    def similarity(a: str, b: str) -> float:
        # the same normalised Levenshtein the function computes
        import difflib
        d = sum(1 for x in difflib.ndiff(a.lower(), b.lower()) if x[0] in "+-")
        return round(1.0 - d / max(len(a), len(b), 1), 2)

    s = similarity("Hermann-Ernst Krüger", "Hermann-Ernst Kröger")
    assert s >= float(name_match_threshold("retail_sme")), (
        f"a one-letter misread scores {s}, below the baseline threshold "
        f"{name_match_threshold('retail_sme')} — the exposure would still be missed")


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-q"]))
