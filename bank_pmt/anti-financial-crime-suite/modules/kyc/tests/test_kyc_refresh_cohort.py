"""Unit tests for the event-driven refresh's pure pieces (no real Spark):
  * the consumer SEAM (event_refresh.refresh_on_alerts) fail-closed guards — refuse before touching
    Spark on a missing subject/reason (KYC-044 provenance);
  * persist_cohort_decisions row-building — that each cohort item's trigger provenance
    (screening/alert/risk-profile FK) and lifecycle-agnostic verdict → cdd_status derivation are
    threaded onto the row correctly (the shared tail of onboarding + refresh).

The Spark-bound cohort passes (rescore/screen/decide over a view) are exercised end-to-end by the
detector jobs on dev; here we lock the pure logic.

Run: ``python3 -m pytest modules/kyc/tests/test_kyc_refresh_cohort.py``.
"""
from __future__ import annotations

from decimal import Decimal as D

import pytest

from kyc.core.schemas import (
    CaseEvidence, RequiredEvidenceResult, IdentityResult, OwnershipResult, ScreenHit,
    SubjectConfirmation,
)
from kyc.core.policy import MANDATORY_SCREEN_TYPES
from kyc.orchestration import event_refresh
from kyc.orchestration import batch_onboard


class _ExplodingSpark:
    """Any attribute access means a fail-closed guard did NOT fire first — the test fails loud."""
    def __getattr__(self, name):
        raise AssertionError(f"Spark was touched (.{name}) — a guard did not fire first")


# ── consumer seam (refresh_on_alerts) — fail-closed on missing provenance ────────
def test_alert_seam_requires_customer_ids():
    with pytest.raises(ValueError, match="customer_ids"):
        event_refresh.refresh_on_alerts(_ExplodingSpark(), "cat", [], reason="suspicious pattern")


def test_alert_seam_requires_reason():
    with pytest.raises(ValueError, match="reason"):
        event_refresh.refresh_on_alerts(_ExplodingSpark(), "cat", ["CUST-1"], reason="")


# ── persist_cohort_decisions — threads trigger provenance + derives status set-wise ──
class _CapturedWrite(Exception):
    """Raised by the fake spark to capture the rows persist_cohort_decisions built, without a real write."""
    def __init__(self, rows):
        self.rows = rows


class _FakeSpark:
    """Captures the rows handed to createDataFrame (the set-based write payload) and short-circuits —
    lets us assert the row mapping without Spark. Any other attribute is an unexpected code path.

    The rows are zipped against the writer's OWN schema, so a test asserts on field names and stays
    correct when the column order changes."""
    def createDataFrame(self, rows, schema):  # noqa: N802 (Spark API name)
        names = [f.name for f in schema.fields]
        raise _CapturedWrite([dict(zip(names, row)) for row in rows])


def _input(cid, *, tier="low", screens=None, compliant=True, blocks=None,
           established=MANDATORY_SCREEN_TYPES):
    return CaseEvidence(customer_id=cid, segment="retail_sme",
                    identity=IdentityResult(True, True, True), screens=screens or [],
                    screens_established=frozenset(established),
                    required_evidence=RequiredEvidenceResult(compliant, blocks or []), ownership=OwnershipResult(),
                    risk_classification=tier,
                    subjects=(SubjectConfirmation(label="the country that was checked",
                                                 asserted="NL", confirmed="NL",
                                                 describes="score risk"),),
                    measured_confidence=D("1.000"))


def _clean_low(cid):
    return _input(cid)


def _sanctioned(cid):
    return _input(cid, screens=[ScreenHit("sanctions", "hit", exact_active=True)],
                  compliant=False, blocks=["sanctions screening not clear"])


def _capture(items, *, cdd_trigger_type="event_driven"):
    # Every item names the subject type it was reviewed as; these cases are all natural persons. Defaulted
    # here so each test states only what it is about, while the writer still refuses an item without one.
    items = [{"customer_type": "individual", **it} for it in items]
    try:
        batch_onboard.persist_cohort_decisions(_FakeSpark(), "cat", items,
                                               cdd_trigger_type=cdd_trigger_type)
    except _CapturedWrite as c:
        return c.rows
    raise AssertionError("persist_cohort_decisions did not reach the set-based write")


def test_cohort_write_threads_screening_provenance():
    rows = _capture([{"inp": _sanctioned("CUST-1"), "trigger_screening_id": "SCR-9",
                      "trigger_risk_profile_id": "RP-1"}])
    (r,) = rows
    assert r["cdd_trigger_type"] == "event_driven"   # from the caller, not hardcoded onboarding
    assert r["trigger_screening_id"] == "SCR-9"      # screening provenance pinned
    assert r["trigger_risk_profile_id"] == "RP-1"    # risk-profile pinned
    assert r["cdd_decision"] == "fail"               # exact-active sanctions → fail verdict
    # A 'fail' is NOT finished work. It is queued for a reviewer and its graph suspends at the human step,
    # exactly as a 'review' does, so the work stays open until somebody signs it. Recording it complete
    # claimed a sign-off that had not happened, and verify counted every such row as a review closed without
    # its disposition (24 of them on the dev catalog).
    assert r["cdd_status"] == "in_progress"


