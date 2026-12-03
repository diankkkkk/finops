"""Set-based event-driven CDD refresh (KYC-040, AMLR Art. 26) — re-run due diligence for a COHORT of
customers that a change event affected, in a handful of Spark passes, NOT one customer at a time.

The design principle (deliberately uniform): **a trigger decides only WHO to re-check; the CDD decides
WHAT to do.** Every event — a risk-tier move, a customer-attribute change, a sanctions/PEP/watchlist
update — resolves to a SET of affected customers (the delta), and that set is run through the SAME CDD
the batch onboarding uses: re-screen against every list, apply the gate, write a new ``cdd_records``
row. There is no per-trigger verdict logic here — the gate already resolves an exact-active sanctions
hit to ``fail``, a PEP/watchlist/adverse-media hit to ``review``, etc. Re-implementing any of that per
trigger would be duplicating the decision core outside itself.

So a refresh is: **build the cohort view (the detector's job) → re-score if a scoring input changed →
re-screen the cohort against all lists → gate → write**, set-wise. This is the scalable counterpart
to the per-customer ``re_cdd`` spine (which the small daily periodic due-set uses).

The one real per-trigger difference is whether a **fresh risk score** is needed first (the
decision pins the exact score it was made against):
  * ``rescore=True``  — a scoring INPUT may have changed (customer-change: a new residence country can
    move the tier), so re-score, then gate against the fresh profile.
  * ``rescore=False`` — no scoring input moved (risk-change: the profile ALREADY moved, that's the
    trigger; list-change: sanctions membership is not a scoring input). Decide against the current
    champion and pin it.
Either way the cohort is always re-screened (the CDD must see the current lists) and the current
champion profile is pinned as ``trigger_risk_profile_id``.

Fail-closed: a rescore/screen error propagates — nothing is written for the cohort.
"""
from __future__ import annotations

from agent_framework.schema import fq

from kyc.core.gate import measure_evidence_confidence
from kyc.core.schemas import (
    CaseEvidence, IdentityResult, OwnershipResult, ScreenHit,
)
from kyc.core.required_evidence import confirm_subjects
from kyc.orchestration.batch_onboard import (_established_screens, _review_cohort,
                                             persist_cohort_decisions)


def _rescore_cohort(spark, catalog, cohort_ids, *, score_trigger_type, rescore_reason):
    """Re-score each customer in the cohort through the shared Risk Engine capability, appending a new
    champion profile row per customer (the fresh score the decision will pin). Per-customer by
    nature (features differ), but a rescore-triggering cohort is small (material changes are rare). Any
    scorer error propagates (fail-closed). Imported lazily so the KYC unit tests don't need risk_engine."""
    from risk_engine.orchestration.rescore_on_trigger import rescore_customer
    from risk_engine.reference_config import load_config
    from risk_engine.scorers.deterministic import DeterministicWeightedScorer

    cfg = load_config(spark, catalog)
    scorer = DeterministicWeightedScorer(
        cfg.factors_by_segment, cfg.category_weights_by_segment,
        risk_factors_version=cfg.risk_factors_version)
    for cid in cohort_ids:
        rescore_customer(
            spark, catalog, cid, scorer,
            score_trigger_type=score_trigger_type, rescore_reason=rescore_reason, config=cfg)


