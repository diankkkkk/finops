"""Unit tests for the KYC gate — what it blocks and why, across all three lanes and every Risk Engine
tier, plus the fail-closed edges. No Spark, no model, no I/O.

Run: ``python3 -m pytest tests/test_kyc_gate.py`` (or ``python3 tests/test_kyc_gate.py``).
"""
from __future__ import annotations

import inspect
from decimal import Decimal as D

# `kyc` is importable via the editable install (`pip install -e modules/kyc`) — see README dev setup.
from kyc.core.schemas import (  # noqa: E402
    CaseEvidence, RequiredEvidenceResult, IdentityResult, OwnershipResult, ScreenHit,
    SubjectConfirmation,
)
from kyc.core.gate import apply_gate, resolve_verdict  # noqa: E402
from kyc.core.policy import CDD_TYPE_BY_TIER, MANDATORY_SCREEN_TYPES, lane  # noqa: E402


# ── fixtures ──────────────────────────────────────────────────────────────────
def _clean_identity():
    return IdentityResult(verified=True, document_present=True, address_verified=True)


def _all_present():
    return RequiredEvidenceResult(all_present=True, missing=[])


def _subject(asserted="NL", confirmed="NL", *, label="the country that was checked"):
    """One confirmed check subject. The baseline agrees, so a test states only its own disagreement."""
    return SubjectConfirmation(label=label, asserted=asserted, confirmed=confirmed,
                               describes="score risk")


def _input(segment, *, tier="low", screens=None, identity=None, ownership=None, required_evidence=None,
           established=MANDATORY_SCREEN_TYPES, subjects=None, measured_confidence=D("1.000")):
    """A case whose mandatory screens were all READ — the baseline is a properly screened customer.

    ``established`` is overridable so a test can describe a case where a screen's result was never seen.
    That is a different thing from a screen that came back clean, and the gate must treat it as such.

    ``subjects`` is what those checks were performed ON. The baseline carries one agreeing subject, since a
    case with none has had nothing confirmed and the gate refuses it — itself a test below.
    """
    return CaseEvidence(
        customer_id="CUST-TEST",
        segment=segment,
        identity=identity or _clean_identity(),
        screens=screens or [],
        screens_established=frozenset(established),
        required_evidence=required_evidence or _all_present(),
        ownership=ownership or OwnershipResult(),
        risk_classification=tier,
        subjects=(_subject(),) if subjects is None else tuple(subjects),
        measured_confidence=measured_confidence,
    )


def _verdict(ev: CaseEvidence, proposal: str | None = None):
    """The persisted verdict and the gate result behind it — what a caller writes to cdd_records."""
    gate = apply_gate(ev)
    verdict, _overrode = resolve_verdict(proposal, gate)
    return verdict, gate


# ── the verdict is lifecycle-agnostic ──────────────────────────────────────────
def test_verdict_is_lifecycle_agnostic():
    # The gate reads evidence, not calendars: it knows nothing about whether this is an onboarding or a
    # periodic review. The SAME evidence yields the SAME verdict either way — the lifecycle ACTION
    # (onboard vs retain, reject vs exit) is derived downstream, never here.
    clean_low = _input("retail_sme", tier="low")
    assert _verdict(clean_low)[0] == "clear"     # onboarding: onboard | review: retain
    from kyc.core.schemas import ScreenHit
    sanc = _input("retail_sme", tier="low")
    sanc.screens.append(ScreenHit("sanctions", "hit", exact_active=True))
    assert _verdict(sanc)[0] == "fail"           # onboarding: reject | review: exit


# ── retail_sme: the only auto-onboard lane ─────────────────────────────────────
def test_retail_clean_low_risk_onboards():
    v, d = _verdict(_input("retail_sme", tier="low"))
    assert v == "clear"
    assert d.cdd_type == "sdd"           # low → SDD (AMLR Art. 33)
    assert d.routed_to is None


