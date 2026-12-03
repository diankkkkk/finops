"""A conversation that ends without a verdict must not lose the customer.

A conversation can stop without a decision for reasons nothing can tell apart: the agent finished its work
and failed to conclude (a real wealth walk-in told the customer an advisor would call, then emitted no
verdict), a turn errored, or the person closed the browser. In every case somebody applied and no
``cdd_records`` row exists, so they are in no queue and nobody will contact them.

The recovery is driven by SILENCE, not by how far the journey got — which steps end the work is a property
of the agent's prompt, so keying on one of them would silently move the line the day a stage is added. What
these lock is the part that carries the compliance weight: WHAT gets recorded for a conversation nobody
concluded, and that it goes through the same gate as any other case.

Run: ``python3 -m pytest modules/kyc/tests/test_kyc_missing_decision.py``.
"""
from __future__ import annotations

import json

from langchain_core.messages import ToolMessage

import kyc.persist_live as lp


def _tool(name: str, payload: dict) -> ToolMessage:
    return ToolMessage(content=json.dumps(payload), name=name, tool_call_id="1")


_UNDECIDED = {
    "recommendation": "escalate", "confidence_score": 0.0, "risk_rating": "unknown",
    "evidence_summary": "The review examined this case but produced no conclusion. Recorded for human "
                        "review so the customer is not lost.",
}


def _capture_calls(fn):
    """Run ``fn`` with the SQL layer stubbed, returning (result, [(statement, params), ...])."""
    import agent_framework.sql as afs
    calls = []

    def _stub(statement, *, warehouse_id, parameters=None, workspace_client=None, wait_timeout="30s"):
        calls.append((statement, parameters or []))
        return []

    original = afs.run_query
    afs.run_query = _stub
    try:
        return fn(), calls
    finally:
        afs.run_query = original


def _examined_conversation() -> list:
    """A conversation that ran the whole journey — the case that produced no verdict despite examining it."""
    good = {"status": "parsed", "extraction_quality": "good"}
    msgs = [_tool("parse_id_document", good), _tool("extract_proof_of_address", good)]
    for t in ("sanctions_check", "pep_screening", "news_search", "check_fraud",
              "check_sanctioned_country"):
        msgs.append(_tool(f"cat__gold__{t}", {"match_status": "no_match"}))
    msgs.append(_tool("score_risk", {"risk_band": "low", "scored_country_code": "NL"}))
    return msgs


def _written(calls, name):
    for stmt, params in calls:
        if "cdd_records" in stmt:
            return next(p["value"] for p in params if p["name"] == name)
    raise AssertionError("no cdd_records INSERT was issued")


def test_an_unconcluded_case_is_recorded_for_a_human_never_cleared():
    """``escalate`` is the truthful conclusion for a case nobody concluded — and it must not be able to
    become a straight-through ``clear`` on its way through the gate, however clean the evidence looks."""
    out, calls = _capture_calls(lambda: lp.persist_live_decision(
        catalog="c", warehouse_id="w", customer_id="KYC-LOST", segment="wealth",
        decision=_UNDECIDED, screens=[], messages=_examined_conversation(),
        customer_type="individual"))

    assert out["cdd_decision"] == "review"
    assert _written(calls, "cid") == "KYC-LOST"
    assert _written(calls, "reviewer"), "nobody owns the case — the whole point of recording it"
    # and the gate's own record exists, so a recovered case is as auditable as any other
    assert any("compliance_checks" in stmt for stmt, _ in calls)


def test_the_recovered_case_is_gated_on_the_real_evidence_not_on_the_recovery_values():
    """The recovery passes ``risk_rating="unknown"`` and confidence 0.0 because it has no opinion. Those must
    not become the recorded facts: the gate re-derives the depth from what the conversation established, so a
    case that scored ``low`` is recorded at simple diligence rather than mislabelled from a placeholder."""
    _out, calls = _capture_calls(lambda: lp.persist_live_decision(
        catalog="c", warehouse_id="w", customer_id="KYC-LOST", segment="wealth",
        decision=_UNDECIDED, screens=[], messages=_examined_conversation(),
        customer_type="individual"))
    assert _written(calls, "cdd_type") == "sdd"          # from the conversation's own score_risk
    assert _written(calls, "rec") == "review"


def test_a_conversation_that_established_nothing_still_records_the_customer():
    """Someone who stopped after the first message has established nothing — and is exactly the customer who
    must not be dropped. It records as the thinnest possible review rather than refusing to write."""
    out, calls = _capture_calls(lambda: lp.persist_live_decision(
        catalog="c", warehouse_id="w", customer_id="KYC-EARLY", segment="retail_sme",
        decision=_UNDECIDED, screens=[], messages=[], customer_type="individual"))
    assert out["cdd_decision"] == "review"
    assert _written(calls, "cdd_type") == "edd"          # unknown tier → deepest diligence (fail-closed)
    assert float(_written(calls, "conf")) == 0.050       # unexamined, not merely thin


def test_the_recovery_never_hides_a_designation_it_did_find():
    """A conversation can go quiet AFTER screening turned up a confirmed designation. The recovery must not
    launder that into an ordinary review — the gate's statutory block still ends the case."""
    out, _calls = _capture_calls(lambda: lp.persist_live_decision(
        catalog="c", warehouse_id="w", customer_id="KYC-SANC", segment="retail_sme",
        decision=_UNDECIDED,
        screens=[{"list_type": "sanctions", "match_status": "hit", "match_score": 1.0}],
        messages=_examined_conversation(), customer_type="individual"))
    assert out["cdd_decision"] == "fail"


def test_the_sweep_window_is_configurable_with_a_floor():
    """The window is policy, not a constant buried in a handler: a bank whose customers upload documents on a
    phone needs a longer one. The FLOOR exists because a sweep more eager than it records people who are
    still typing as abandoned, and a case in review is work a reviewer has to do."""
    from kyc.core.policy import (UNDECIDED_SWEEP_IDLE_MINUTES_DEFAULT,
                                 UNDECIDED_SWEEP_IDLE_MINUTES_FLOOR)
    assert UNDECIDED_SWEEP_IDLE_MINUTES_FLOOR >= 1
    assert UNDECIDED_SWEEP_IDLE_MINUTES_DEFAULT >= UNDECIDED_SWEEP_IDLE_MINUTES_FLOOR, \
        "the default window is below the floor the app enforces"


if __name__ == "__main__":
    import sys

    import pytest
    sys.exit(pytest.main([__file__, "-q"]))
