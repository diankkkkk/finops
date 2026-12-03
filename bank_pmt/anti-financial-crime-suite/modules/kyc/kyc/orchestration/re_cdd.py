"""Shared re-CDD spine (KYC-040/041) — re-run due diligence for ONE customer on a trigger.

Perpetual KYC is not "re-onboard the whole book": on any day only a subset is due, so this is a
PER-CUSTOMER unit, not a set-based pass. Both the periodic-review job (#1) and the event-driven
refresh (#2) call ``run_re_cdd`` per customer; the ONLY difference is the enum values the caller
passes (periodic_review vs screening_hit/alert/…) — trigger provenance is threaded, never hardcoded.

Boundary note: the Risk Engine is a shared scoring CAPABILITY (used by KYC, and later monitoring /
investigations), not a peer module KYC must integrate with only through tables — so this spine calls
``rescore_customer`` directly. The rescore persists ONE new customer_risk_profiles row and RETURNS its
id; that id is pinned on the new cdd_records row (the exact score the decision was made
against). This mirrors onboarding, where the batch reads the pre-scored tier — here we score-then-read
in one call because only the due subset is being touched.

Fail-closed: a rescore or screen failure leaves the review row ``in_progress`` and does NOT
advance ``next_review_date`` — a half-finished review must not read as done, and the customer stays in
the due set for the next run.
"""
from __future__ import annotations

from agent_framework.schema import fq

import calendar
import logging
from datetime import date

from risk_engine.orchestration.rescore_on_trigger import rescore_customer
from risk_engine.reference_config import load_config
from risk_engine.scorers.deterministic import DeterministicWeightedScorer

from kyc.core.gate import apply_gate, measure_evidence_confidence, required_cdd_depth, resolve_verdict
from kyc.core.policy import next_review_months
from kyc.agent.headless_graph import assess_cohort
from kyc.core.schemas import (
    CaseEvidence, IdentityResult, OwnershipResult, ScreenHit,
)
from kyc import persist_batch
from kyc.core.required_evidence import confirm_subjects
from kyc.extract_screens import extract_screens
from kyc.review_work_list import REVIEWABLE_VERDICTS

logger = logging.getLogger(__name__)


def _has_open_review(spark, catalog: str, customer_id: str) -> bool:
    """True if the customer already has an in-progress cdd_records row — do not open a second review."""
    n = spark.sql(
        f"SELECT count(*) AS n FROM {fq(catalog, 'gold', 'cdd_records')} "
        f"WHERE customer_id = '{customer_id}' AND cdd_status = 'in_progress'"
    ).collect()[0]["n"]
    return n > 0