def test_a_screen_nobody_read_is_not_a_clean_screen():
    """``screens`` carries HITS only, so an empty list means both "screened, nothing found" and "we never
    saw what screening found". Reading the second as the first is how a designated customer passes a gate
    that never saw the designation — so the gate requires each mandatory screen to have been ESTABLISHED,
    whatever the caller's hit list looks like. Fail-closed: the field defaults to empty, so a caller that
    omits it is blocked rather than cleared.
    """
    # every mandatory screen missing, otherwise a textbook straight-through case
    v, d = _verdict(_input("retail_sme", established=frozenset()))
    assert v == "review"
    for t in MANDATORY_SCREEN_TYPES:
        assert any(f"{t} screening result not established" in r for r in d.block_reasons), \
            f"the gate did not say the {t} screen was unestablished"

    # one missing is enough, and the reason names which
    for missing in MANDATORY_SCREEN_TYPES:
        v, d = _verdict(_input("retail_sme", established=MANDATORY_SCREEN_TYPES - {missing}))
        assert v == "review", f"a case with no {missing} screening result straight-throughed"
        assert any(f"{missing} screening result not established" in r for r in d.block_reasons)

    # unknown screen types cannot substitute for a mandatory one
    v, _ = _verdict(_input("retail_sme", established=frozenset({"astrology", "vibes"})))
    assert v == "review"

    # and the default is empty, so forgetting the field blocks rather than clears
    bare = CaseEvidence(customer_id="C", segment="retail_sme", identity=_clean_identity(),
                        screens=[], required_evidence=_all_present(), risk_classification="low")
    assert resolve_verdict("onboard", apply_gate(bare))[0] == "review"


def test_a_check_performed_on_an_unconfirmed_subject_cannot_authorise_anything():
    """A check answers a question about a subject, and the subject is a value the review chose. The gate sees
    the answer, never the question — so a check run on the WRONG subject is indistinguishable from a clean
    one: screening a misspelt name finds nothing, and nothing found reads as nothing there. Confirming each
    subject against a value established independently is what keeps the review's own choice off the
    automated-approval path. Fail-closed: a subject nothing could confirm blocks, exactly as a contradicted
    one does — both mean nobody knows who was checked.

    Stated over SUBJECTS rather than over the country, because the country was only ever one instance. A
    subject added later is confirmed by the same rule and covered by this test with no edit.
    """
    # it agrees → the check stands
    assert _verdict(_input("retail_sme", subjects=[_subject("NL", "NL")]))[0] == "clear"

    # it disagrees → a human decides, and the reason names both values
    v, d = _verdict(_input("retail_sme", subjects=[_subject("NL", "SY")]))
    assert v == "review"
    assert any("NL" in r and "SY" in r for r in d.block_reasons)

    # nothing could confirm it → blocked, not trusted
    v, d = _verdict(_input("retail_sme", subjects=[_subject("NL", None)]))
    assert v == "review"
    assert any("could not be independently confirmed" in r for r in d.block_reasons)

    # the check ran with no readable subject → blocked
    v, d = _verdict(_input("retail_sme", subjects=[_subject(None, "NL")]))
    assert v == "review"
    assert any("is unknown" in r and "no established subject" in r for r in d.block_reasons)

    # case differences and padding are not disagreements
    assert _verdict(_input("retail_sme", subjects=[_subject(" nl ", "NL")]))[0] == "clear"

    # ONE bad subject among good ones still blocks — every check has to have been performed on this customer
    v, d = _verdict(_input("retail_sme", subjects=[
        _subject("NL", "NL"),
        _subject("VICTOR PETROFF", "PETROV VIKTOR", label="the name that was checked")]))
    assert v == "review"
    assert any("PETROFF" in r for r in d.block_reasons)

    # and the default is empty, so a case that confirmed no subject at all is blocked rather than cleared
    bare = CaseEvidence(customer_id="C", segment="retail_sme", identity=_clean_identity(),
                        screens=[], screens_established=MANDATORY_SCREEN_TYPES,
                        required_evidence=_all_present(), risk_classification="low")
    gate = apply_gate(bare)
    assert resolve_verdict("onboard", gate)[0] == "review"
    assert any("no check subject was confirmed" in r for r in gate.block_reasons)


def test_an_unmeasured_confidence_does_not_pass_its_own_threshold():
    """The threshold comparison is "below blocks", so an unmeasured case must land BELOW it. Landing exactly
    on it let "nobody measured this" read as "measured, and good enough" — every production caller does
    measure, so this never fired, but a new caller that forgot would have been cleared rather than blocked.
    """
    v, d = _verdict(_input("retail_sme", measured_confidence=None))
    assert v == "review"
    assert any("confidence" in r for r in d.block_reasons)
    # and a measured value at the threshold still passes — the change is about absence, not strictness
    from kyc.core.policy import lane
    at_threshold = D(str(lane("retail_sme")["confidence_threshold"]))
    assert _verdict(_input("retail_sme", measured_confidence=at_threshold))[0] == "clear"


def test_retail_medium_risk_escalates():
    v, d = _verdict(_input("retail_sme", tier="medium"))
    assert v == "review"
    assert d.cdd_type == "cdd"