def test_cohort_write_threads_alert_provenance_and_review_status():
    # a clean wealth-style review would be in_progress; use a plain clear to check status mapping too
    rows = _capture([{"inp": _clean_low("CUST-2"), "trigger_alert_id": "ALERT-7",
                      "trigger_risk_profile_id": "RP-2"}])
    (r,) = rows
    assert r["trigger_alert_id"] == "ALERT-7"        # alert provenance pinned
    assert r["trigger_screening_id"] is None         # no screening id on this path
    assert r["cdd_decision"] == "clear"              # clean low → clear
    assert r["cdd_status"] == "complete"


def test_cohort_write_review_is_in_progress():
    # a medium-tier retail case is a review → cdd_status must be in_progress (not complete)
    inp = _input("CUST-3", tier="medium")
    rows = _capture([{"inp": inp, "trigger_risk_profile_id": "RP-3"}])
    (r,) = rows
    assert r["cdd_decision"] == "review"
    assert r["cdd_status"] == "in_progress"


def test_the_work_is_open_for_exactly_the_verdicts_that_reach_a_reviewer():
    """One question decides both: does a person still owe this case a decision?

    The lifecycle and the queue used to answer it from two different rules — the queue on
    ``REVIEWABLE_VERDICTS``, the status on ``verdict == "review"`` — so a 'fail' was queued for a reviewer,
    suspended at the human step, AND written as complete. Read from the same set here, so the two cannot
    drift apart again without this failing.
    """
    from kyc.review_work_list import REVIEWABLE_VERDICTS

    for inp, expected_verdict in ((_sanctioned("CUST-F"), "fail"),
                                  (_input("CUST-R", tier="medium"), "review"),
                                  (_clean_low("CUST-C"), "clear")):
        (r,) = _capture([{"inp": inp, "trigger_risk_profile_id": "RP-X"}])
        assert r["cdd_decision"] == expected_verdict
        owed = r["cdd_decision"] in REVIEWABLE_VERDICTS
        assert r["cdd_status"] == ("in_progress" if owed else "complete"), (
            f"a {expected_verdict!r} verdict is {'queued for' if owed else 'never routed to'} a reviewer, so "
            f"its work must be {'open' if owed else 'finished'}")
        # The completion TIMESTAMP has to agree with the status. Keyed on the verdict instead, a 'fail' was
        # written in_progress and stamped completed at the same time — and completed_at is what the review
        # interval counts FROM, so every reader of it believed the case closed.
        assert (r["_completed"] is None) is owed, (
            f"a {expected_verdict!r} verdict is recorded {r['cdd_status']!r} but its completion stamp is "
            f"{r['_completed']!r} — a row cannot be both open and finished")
        assert (r["_review_months"] is None) or not owed, (
            f"a {expected_verdict!r} verdict still owes a decision, so it has no completion to count the "
            f"next review interval from")
        # And it names the queue it went to. A confirmed sanctions fail resolves no LANE reviewer, so keying
        # the fallback on 'review' alone left it in the record and on nobody's desk.
        if owed:
            assert (r["reviewer"] or "").strip(), (
                f"a {expected_verdict!r} verdict needs a person but names no reviewer queue")


def test_the_verdict_row_carries_its_own_id_so_an_evidence_plan_can_reference_it():
    """The evidence plan is an FK to the verdict it explains, so the cdd_id must exist on the driver —
    not be minted inside the DataFrame where the caller cannot see it."""
    rows = _capture([{"inp": _clean_low("CUST-4"), "trigger_risk_profile_id": "RP-4"}])
    (r,) = rows
    assert r["cdd_id"]


def test_the_row_records_the_lane_and_subject_type_it_was_reviewed_as():
    """The lane and subject type decide which rules apply to a case, so they belong ON the decision.
    Joining the customer master for them exempts every applicant who is not in it yet — which at
    onboarding is all of them — so the lane and ownership invariants would pass by finding no rows."""
    rows = _capture([{"inp": _clean_low("CUST-5"), "customer_type": "legal_entity"}])
    (r,) = rows
    assert r["segment_reviewed"] == "retail_sme"
    assert r["customer_type_reviewed"] == "legal_entity"


def test_a_case_with_no_stated_subject_type_is_refused():
    """Neither default is safe — assuming a person exempts a company from the ownership rules, assuming a
    company fails every genuine person — so an unstated type must fail loud rather than pick one."""
    import pytest
    with pytest.raises(ValueError, match="customer_type"):
        batch_onboard.persist_cohort_decisions(_FakeSpark(), "cat", [{"inp": _clean_low("CUST-6")}],
                                               cdd_trigger_type="event_driven")


