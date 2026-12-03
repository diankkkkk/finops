"""Unit tests for the KYC persist layer's FAIL-CLOSED guards — that a write refuses (raises) on a
missing mandatory field BEFORE touching Delta. No real Spark: a sentinel spark object explodes if
any writer reaches a Spark call, proving the guard fires first (record nothing over a bad row).

Run: ``python3 -m pytest tests/test_kyc_persist.py`` (or ``python3 tests/test_kyc_persist.py``).
"""
from __future__ import annotations

# `kyc` is importable via the editable install (`pip install -e modules/kyc`) — see README dev setup.
from kyc import persist_batch as persist  # noqa: E402
from kyc.core.schemas import (  # noqa: E402
    GateResult, CaseEvidence, RequiredEvidenceResult, IdentityResult, ScreenHit,
)
from decimal import Decimal as D  # noqa: E402


class _ExplodingSpark:
    """Any attribute access means a guard failed to fire first — the test fails loud."""
    def __getattr__(self, name):
        raise AssertionError(f"Spark was touched (.{name}) — a fail-closed guard did NOT fire first")


SPARK = _ExplodingSpark()
CAT = "afc_suite_dev_test"


def _raises(fn):
    try:
        fn()
    except ValueError:
        return True
    except AssertionError:
        raise
    return False


# ── documents ───────────────────────────────────────────────────────────────
def test_document_requires_customer_id():
    assert _raises(lambda: persist.write_document(
        SPARK, CAT, customer_id="", document_type="passport", document_path="/v/x.png"))


def test_document_requires_path():
    assert _raises(lambda: persist.write_document(
        SPARK, CAT, customer_id="C1", document_type="passport", document_path=""))


# ── identity verification ─────────────────────────────────────────────────────
def test_identity_bad_outcome_refuses():
    assert _raises(lambda: persist.write_identity_verification(
        SPARK, CAT, customer_id="C1", document_type="passport",
        verification_outcome="maybe", verification_source="document_ai"))


def test_identity_bad_source_refuses():
    assert _raises(lambda: persist.write_identity_verification(
        SPARK, CAT, customer_id="C1", document_type="passport",
        verification_outcome="verified", verification_source="ouija"))


# ── screening_checks ────────────────────────────────────────────────────────
def test_screen_unknown_list_type_refuses():
    bad = ScreenHit(screen_type="astrology", status="hit")  # type: ignore[arg-type]
    assert _raises(lambda: persist.write_screening_check(SPARK, CAT, customer_id="C1", hit=bad))


def test_screen_requires_customer():
    hit = ScreenHit(screen_type="sanctions", status="no_match")
    assert _raises(lambda: persist.write_screening_check(SPARK, CAT, customer_id="", hit=hit))


def _screen_row(**over):
    return {"customer_id": "C1", "list_type": "sanctions", "match_status": "no_match",
            "matched_entry_id": None, "match_score": None, "screened_against_version": None, **over}


def test_batch_screens_refuse_an_unclassifiable_result():
    """A screen whose result cannot be classified must never be written as a pass — the whole batch of
    rows is refused before any of it reaches Delta."""
    assert _raises(lambda: persist.write_screening_checks_batch(
        SPARK, CAT, [_screen_row(), _screen_row(list_type="astrology")]))
    assert _raises(lambda: persist.write_screening_checks_batch(
        SPARK, CAT, [_screen_row(match_status="probably_fine")]))
    assert _raises(lambda: persist.write_screening_checks_batch(
        SPARK, CAT, [_screen_row(customer_id="")]))


def test_batch_screens_are_a_no_op_when_nothing_was_screened():
    """A review that ran no screens writes no rows — and must not touch Spark to discover that."""
    persist.write_screening_checks_batch(SPARK, CAT, [])


# ── cdd_records (the decision) ─────────────────────────────────────────────────
def _inp():
    return CaseEvidence(customer_id="C1", segment="retail_sme",
                    identity=IdentityResult(True, True, True), screens=[],
                    required_evidence=RequiredEvidenceResult(True, []), risk_classification="low")


def test_cdd_review_without_reasons_refuses():
    # a review with no reasons is unauditable → fail closed
    gate = GateResult(result="block", block_kind="human_review", cdd_type="cdd",
                      confidence=D("0.4"), block_reasons=[])
    assert _raises(lambda: persist.write_cdd_record(SPARK, CAT, _inp(), gate, "review"))


def test_cdd_bad_type_refuses():
    gate = GateResult(result="pass", cdd_type="ultra", confidence=D("0.9"),  # type: ignore[arg-type]
                      pass_basis="ok")
    assert _raises(lambda: persist.write_cdd_record(SPARK, CAT, _inp(), gate, "clear"))


# ── beneficial owners / verifications / ownership ──────────────────────────────
def test_bo_bad_control_type_refuses():
    assert _raises(lambda: persist.write_beneficial_owner(
        SPARK, CAT, beneficial_owner_id="B1", legal_entity_customer_id="C1",
        full_name="Jane Roe", control_type="sideways"))


def test_bo_verification_discrepancy_needs_details():
    assert _raises(lambda: persist.write_bo_verification(
        SPARK, CAT, beneficial_owner_id="B1", verification_method="public_register",
        verification_outcome="discrepancy_found", discrepancy_details=None))


def test_ownership_edges_empty_refuses():
    assert _raises(lambda: persist.write_ownership_edges(
        SPARK, CAT, legal_entity_customer_id="C1", edges=[]))


def test_relationship_bad_type_refuses():
    assert _raises(lambda: persist.write_relationship(
        SPARK, CAT, customer_id_1="C1", customer_id_2="C2", relationship_type="frenemy"))


# ── audit.compliance_checks — the gate's own record (GOV-005) ──────────────────
def test_compliance_check_bad_result_refuses():
    assert _raises(lambda: persist.write_compliance_checks_batch(
        SPARK, CAT, [{"customer_id": "C1", "check_result": "maybe"}]))


def test_compliance_check_needs_the_customer_it_judged():
    assert _raises(lambda: persist.write_compliance_checks_batch(
        SPARK, CAT, [{"customer_id": "", "check_result": "pass"}]))


def test_a_blocked_check_must_state_its_reason():
    # an unexplained refusal is not auditable (AMLR Art. 77) — fail closed before touching Delta
    assert _raises(lambda: persist.write_compliance_checks_batch(
        SPARK, CAT, [{"customer_id": "C1", "check_result": "block", "block_reason": "  "}]))


def test_no_checks_is_a_no_op_not_a_write():
    # an empty list must not reach Spark — the exploding sentinel proves it
    persist.write_compliance_checks_batch(SPARK, CAT, [])


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"pass  {fn.__name__}")
    print(f"\nALL {len(fns)} TESTS PASSED")
