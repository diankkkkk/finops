"""Screen-extraction tests — reconstructing onboarding screening_checks rows from the live conversation.

The conversational agent runs KYC's screening UC functions; their results land in the checkpointed
message history as ToolMessages (JSON ``{"format":"CSV","value":...}``), not in a state channel. The
extractor rebuilds one screening_checks row per list from those tool messages so a live-onboarded
customer records the same screens a batch one does (verify.py's decided_without_screens). These lock:
the CSV parse, the no_match-vs-hit mapping, the sanctions exact-active pin, dedup (the WORST result per
list stands, so a re-screen cannot erase a finding),
and — critically — fail-closed on an errored screen (never a fabricated no_match).
"""
from __future__ import annotations

import json

from kyc.extract_screens import extract_screens


class _ToolMsg:
    """Minimal stand-in for a LangChain ToolMessage (the extractor reads .type/.name/.content)."""
    type = "tool"

    def __init__(self, name: str, content: str):
        self.name = name
        self.content = content


class _AIMsg:
    type = "ai"

    def __init__(self, content=""):
        self.content = content


def _csv_result(header: str, *rows: str) -> str:
    value = "\n".join([header, *rows]) if rows else header
    return json.dumps({"format": "CSV", "value": value, "truncated": False})


# realistic headers from modules/kyc/functions/screening.py
_SANCTIONS_HDR = "matched_entry_id,designated_name,list_source,list_version,match_type,exact_active"
_PEP_HDR = "matched_entry_id,entry_name,public_function,jurisdiction,pep_status,entry_type"
_NEWS_HDR = "matched_entry_id,subject_name,headline,publisher,published_date,risk_category"
_FRAUD_HDR = "matched_entry_id,entry_name,entry_type,watch_reason"
_COUNTRY_HDR = "matched_entry_id,country_code,risk_level,eu_high_risk_listed,on_fatf_grey_list,on_fatf_black_list"


def test_all_clear_yields_five_no_match_rows():
    msgs = [
        _ToolMsg("sanctions_check", _csv_result(_SANCTIONS_HDR)),
        _ToolMsg("pep_screening", _csv_result(_PEP_HDR)),
        _ToolMsg("news_search", _csv_result(_NEWS_HDR)),
        _ToolMsg("check_fraud", _csv_result(_FRAUD_HDR)),
        _ToolMsg("check_sanctioned_country", _csv_result(_COUNTRY_HDR)),
    ]
    screens = {s["list_type"]: s for s in extract_screens(msgs)}
    assert set(screens) == {"sanctions", "pep", "adverse_media", "watchlist", "country"}
    assert all(s["match_status"] == "no_match" for s in screens.values())
    assert all(s["matched_entry_id"] is None and s["match_score"] is None for s in screens.values())


def test_sanctions_exact_active_hit_pins_entry_and_version_score_one():
    row = "SANC-9,Ivan Ivanov,EU,eu-2026-07,exact,true"
    msgs = [_ToolMsg("sanctions_check", _csv_result(_SANCTIONS_HDR, row))]
    [s] = extract_screens(msgs)
    assert s == {"list_type": "sanctions", "match_status": "hit", "matched_entry_id": "SANC-9",
                 "match_score": 1.0, "screened_against_version": "eu-2026-07"}


def test_sanctions_nonexact_hit_scores_half():
    row = "SANC-3,Ivan Ivanovich,EU,eu-2026-07,alias,false"
    msgs = [_ToolMsg("sanctions_check", _csv_result(_SANCTIONS_HDR, row))]
    [s] = extract_screens(msgs)
    assert s["match_status"] == "hit" and s["match_score"] == 0.5 and s["matched_entry_id"] == "SANC-3"


def test_sanctions_prefers_exact_active_among_multiple_hits():
    r1 = "SANC-1,Partial One,EU,eu-2026-06,partial,false"
    r2 = "SANC-2,Exact Match,UN,un-2026-07,exact,true"
    msgs = [_ToolMsg("sanctions_check", _csv_result(_SANCTIONS_HDR, r1, r2))]
    [s] = extract_screens(msgs)
    assert s["matched_entry_id"] == "SANC-2" and s["match_score"] == 1.0
    assert s["screened_against_version"] == "un-2026-07"


def test_pep_hit_pins_entry_no_version_column():
    row = "PEP-7,Jane Politician,Minister,NL,current,pep"
    msgs = [_ToolMsg("pep_screening", _csv_result(_PEP_HDR, row))]
    [s] = extract_screens(msgs)
    assert s == {"list_type": "pep", "match_status": "hit", "matched_entry_id": "PEP-7",
                 "match_score": None, "screened_against_version": None}