def test_retail_high_risk_escalates_edd():
    v, d = _verdict(_input("retail_sme", tier="high"))
    assert v == "review"
    assert d.cdd_type == "edd"


# ── wealth & corporate: ALWAYS escalate, even when clean ─────────────
def test_wealth_clean_low_risk_still_escalates_to_advisor():
    v, d = _verdict(_input("wealth", tier="low"))
    assert v == "review"
    assert d.routed_to == "advisor"
    assert d.block_reasons                     # never empty on review


def test_corporate_clean_low_risk_still_escalates_to_analyst():
    v, d = _verdict(_input("corporate", tier="low", ownership=OwnershipResult(ubo_resolved=True)))
    assert v == "review"
    assert d.routed_to == "analyst"


# ── reject: confirmed active sanctions match is the one auto-reject ────────────
def test_confirmed_sanctions_match_rejects():
    hit = ScreenHit(screen_type="sanctions", status="hit", exact_active=True)
    v, d = _verdict(_input("retail_sme", tier="low", screens=[hit]))
    assert v == "fail"
    assert "sanctions" in d.block_reasons[0]


def test_sanctions_near_miss_does_not_reject():
    # a non-exact/non-active sanctions hit is a review signal, not an auto-reject
    hit = ScreenHit(screen_type="sanctions", status="hit", exact_active=False)
    v, d = _verdict(_input("retail_sme", tier="low", screens=[hit]))
    assert v == "review"


# ── escalate signals ───────────────────────────────────────────────────────────
def test_pep_hit_escalates():
    hit = ScreenHit(screen_type="pep", status="hit")
    v, d = _verdict(_input("retail_sme", tier="low", screens=[hit]))
    assert v == "review"
    assert any("pep" in r for r in d.block_reasons)


def test_unresolved_ubo_escalates():
    own = OwnershipResult(ubo_resolved=False, unresolved_reason="nominee shareholders")
    v, d = _verdict(_input("corporate", tier="low", ownership=own))
    assert v == "review"
    assert any("beneficial ownership" in r for r in d.block_reasons)


# ── fail-closed edges ───────────────────────────────────────────────────────────
def test_unverified_identity_never_onboards():
    idy = IdentityResult(verified=False, document_present=True, address_verified=True)
    v, d = _verdict(_input("retail_sme", tier="low", identity=idy))
    assert v == "review"
    assert any("identity" in r for r in d.block_reasons)


def test_missing_document_is_in_progress_not_pass():
    idy = IdentityResult(verified=False, document_present=False, address_verified=False)
    v, d = _verdict(_input("retail_sme", tier="low", identity=idy))
    assert v == "review"
    assert any("not yet provided" in r for r in d.block_reasons)


def test_unscored_risk_never_onboards():
    # risk_classification None (thin file / Risk Engine hasn't scored) → fail-closed
    inp = CaseEvidence(
        customer_id="CUST-TEST", segment="retail_sme", identity=_clean_identity(),
        screens=[], required_evidence=_all_present(), risk_classification=None,
    )
    v, d = _verdict(inp)
    assert v == "review"
    assert d.cdd_type == "edd"            # unknown tier → deepest diligence (fail-closed)
    assert any("not yet scored" in r for r in d.block_reasons)


def test_missing_required_evidence_blocks_onboard():
    blocked = RequiredEvidenceResult(all_present=False, missing=["source of wealth not documented"])
    v, d = _verdict(_input("retail_sme", tier="low", required_evidence=blocked))
    assert v == "review"
    assert "source of wealth not documented" in d.block_reasons


def test_cdd_type_mapping_is_exhaustive():
    # every tier the Risk Engine can emit maps to a CDD depth
    for tier in ("low", "medium", "substantial", "high"):
        assert tier in CDD_TYPE_BY_TIER
    assert CDD_TYPE_BY_TIER["substantial"] == "edd"