def test_cohort_write_empty_is_noop():
    # an empty cohort writes nothing (never reaches createDataFrame → no _CapturedWrite)
    out = batch_onboard.persist_cohort_decisions(_FakeSpark(), "cat", [],
                                                 cdd_trigger_type="event_driven")
    assert out == {"decisions": {}}


# ── an open review and a designation that lands during it ─────────────────────────
class _SqlRecorder:
    """Records the SQL a refresh issues, reporting an empty cohort so the run stops after the guard."""

    def __init__(self):
        self.statements = []

    def sql(self, statement):
        self.statements.append(statement)
        return self

    def collect(self):
        return []                    # empty cohort → refresh_cohort returns before touching anything else


def _guard_sql(*, supersede: bool) -> str:
    from kyc.orchestration.refresh_cohort import refresh_cohort
    rec = _SqlRecorder()
    out = refresh_cohort(rec, "cat", "kyc_event_cohort", score_trigger_type="manual",
                         rescore_reason="test", rescore=False, supersede_open_reviews=supersede)
    assert out == {"cohort": 0, "decisions": {}}
    return "\n".join(rec.statements)


def test_a_designation_supersedes_the_review_it_landed_during():
    """A reviewer assessing a file cannot have seen a designation added after they started, and the open-review
    anti-join would otherwise drop that customer entirely — so nobody tells the person deciding that the party
    in front of them is now designated. Superseding the open row lets a fresh review run."""
    sql = _guard_sql(supersede=True)
    assert "MERGE INTO" in sql and "'superseded'" in sql
    assert "cdd_status = 'in_progress'" in sql            # only an OPEN review is superseded
    assert sql.index("MERGE INTO") < sql.index("LEFT ANTI JOIN"), \
        "the supersede must run BEFORE the anti-join, or the customer is dropped anyway"


def test_an_ordinary_refresh_leaves_an_open_review_alone():
    """A tier move or an attribute change tells a reviewer nothing they would not reach anyway, so
    interrupting them discards their work for nothing. Only a trigger carrying unseen facts supersedes."""
    sql = _guard_sql(supersede=False)
    assert "superseded" not in sql
    assert "LEFT ANTI JOIN" in sql                        # still skips a customer with an open review


def _evidence_query() -> str:
    """The evidence-aggregation SQL a refresh issues, read from the source.

    Reached only after the agent has reviewed the cohort, so driving ``refresh_cohort`` to it would mean
    standing up the whole agent stack to assert on a string. The query is a literal in the module, so it is
    read from there — and asserting it is REACHED is the batch's job (it runs this path for real), while
    asserting the id lands on the row is ``persist_cohort_decisions``' contract, tested below.
    """
    import inspect

    from kyc.orchestration import refresh_cohort as rc
    src = inspect.getsource(rc.refresh_cohort)
    start = src.index("trigger_hit AS (")
    return src[start:src.index('""").collect()', start)]


def test_a_refresh_reads_back_the_hit_that_explains_it():
    """A refresh exists BECAUSE something changed, and its row must lead back to that. Pinning only the
    risk-profile records that a refresh happened while saying nothing about the designation behind it, which
    leaves an auditor unable to get from a list entry to the verdict it caused — the one direction the trigger
    columns serve. The hit is already in screening_checks: the refresh's own re-screen wrote it."""
    q = _evidence_query()
    assert "trigger_screening_id" in q, "the refresh never reads a screening id to pin"
    assert "match_status = 'hit'" in q, "the pin is not restricted to an actual hit"
    # the strongest finding is the one that explains the outcome, so sanctions outranks the softer lists
    assert "WHEN 'sanctions' THEN 1" in q, "the hit chosen to explain the refresh is not ranked"


def test_the_pinned_hit_is_a_customer_screen_not_a_transaction_one():
    """screening_checks holds transaction screens too. Pinning one on a CDD decision would point an auditor
    at an unrelated payment as the cause of an onboarding verdict."""
    assert "transaction_id IS NULL" in _evidence_query()


def test_a_refresh_that_found_no_hit_pins_no_screen():
    """A refresh can legitimately find nothing — a delisting, or a change that touched somebody else. There is
    no hit to point at, and a pin naming a row that does not explain the verdict is worse than none."""
    rows = _capture([{"inp": _clean_low("CUST-3"), "trigger_screening_id": None,
                      "trigger_risk_profile_id": "RP-3"}])
    (r,) = rows
    assert r["trigger_screening_id"] is None
    assert r["trigger_risk_profile_id"] == "RP-3"   # the refresh is still auditable via the profile


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-q"]))