def test_enhanced_pep_maps_to_pep_list_type():
    hdr = "matched_entry_id,entry_name,public_function,jurisdiction,match_score,match_type"
    row = "PEP-8,Jan Politicus,Mayor,NL,0.82,fuzzy"
    msgs = [_ToolMsg("enhanced_pep_screening", _csv_result(hdr, row))]
    [s] = extract_screens(msgs)
    assert s["list_type"] == "pep" and s["match_status"] == "hit" and s["matched_entry_id"] == "PEP-8"


def test_uc_toolkit_prefixed_name_is_shortened():
    # UCFunctionToolkit exposes names like cat__gold__sanctions_check
    msgs = [_ToolMsg("afc_dev__gold__sanctions_check", _csv_result(_SANCTIONS_HDR))]
    [s] = extract_screens(msgs)
    assert s["list_type"] == "sanctions" and s["match_status"] == "no_match"


def test_errored_screen_is_skipped_not_recorded_no_match():
    # fail-closed: a screen that errored must NOT become a fabricated clean no_match row
    msgs = [
        _ToolMsg("sanctions_check", json.dumps({"error": "warehouse timeout"})),
        _ToolMsg("pep_screening", _csv_result(_PEP_HDR)),
    ]
    screens = {s["list_type"]: s for s in extract_screens(msgs)}
    assert "sanctions" not in screens          # errored → skipped, not no_match
    assert screens["pep"]["match_status"] == "no_match"


def test_a_rescreen_cannot_erase_a_finding():
    """A screen that found something and a later screen that found nothing are not two attempts at one
    question — something WAS found, and only a human may decide it does not apply. Last-wins would let a
    confirmed designation be erased by any later call (a corrected spelling, a director screened after the
    company), and the erasure leaves no trace: the hit is simply absent from the output."""
    hit = _ToolMsg("sanctions_check", _csv_result(_SANCTIONS_HDR, "SANC-1,X,EU,v1,exact,true"))
    cleared = _ToolMsg("sanctions_check", _csv_result(_SANCTIONS_HDR))

    [s] = extract_screens([hit, cleared])
    assert s["match_status"] == "hit" and s["matched_entry_id"] == "SANC-1"

    # order must not matter — a hit found second is equally a finding
    [s] = extract_screens([cleared, hit])
    assert s["match_status"] == "hit" and s["matched_entry_id"] == "SANC-1"

    # two hits: the confirmed live designation outranks an alias/near miss, whichever came first
    alias = _ToolMsg("sanctions_check", _csv_result(_SANCTIONS_HDR, "SANC-9,Y,EU,v1,alias,false"))
    [s] = extract_screens([alias, hit])
    assert s["matched_entry_id"] == "SANC-1" and s["match_score"] == 1.0


def test_a_body_that_is_not_a_screening_result_is_not_a_clean_screen():
    """Zero rows means "nothing found" only when the body IS this screen's result set with nothing in it. An
    error string or a truncated response also parses to zero rows, and recording those as clean clears a
    designated person because the screening service was down."""
    for body in ("Service temporarily unavailable",
                 "<html><body>502 Bad Gateway</body></html>",
                 "designated_name,list_source\nX,EU"):      # real columns, but not the match-id one
        assert extract_screens([_ToolMsg("sanctions_check", _csv_result(body))]) == [], body

    # the genuine empty result set is still a clean screen
    [s] = extract_screens([_ToolMsg("sanctions_check", _csv_result(_SANCTIONS_HDR))])
    assert s["match_status"] == "no_match"


def test_non_screening_and_non_tool_messages_ignored():
    msgs = [
        _AIMsg("Let me check a few things."),
        _ToolMsg("score_risk", json.dumps({"format": "SCALAR", "value": "low"})),
        _ToolMsg("compliance_check", json.dumps({"compliant": True})),
        _ToolMsg("parse_id_document", json.dumps({"status": "parsed"})),
    ]
    assert extract_screens(msgs) == []


def test_non_json_tool_content_skipped():
    msgs = [_ToolMsg("sanctions_check", "not json at all")]
    assert extract_screens(msgs) == []


def test_the_mandatory_battery_is_named_in_the_vocabulary_this_reader_writes():
    """The gate demands each mandatory screen have been established, and it matches on the list_type this
    reader records — so the two must speak one vocabulary. They do not read the same way: the fraud check
    records 'watchlist' (it reads the watchlists) and the news search records 'adverse_media'. A constant
    naming a type this reader never emits would block EVERY customer, forever, for a screen that ran."""
    from kyc.core.policy import MANDATORY_SCREEN_TYPES
    from kyc.extract_screens import _TOOL_TO_LIST_TYPE

    emitted = set(_TOOL_TO_LIST_TYPE.values())
    unreachable = MANDATORY_SCREEN_TYPES - emitted
    assert not unreachable, (f"the gate requires {sorted(unreachable)}, which no screening tool records — "
                             f"every customer would block. This reader emits {sorted(emitted)}")