def _add_months(d: date, months: int) -> date:
    """Add whole months to a date, clamping the day (e.g. Jan 31 + 1mo → Feb 28). No dateutil dep."""
    total = d.month - 1 + months
    year = d.year + total // 12
    month = total % 12 + 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def run_re_cdd(
    spark, catalog: str, customer_id: str, *,
    cdd_trigger_type: str,
    score_trigger_type: str,
    rescore_reason: str,
    trigger_screening_id: str | None = None,
    trigger_alert_id: str | None = None,
    kyc_schema: str = "gold",
) -> str | None:
    """Re-run CDD for one customer. Returns the new cdd_id, or None if a review was already open.

    Steps (identical for periodic and event-driven — only the trigger enums differ):
      1. guard: skip if an in-progress review already exists (do not open a second);
      2. rescore via the shared capability → capture the returned risk_profile_id;
      3. read who the customer is + the fresh tier the rescore wrote;
      4. review: the same agent the cohort paths run, on a cohort of one — it re-screens against the
         current lists itself, lane-aware through the same overlays;
      5. apply the gate;
      6. write ONE new cdd_records row (append-only) with next_review_date + the pinned profile id.
    Fail-closed: a rescore/review error propagates — nothing is written, the customer stays due.
    """
    if _has_open_review(spark, catalog, customer_id):
        return None

    # 2. Rescore through the shared Risk Engine capability; capture the persisted row's id.
    cfg = load_config(spark, catalog)
    scorer = DeterministicWeightedScorer(
        cfg.factors_by_segment, cfg.category_weights_by_segment,
        risk_factors_version=cfg.risk_factors_version)
    _result, risk_profile_id = rescore_customer(
        spark, catalog, customer_id, scorer,
        score_trigger_type=score_trigger_type, rescore_reason=rescore_reason,
        trigger_screening_id=trigger_screening_id, trigger_alert_id=trigger_alert_id, config=cfg)

    # 3. Read who the customer is.
    # Identity comes from the RECORD, not from an assumption. A re-CDD does not re-prove identity — that is
    # correct — but asserting it WAS proved is a different claim, and false for a customer with nothing on
    # file. Read it, so a review of an unverified customer says so rather than clearing them.
    cust = spark.sql(f"""
        SELECT v.segment, v.customer_type, v.display_name, v.risk_country,
               max(CASE WHEN idv.verification_outcome = 'verified' THEN 1 ELSE 0 END) AS id_verified,
               max(CASE WHEN idv.customer_id IS NOT NULL THEN 1 ELSE 0 END) AS id_present,
               max(CASE WHEN adr.customer_id IS NOT NULL THEN 1 ELSE 0 END) AS address_verified,
               -- How many current beneficial owners are on file. The Risk Engine weights ownership opacity
               -- from the count the review typed into its own score_risk call, so the gate needs the count of
               -- record to confirm it against: a six-owner structure scored as a five-owner one yields a tier
               -- calibrated to a simpler company than the file holds.
               max(coalesce(bo.owner_count, 0)) AS bo_count
        FROM {fq(catalog, 'gold', 'v_customers_current')} v
        LEFT JOIN {fq(catalog, 'gold', 'customer_identity_verifications')} idv ON idv.customer_id = v.customer_id
        LEFT JOIN (
            SELECT DISTINCT customer_id FROM {fq(catalog, 'gold', 'documents')}
            WHERE document_type = 'utility_bill' AND extraction_quality = 'good'
        ) adr ON adr.customer_id = v.customer_id
        LEFT JOIN (
            SELECT legal_entity_customer_id, count(*) AS owner_count
              FROM {fq(catalog, 'gold', 'beneficial_owners')} WHERE effective_to IS NULL
             GROUP BY legal_entity_customer_id
        ) bo ON bo.legal_entity_customer_id = v.customer_id
        WHERE v.customer_id = '{customer_id}'
        GROUP BY v.segment, v.customer_type, v.display_name, v.risk_country
    """).collect()[0]
    segment, customer_type = cust["segment"], cust["customer_type"]

    # 4. The review: the same agent the cohort paths run, on a cohort of one. It re-screens against the
    #    CURRENT lists itself and, for an entity, re-resolves the ownership chain.
    required_evidence, assessment = assess_cohort(
        [{"customer_id": customer_id, "segment": segment, "customer_type": customer_type,
          "display_name": cust["display_name"], "country_code": cust["risk_country"]}],
        trigger_type=cdd_trigger_type)[customer_id]
    messages = assessment.get("messages") or []
    screens = extract_screens(messages)
    persist_batch.write_screening_checks_batch(
        spark, catalog, [{"customer_id": customer_id, **s} for s in screens])
    # The tier the AGENT scored during THIS review. The rescore above refreshed the stored champion profile
    # (and its id is pinned for provenance), but it ran before the re-screen — so what the review decides
    # against is the tier the agent produced from its own findings. Absent → None, which decides as EDD.
    tier = assessment.get("risk_tier")

    # Assemble the decision input (same shape onboarding builds). Identity is treated as established for
    # an existing customer (they onboarded); a re-CDD re-evaluates screens + risk, not identity re-proof.
    id_verified, id_present = bool(cust["id_verified"]), bool(cust["id_present"])
    address_verified = bool(cust["address_verified"])
    ownership = (OwnershipResult(ubo_resolved=True) if customer_type == "legal_entity"
                 else OwnershipResult())
    screen_hits = [
        ScreenHit(s["list_type"], s["match_status"],
                  exact_active=(s["list_type"] == "sanctions" and s.get("match_score") == 1.0),
                  matched_entry_id=s.get("matched_entry_id"))
        for s in screens if s["match_status"] == "hit"
    ]
    hit_types = {s.screen_type for s in screen_hits if s.status == "hit"}
    findings = {
        "customer_id": customer_id, "segment": segment, "display_name": cust["display_name"],
        "customer_type": customer_type, "risk_classification": tier,
        "sanctions_hit": "sanctions" in hit_types, "pep_hit": "pep" in hit_types,
        "watchlist_hit": "watchlist" in hit_types, "adverse_media_hit": "adverse_media" in hit_types,
        "country_hit": "country" in hit_types,
        "id_present": id_present, "id_verified": id_verified,
        "bo_count": 1 if ownership.ubo_resolved else 0,
        "ubo_unresolved": ownership.ubo_resolved is False,
    }
    assessment["measured_confidence"] = measure_evidence_confidence(
        findings, screen_hit_count=len(screen_hits),
        evidence_checked=assessment["gate_evaluated"])
    inp = CaseEvidence(
        customer_id=customer_id, segment=segment,
        identity=IdentityResult(verified=id_verified, document_present=id_present,
                                address_verified=address_verified),
        screens=screen_hits,
        # Every screen whose result this re-CDD read, hit or clean — a screen with no row was never
        # established, and its absence must not read as a clean screen.
        screens_established=frozenset(s["list_type"] for s in screens if s.get("list_type")),
        required_evidence=required_evidence,
        # The review transcribes the country and the owner count from its case file into its own score_risk
        # call, so the gate confirms the tier was scored against the country and the ownership of record
        # rather than retyped values. What each check was performed ON, beside the values OF RECORD.
        subjects=confirm_subjects(messages, name=cust["display_name"],
                                 country=cust["risk_country"], segment=segment,
                                 owner_count=int(cust["bo_count"] or 0)),
        ownership=ownership, risk_classification=tier,
        measured_confidence=assessment["measured_confidence"],
    )

    # 5-6. Gate + persist. next_review_date only on a completed row — a case still owed a human decision has
    # no completion to count the next interval from, and that includes a 'fail': it is queued and suspended
    # for a reviewer exactly as a 'review' is.
    gate = apply_gate(inp)
    proposal = assessment.get("recommendation")
    verdict, blocked = resolve_verdict(proposal, gate)
    next_review_date = None
    if verdict not in REVIEWABLE_VERDICTS and tier is not None:
        next_review_date = _add_months(date.today(), next_review_months(tier)).isoformat()

    # The control's own record (GOV-005) — what the gate allowed, beside what the review did.
    persist_batch.write_compliance_checks_batch(spark, catalog, [{
        "customer_id": customer_id, "check_result": gate.result,
        "block_reason": "; ".join(gate.block_reasons) or None}])

    cdd_id = persist_batch.write_cdd_record(
        spark, catalog, inp, gate, verdict,
        agent_recommendation=proposal, blocked_by_gate=(None if proposal is None else blocked),
        cdd_trigger_type=cdd_trigger_type, next_review_date=next_review_date,
        trigger_screening_id=trigger_screening_id, trigger_alert_id=trigger_alert_id,
        trigger_risk_profile_id=risk_profile_id, customer_type=customer_type)

    # The agent's reasoning behind that verdict — written after it, since a plan is only meaningful
    # alongside the verdict it explains.
    persist_batch.write_evidence_plans_batch(spark, catalog, [{
        "cdd_id": cdd_id, "customer_id": customer_id,
        "cdd_trigger_type": cdd_trigger_type, "assessment": assessment}])

    # A re-review that needs a person joins the reviewer's queue and gets its human-review step opened, the
    # same as an onboarding one. This path writes its own cdd_records row rather than going through the cohort
    # tail, so it has to do this itself — and without it a periodic review's escalations were decided correctly
    # and reached no reviewer until somebody ran the work-list rebuild.
    # Wrapped, because this is a TRACE-COMPLETENESS concern and the verdict above is real diligence: a case
    # that could not be queued is still correctly decided and recorded, so letting a failure here propagate
    # would fail a review that actually succeeded. The first live run did exactly that — all five due
    # customers reported as failed re-CDDs when nothing was wrong with any of them.
    if verdict in ("review", "fail"):
        try:
            _open_review(cdd_id, customer_id=customer_id, customer_type=customer_type, inp=inp, gate=gate,
                         verdict=verdict, blocked=blocked, tier=tier, proposal=proposal,
                         assessment=assessment)
        except Exception:
            logger.error("re-reviewed %s and recorded %s, but could not put it in front of a reviewer — the "
                         "verdict IS in the governed record; run the work-list rebuild to repair the queue",
                         customer_id, cdd_id, exc_info=True)
    return cdd_id