def test_a_screening_hit_floors_the_depth_at_enhanced_whatever_the_tier_says():
    """The tier is a weighted composite, so one flag can be diluted by everything else scoring clean — a
    sanctioned customer genuinely returns 'low' when nothing else about them is unusual. Depth is not a
    composite: a designation or a PEP relationship is an AMLR Arts. 34-41 trigger in its own right, so a
    rejected party must never be recorded at simple due diligence."""
    sanctioned_v, sanctioned = _verdict(_input("retail_sme", tier="low", screens=[
        ScreenHit("sanctions", "hit", exact_active=True)]))
    assert sanctioned_v == "fail" and sanctioned.cdd_type == "edd"

    pep_v, pep = _verdict(_input("retail_sme", tier="low", screens=[ScreenHit("pep", "hit")]))
    assert pep_v == "review" and pep.cdd_type == "edd"

    # a clean file still follows the tier — the floor only ever deepens, never lightens
    assert _verdict(_input("retail_sme", tier="low"))[1].cdd_type == "sdd"
    assert _verdict(_input("retail_sme", tier="medium"))[1].cdd_type == "cdd"
    # and a non-EDD-triggering hit leaves the tier's depth alone (it still escalates for review)
    country_v, country = _verdict(_input("retail_sme", tier="low",
                                         screens=[ScreenHit("country", "hit")]))
    assert country_v == "review" and country.cdd_type == "sdd"


# ── bounded agency: the review decides, the gate can only refuse ───────────────
def test_a_clean_retail_case_keeps_the_reviews_own_conclusion():
    """KYC-011 zero manual touch. On a case the gate passes, the review's onboard STANDS — it is not
    replaced by a rule's verdict, which is the whole difference between agency and narration."""
    v, gate = _verdict(_input("retail_sme", tier="low"), "onboard")
    assert gate.result == "pass"
    assert v == "clear"
    assert resolve_verdict("onboard", gate) == ("clear", False)   # nothing was refused


def test_the_gate_refuses_an_onboard_it_cannot_support():
    """The one thing the gate exists for. The refusal is recorded so a drifting prompt is visible."""
    v, gate = _verdict(_input("wealth", tier="low"), "onboard")   # KYC-012: wealth is never STP
    assert gate.result == "block"
    assert (v, True) == resolve_verdict("onboard", gate)
    assert v == "review" and gate.block_reasons


def test_the_gate_never_overrides_caution():
    """An escalate always stands, on a passing gate as much as a blocking one — so a review uneasy about a
    case no rule flagged always has somewhere to go, and is never pulled back to straight-through."""
    _v, passing = _verdict(_input("retail_sme", tier="low"))
    assert passing.result == "pass"
    assert resolve_verdict("escalate", passing) == ("review", False)
    _v2, blocking = _verdict(_input("wealth", tier="low"))
    assert blocking.result == "block"
    assert resolve_verdict("escalate", blocking) == ("review", False)


def test_a_review_cannot_reject_a_customer_by_itself():
    """Refusing a customer is an adverse action against them, not a cautious one: an automated decision
    with legal effect (GDPR Art. 22), and AMLR Art. 21 makes inability-to-complete-CDD a human judgement.
    So a reject becomes a review with the case made to a human — recorded as refused, so the reviewer sees
    the review wanted to reject and reads its reasons. Caught live: a customer was auto-rejected for an
    unreadable ID scan and an unresolved UBO, with no designation and no human."""
    thin = _input("corporate", tier="low", ownership=OwnershipResult(ubo_resolved=False))
    gate = apply_gate(thin)
    assert gate.block_kind == "human_review"
    assert resolve_verdict("reject", gate) == ("review", True)
    # and on a gate that passed, a reject is still not the review's to execute
    _v, passing = _verdict(_input("retail_sme", tier="low"))
    assert resolve_verdict("reject", passing) == ("review", True)


def test_only_a_statutory_block_ends_a_case_adversely():
    """The one place law leaves no discretion, so the one place a machine may refuse outright."""
    sanctioned = _input("retail_sme", tier="low",
                        screens=[ScreenHit("sanctions", "hit", exact_active=True)])
    assert resolve_verdict("reject", apply_gate(sanctioned))[0] == "fail"
    # every other adverse route goes to a human
    for ev in (_input("retail_sme", tier="low"),
               _input("wealth", tier="low"),
               _input("corporate", tier="low", ownership=OwnershipResult(ubo_resolved=False))):
        for proposal in ("reject", "escalate", "onboard", None, "gibberish"):
            verdict, _blocked = resolve_verdict(proposal, apply_gate(ev))
            assert verdict != "fail", f"{proposal} on {ev.segment} reached fail without a designation"