def refresh_cohort(
    spark, catalog: str, cohort_table: str, *,
    cdd_trigger_type: str = "event_driven",
    score_trigger_type: str,
    rescore_reason: str,
    rescore: bool = True,
    supersede_open_reviews: bool = False,
    kyc_schema: str = "gold",
) -> dict:
    """Re-CDD the customers in ``cohort_table`` (a temp view with the ``v_customers_current`` columns the
    review and the gate aggregation read: ``customer_id, customer_type, segment, display_name,
    risk_country, risk_classification``) — the SAME CDD as batch onboarding.

    ``supersede_open_reviews`` decides what happens to a customer who already has a review open. Normally
    they are skipped: a second review of the same file is duplicated work, and the open one will reach the
    same place. Set it when the trigger carries facts the OPEN review cannot have seen — a designation
    landing on a party a reviewer is mid-way through assessing. Then the open row is marked ``superseded``
    and a fresh review runs, because the reviewer must decide on the designation rather than on the file as
    it stood without it. Superseding discards a reviewer's in-flight work, so it is off by default.

    Steps:
      1. guard — skip customers with an open in_progress review, or supersede it (see above);
      2. rescore (if ``rescore``) — per-customer, appends fresh champion profiles;
      3. review — the agent re-reviews each customer, re-screening against the CURRENT lists itself, so a
         designation added since onboarding is caught here rather than pre-decided by the caller;
      4. gate + write — aggregate the latest screen per (customer, list_type) + current champion +
         established identity, apply the gate, INSERT all cdd_records in one set-based write via
         ``persist_cohort_decisions`` — ``cdd_trigger_type`` from the caller, current champion pinned.

    Returns ``{"cohort": n, "decisions": {...}}``.
    """
    # 1. Guard: register the workable cohort. An open review normally means skip — but when the trigger
    #    carries facts that review cannot have seen, the open row is superseded so the reviewer decides on
    #    the new facts. Superseding FIRST, so the anti-join below then finds nothing open for them.
    if supersede_open_reviews:
        spark.sql(f"""
            MERGE INTO {fq(catalog, 'gold', 'cdd_records')} r
            USING (SELECT DISTINCT customer_id FROM {cohort_table}) c
               ON r.customer_id = c.customer_id AND r.cdd_status = 'in_progress'
             WHEN MATCHED THEN UPDATE SET r.cdd_status = 'superseded', r.updated_at = current_timestamp()
        """)
    spark.sql(f"""
        CREATE OR REPLACE TEMP VIEW kyc_refresh_cohort AS
        SELECT c.* FROM {cohort_table} c
        LEFT ANTI JOIN {fq(catalog, 'gold', 'cdd_records')} r
          ON r.customer_id = c.customer_id AND r.cdd_status = 'in_progress'
    """)
    cohort_ids = [r["customer_id"] for r in
                  spark.sql("SELECT customer_id FROM kyc_refresh_cohort").collect()]
    if not cohort_ids:
        return {"cohort": 0, "decisions": {}}

    # 2. Rescore (only when a scoring input may have changed).
    if rescore:
        _rescore_cohort(spark, catalog, cohort_ids,
                        score_trigger_type=score_trigger_type, rescore_reason=rescore_reason)

    # 3. Re-review the cohort. Each customer gets the same agent a walk-in gets: it re-screens against the
    #    CURRENT lists itself, and for an entity re-resolves the ownership chain — so a designation added
    #    since onboarding is caught by the review, not pre-decided by the caller.
    assessments = _review_cohort(spark, catalog, trigger_type=cdd_trigger_type,
                                 cohort_table="kyc_refresh_cohort")

    # 4. Aggregate the LATEST screen per (customer, list_type) — a refresh reads the fresh screens it
    #    just wrote, not stale onboarding hits (a delisted customer loses its old hit). Then the current
    #    champion profile. Identity is ESTABLISHED for an existing customer (a refresh re-evaluates
    #    screens + risk, not identity re-proof — mirrors re_cdd).
    agg = spark.sql(f"""
        WITH champ AS (
          SELECT customer_id, risk_profile_id,
                 ROW_NUMBER() OVER (PARTITION BY customer_id
                                    ORDER BY scored_at DESC, risk_profile_id DESC) AS rn
          FROM {fq(catalog, 'gold', 'customer_risk_profiles')} WHERE scoring_role = 'champion'
        ),
        latest_screen AS (
          SELECT customer_id, list_type, match_status, match_score, screening_id,
                 ROW_NUMBER() OVER (PARTITION BY customer_id, list_type
                                    ORDER BY screened_at DESC) AS rn
          FROM {fq(catalog, 'gold', 'screening_checks')} WHERE transaction_id IS NULL
        ),
        -- The screening hit this refresh found, to pin on the decision as its cause. A refresh exists
        -- BECAUSE something changed, and a row saying only "a refresh happened" leaves an auditor unable to
        -- get from a designation to the verdict it produced — the provenance chain the trigger columns are
        -- for. The strongest hit is the one that explains the outcome, so sanctions ranks above a PEP or
        -- watchlist finding; a refresh that found nothing pins nothing, because there is no hit to point at
        -- and inventing one would assert a finding that does not exist.
        trigger_hit AS (
          SELECT customer_id, screening_id,
                 ROW_NUMBER() OVER (
                     PARTITION BY customer_id
                     ORDER BY CASE list_type WHEN 'sanctions' THEN 1 WHEN 'pep' THEN 2
                                             WHEN 'watchlist' THEN 3 WHEN 'adverse_media' THEN 4
                                             ELSE 5 END,
                              match_score DESC NULLS LAST, screened_at DESC) AS rn
          FROM {fq(catalog, 'gold', 'screening_checks')}
          WHERE transaction_id IS NULL AND match_status = 'hit'
        )
        SELECT c.customer_id, c.segment, c.customer_type, c.risk_classification, c.display_name,
               -- the country of record: the tier turns on it, and the review transcribes it from its case
               -- file into its own score_risk call, so the gate confirms the two agree.
               c.risk_country,
               max(cp.risk_profile_id) AS trigger_risk_profile_id,
               max(th.screening_id) AS trigger_screening_id,
               max(CASE WHEN s.list_type='sanctions' AND s.match_status='hit' THEN 1 ELSE 0 END) AS sanctions_hit,
               max(CASE WHEN s.list_type='sanctions' AND s.match_status='hit'
                        AND s.match_score = 1.0 THEN 1 ELSE 0 END) AS sanctions_exact,
               max(CASE WHEN s.list_type='pep' AND s.match_status='hit' THEN 1 ELSE 0 END) AS pep_hit,
               max(CASE WHEN s.list_type='watchlist' AND s.match_status='hit' THEN 1 ELSE 0 END) AS watch_hit,
               max(CASE WHEN s.list_type='adverse_media' AND s.match_status='hit' THEN 1 ELSE 0 END) AS adverse_hit,
               max(CASE WHEN s.list_type='country' AND s.match_status='hit' THEN 1 ELSE 0 END) AS country_hit,
               -- Which screens' results were recorded, hit or clean: the hit flags above cannot express
               -- "this screen never ran", and reading that as clean clears an unscreened customer. One
               -- latest row per (customer, list_type) survives the CTE, so this is the established set.
               array_join(array_distinct(collect_list(s.list_type)), ',') AS screens_established,
               max(CASE WHEN bo.legal_entity_customer_id IS NOT NULL THEN 1 ELSE 0 END) AS has_bo,
               -- How MANY current owners, not only whether any exist. The Risk Engine weights ownership
               -- opacity from the count the review typed into its score_risk call, so the gate needs the
               -- count of record to confirm that against: a six-owner structure scored as a five-owner one
               -- yields a tier calibrated to a simpler company than the file holds.
               max(coalesce(bo.owner_count, 0)) AS bo_count,
               -- Identity as the RECORD holds it, not as an assumption. A re-review does not re-prove
               -- identity — that is right — but asserting it was proved is a different claim, and it is
               -- false for a customer who has no verification on file. Read it, so a review of an
               -- unverified customer says so instead of clearing them on evidence nobody has.
               max(CASE WHEN idv.verification_outcome = 'verified' THEN 1 ELSE 0 END) AS id_verified,
               max(CASE WHEN idv.customer_id IS NOT NULL THEN 1 ELSE 0 END) AS id_present,
               max(CASE WHEN adr.customer_id IS NOT NULL THEN 1 ELSE 0 END) AS address_verified
        FROM kyc_refresh_cohort c
        LEFT JOIN latest_screen s ON s.customer_id = c.customer_id AND s.rn = 1
        LEFT JOIN (SELECT legal_entity_customer_id, count(*) AS owner_count
                     FROM {fq(catalog, 'gold', 'beneficial_owners')}
                    WHERE effective_to IS NULL
                    GROUP BY legal_entity_customer_id) bo
               ON bo.legal_entity_customer_id = c.customer_id
        LEFT JOIN {fq(catalog, 'gold', 'customer_identity_verifications')} idv
               ON idv.customer_id = c.customer_id
        LEFT JOIN (
            SELECT DISTINCT customer_id FROM {fq(catalog, 'gold', 'documents')}
            WHERE document_type = 'utility_bill' AND extraction_quality = 'good'
        ) adr ON adr.customer_id = c.customer_id
        LEFT JOIN champ cp ON cp.customer_id = c.customer_id AND cp.rn = 1
        LEFT JOIN trigger_hit th ON th.customer_id = c.customer_id AND th.rn = 1
        GROUP BY c.customer_id, c.segment, c.customer_type, c.risk_classification, c.display_name,
                 c.risk_country
    """).collect()

    # Build the decision inputs — identity ESTABLISHED (existing customer), ownership resolved for a
    # legal entity that has BO rows (a refresh doesn't re-resolve UBOs; it re-screens + re-decides).
    rows = []
    for r in agg:
        screens = []
        if r["sanctions_hit"]:
            screens.append(ScreenHit("sanctions", "hit", exact_active=bool(r["sanctions_exact"])))
        for lt, flag in (("pep", r["pep_hit"]), ("watchlist", r["watch_hit"]),
                         ("adverse_media", r["adverse_hit"]), ("country", r["country_hit"])):
            if flag:
                screens.append(ScreenHit(lt, "hit"))
        if r["customer_type"] == "legal_entity":
            ownership = OwnershipResult(ubo_resolved=bool(r["has_bo"]),
                                        unresolved_reason=None if r["has_bo"] else "no beneficial owners resolved")
        else:
            ownership = OwnershipResult()
        rows.append({
            "row": r, "screens": screens, "ownership": ownership,
            "findings": {
                "customer_id": r["customer_id"], "segment": r["segment"],
                "display_name": r["display_name"],
                # risk_classification is filled in below from the tier the AGENT scored during this review
                "customer_type": r["customer_type"],
                "sanctions_hit": bool(r["sanctions_hit"]), "pep_hit": bool(r["pep_hit"]),
                "watchlist_hit": bool(r["watch_hit"]), "adverse_media_hit": bool(r["adverse_hit"]),
                "country_hit": bool(r["country_hit"]),
                # As the record holds it. A refresh does not re-prove identity, but asserting it WAS
                # proved is a different claim — and a false one for a customer with nothing on file.
                "id_present": bool(r["id_present"]), "id_verified": bool(r["id_verified"]),
                "bo_count": 1 if r["has_bo"] else 0,
                "ubo_unresolved": ownership.ubo_resolved is False,
            },
        })

    items = []
    for x in rows:
        r = x["row"]
        required_evidence, assessment = assessments[r["customer_id"]]
        # The tier the AGENT scored during THIS review, from what its own re-screen found. A refresh exists
        # precisely because something may have changed, so the tier it decides against must reflect the new
        # findings rather than the profile that predates them.
        tier = assessment.get("risk_tier")
        x["findings"]["risk_classification"] = tier
        # Confidence is derived from what the review established, so it is measured here — after the
        # evidence has been gathered and read back.
        assessment["measured_confidence"] = measure_evidence_confidence(
            x["findings"],
            screen_hit_count=sum(1 for s in x["screens"] if s.status == "hit"),
            evidence_checked=assessment["gate_evaluated"])
        inp = CaseEvidence(
            customer_id=r["customer_id"], segment=r["segment"],
            identity=IdentityResult(verified=bool(r["id_verified"]), document_present=bool(r["id_present"]),
                                    address_verified=bool(r["address_verified"])),
            screens=x["screens"], screens_established=_established_screens(r),
            required_evidence=required_evidence,
            # What each check was performed ON, beside the name, country and ownership OF RECORD — the
            # independent source at a review of an existing customer.
            subjects=confirm_subjects(assessment.get("messages") or [],
                                     name=r["display_name"], country=r["risk_country"],
                                     segment=r["segment"], owner_count=int(r["bo_count"] or 0)),
            ownership=x["ownership"], risk_classification=tier,
            measured_confidence=assessment["measured_confidence"],
        )
        items.append({"inp": inp, "trigger_risk_profile_id": r["trigger_risk_profile_id"],
                      # The hit that explains this refresh, so the record leads from a designation to the
                      # verdict it caused rather than only recording that a refresh occurred.
                      "trigger_screening_id": r["trigger_screening_id"],
                      "agent_recommendation": assessment.get("recommendation"),
                      "customer_type": r["customer_type"], "assessment": assessment})

    result = persist_cohort_decisions(spark, catalog, items, cdd_trigger_type=cdd_trigger_type)
    result["cohort"] = len(cohort_ids)
    return result