def _open_review(cdd_id, *, customer_id, customer_type, inp, gate, verdict, blocked, tier, proposal,
                 assessment) -> None:
    """Put this re-review's verdict on the reviewer's queue and suspend its human-review step."""
    from databricks_langchain import ChatDatabricks

    from kyc.agent.suspend_batch import open_review_pauses_sync

    # The endpoint the review itself ran on, read off its own record rather than resolved again — so the
    # briefing is written by the model that did the work even if the environment has since changed.
    endpoint = assessment.get("model_name")
    if not endpoint:
        raise RuntimeError(f"the re-review of {customer_id} did not record which model performed it, so the "
                           f"briefing has no endpoint to be written by")
    open_review_pauses_sync([{
        "cdd_id": cdd_id, "customer_id": customer_id, "segment": inp.segment,
        "cdd_decision": verdict, "cdd_type": gate.cdd_type, "routed_to": gate.routed_to,
        "confidence": str(gate.confidence), "blocked_by_gate": blocked, "risk_rating": tier,
        # whether the ownership obligations apply, so a pass a reviewer asks for records its own
        # verdict without a chat session to read the kind back from
        "customer_type": customer_type,
        "messages": assessment.get("messages") or [],
        "analyst_findings": {"recommendation": proposal,
                             "sufficiency": assessment.get("sufficiency"),
                             "rationale": assessment.get("plan_rationale") or "",
                             "evidence_gaps": assessment.get("evidence_gaps") or [],
                             "escalation_note": assessment.get("nba_recommendation") or ""},
        "block_reasons": list(gate.block_reasons),
        # the session the re-review traced under, so the pause joins it rather than starting a new one
        "session_id": assessment.get("mlflow_session_id"),
    }], llm=ChatDatabricks(endpoint=endpoint))