def test_a_re_review_may_not_clear_on_its_own():
    """Once a human has sent a case back for more evidence, the next machine pass cannot clear it alone.

    The reviewer's request is free text the gate cannot fully read, so a second pass passing the gate does not
    prove the specific doubt was answered. So a re-review 'clear' becomes a 'review' and returns to the person.
    A more-cautious verdict (review, fail) already stands, so it is left alone — the rule only ever adds
    caution. And it fires ONLY on a re-review, so a first pass still clears normally: no straight-through
    processing is lost.
    """
    from kyc.core.gate import verdict_after_re_review

    # A re-review cannot clear by itself; it goes back to the person.
    assert verdict_after_re_review("clear", is_re_review=True) == "review"
    # A more-cautious verdict is untouched — the rule only ever tightens.
    assert verdict_after_re_review("review", is_re_review=True) == "review"
    assert verdict_after_re_review("fail", is_re_review=True) == "fail"
    # A FIRST pass is untouched, so straight-through processing survives.
    assert verdict_after_re_review("clear", is_re_review=False) == "clear"


def test_a_statutory_block_ends_the_case_whatever_the_review_concluded():
    """AMLR forbids the relationship, so there is nothing for a human to weigh and no conclusion can
    carry it — including a review that wanted to onboard, which is recorded as refused."""
    sanctioned = _input("retail_sme", tier="low",
                        screens=[ScreenHit("sanctions", "hit", exact_active=True)])
    gate = apply_gate(sanctioned)
    assert gate.block_kind == "statutory"
    assert resolve_verdict("onboard", gate) == ("fail", True)
    assert resolve_verdict("escalate", gate) == ("fail", True)
    assert resolve_verdict("reject", gate) == ("fail", False)     # it agreed; nothing was refused


def test_an_unreadable_conclusion_never_straight_throughs():
    """Fail-closed. A review whose conclusion cannot be read has learned something (that it is unusable),
    so it escalates — distinct from a caller that never consults one."""
    _v, passing = _verdict(_input("retail_sme", tier="low"))
    assert resolve_verdict("maybe?", passing) == ("review", True)
    assert resolve_verdict("", passing) == ("review", True)
    # a caller supplying no conclusion at all is not the same thing: the gate's own outcome is the verdict
    assert resolve_verdict(None, passing) == ("clear", False)


def test_a_cleared_customer_is_always_at_simple_depth():
    """The two invariants have to be consistent: anything that deepens the depth also escalates, so no
    'clear' verdict can carry a cdd/edd label."""
    for tier in ("low", "medium", "substantial", "high"):
        for screens in ([], [ScreenHit("pep", "hit")], [ScreenHit("country", "hit")],
                        [ScreenHit("sanctions", "hit", exact_active=True)]):
            v, d = _verdict(_input("retail_sme", tier=tier, screens=screens))
            if v == "clear":
                assert d.cdd_type == "sdd", f"a clear at {tier} with {screens} was labelled {d.cdd_type}"


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"pass  {fn.__name__}")
    print(f"\nALL {len(fns)} TESTS PASSED")


def test_the_confidence_calibration_is_configuration_not_code():
    """How much each gap in a file costs its confidence decides how thin a file may be and still be onboarded
    automatically — the straight-through rate, expressed as a calibration. That is a bank's risk-appetite
    judgement, so it lives with the other tunables rather than inside the control that applies it."""
    from kyc.core import gate as gate_mod
    from kyc.core.policy import CONFIDENCE_DEDUCTIONS, CONFIDENCE_FLOOR

    src = inspect.getsource(gate_mod)
    assert "_DEDUCTION_" not in src, "the gate still defines its own deductions"
    assert 'Decimal("0.400")' not in src, "a calibration figure is hardcoded in the gate"

    # every deduction the measure applies is a named entry, so changing one is a config edit
    for key in ("no_identity_document", "identity_unverified", "no_risk_tier", "ubo_unresolved",
                "per_screening_hit", "evidence_unchecked"):
        assert key in CONFIDENCE_DEDUCTIONS
    assert CONFIDENCE_FLOOR < D(str(lane("retail_sme")["confidence_threshold"])), \
        "the floor is at or above a lane threshold — every case would clear it whatever its evidence"


def test_a_nonsense_calibration_refuses_to_load():
    """Fail loud at import, not at the first customer: a deduction outside 0-1 is not a deduction, and a floor
    at or above the lane threshold silently makes the straight-through rate 100%."""
    from kyc.core.policy import _validate_confidence_calibration
    import kyc.core.policy as pol

    original = dict(pol.CONFIDENCE_DEDUCTIONS)
    try:
        pol.CONFIDENCE_DEDUCTIONS["per_screening_hit"] = D("1.4")
        try:
            _validate_confidence_calibration()
            raise AssertionError("a deduction above 1 was accepted")
        except ValueError as exc:
            assert "per_screening_hit" in str(exc)
    finally:
        pol.CONFIDENCE_DEDUCTIONS.clear()
        pol.CONFIDENCE_DEDUCTIONS.update(original)