def test_a_result_this_reader_cannot_read_is_never_recorded_as_clean():
    """Only a readable body may produce a clean screen.

    Zero parsed rows means ``no_match``, so anything that parses to nothing — an envelope in a shape this
    reader does not know, or a CSV envelope with no body — would be written down as a CLEARED screen on the
    strength of not having been readable. Downstream that is indistinguishable from a screen that genuinely
    found nothing, so a sanctioned customer whose result arrived in an unexpected shape would read as clean.
    """
    for label, payload in (
        ("unrecognised envelope", {"format": "JSON", "value": "[]"}),
        ("no format at all", {"value": "whatever"}),
        ("wrong case", {"format": "csv", "value": _SANCTIONS_HDR + "\n"}),
        ("null format", {"format": None, "value": "x"}),
        ("empty payload", {}),
        ("CSV envelope with no body", {"format": "CSV"}),
        ("CSV envelope, blank body", {"format": "CSV", "value": "   "}),
    ):
        assert extract_screens([_ToolMsg("sanctions_check", json.dumps(payload))]) == [], \
            f"{label} was recorded rather than skipped"

    # and a readable result still yields a real clean screen — the guard must not swallow genuine ones
    [s] = extract_screens([_ToolMsg("sanctions_check", _csv_result(_SANCTIONS_HDR))])
    assert s["match_status"] == "no_match"


# ── a clean screen must say WHAT it was screened against ──────────────────────────────────────────
# "We looked and this person is not designated" is a positive claim, and it is only auditable if the record
# names the list editions that were looked at: a screen against a current list and one against a stale
# edition are the same empty result, and nobody can tell them apart afterwards. The sanctions function
# therefore returns one row with no matched entry when it finds nothing, carrying the editions in force.
_SANCTIONS_HDR_V = ("matched_entry_id,designated_name,list_source,list_version,match_type,exact_active,"
                    "screened_versions")
_VERSIONS = "eu:eu-2026-06-01,ofac:ofac-2026-06-01,un:un-2026-06-01"


def test_a_clean_sanctions_screen_records_the_editions_it_screened_against():
    msgs = [_ToolMsg("sanctions_check",
                     _csv_result(_SANCTIONS_HDR_V, f',,,,,,"{_VERSIONS}"'))]
    (s,) = extract_screens(msgs)
    assert s["list_type"] == "sanctions"
    assert s["match_status"] == "no_match", "a row with no matched entry is not a hit"
    assert s["matched_entry_id"] is None
    assert s["screened_against_version"] == _VERSIONS, (
        "a clean screen recorded no list edition — the clean result cannot be re-checked")


def test_a_row_with_no_matched_entry_is_never_read_as_a_hit():
    """The clean/hit distinction is a property of the DATA (is an entry named?), not of the row count. Keying
    on emptiness would read the clean row above as a designation and fail the customer."""
    msgs = [_ToolMsg("sanctions_check", _csv_result(_SANCTIONS_HDR_V, f',,,,,,"{_VERSIONS}"'))]
    (s,) = extract_screens(msgs)
    assert s["match_status"] == "no_match"


def test_a_hit_still_pins_its_own_entry_version_not_the_screened_set():
    """On a hit the audit question is narrower — WHICH designation — so the matched entry's own version is
    the pin (Rule 6), not the set of editions in force."""
    msgs = [_ToolMsg("sanctions_check", _csv_result(
        _SANCTIONS_HDR_V,
        f'SANC-1,Ludwig-Ernst Schmid,eu,eu-2026-06-01,exact,true,"{_VERSIONS}"'))]
    (s,) = extract_screens(msgs)
    assert s["match_status"] == "hit"
    assert s["matched_entry_id"] == "SANC-1"
    assert s["screened_against_version"] == "eu-2026-06-01"


def test_a_clean_and_a_hit_row_together_read_as_a_hit():
    """Defensive: if a function ever returned both shapes, a named designation must win. Reading the clean
    row as the answer would clear a designated person."""
    msgs = [_ToolMsg("sanctions_check", _csv_result(
        _SANCTIONS_HDR_V,
        f',,,,,,"{_VERSIONS}"',
        f'SANC-2,Someone Designated,un,un-2026-06-01,exact,true,"{_VERSIONS}"'))]
    (s,) = extract_screens(msgs)
    assert s["match_status"] == "hit" and s["matched_entry_id"] == "SANC-2"


def test_an_older_screen_without_the_versions_column_still_records_a_clean_result():
    """A function that reports no editions (the other lists) must still record its clean screen rather than
    being dropped for lacking the column."""
    msgs = [_ToolMsg("pep_screening", _csv_result(_PEP_HDR))]
    (s,) = extract_screens(msgs)
    assert s["match_status"] == "no_match" and s["screened_against_version"] is None
