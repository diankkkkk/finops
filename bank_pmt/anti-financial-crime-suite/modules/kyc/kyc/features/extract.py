"""Run the KYC feature SQL and assemble the pure-core inputs — the bridge from Spark rows to the
pure decision path (the headless twin of the agent's live tool calls).

``list_prospects`` yields the onboarding population; ``assemble_screens`` and ``assemble_input``
read back the rows KYC wrote for a prospect (identity, screening, ownership) into the frozen
:class:`CaseEvidence` the decision consumes. The risk classification is filled separately by
``risk_engine_client`` (kept out of here so the KYC↔Risk seam stays explicit). An absent signal (no rows yet)
yields an absent input — never a fabricated pass.
"""
from __future__ import annotations

from kyc.core.schemas import (
    CaseEvidence, RequiredEvidenceResult, IdentityResult, OwnershipResult, ScreenHit,
)
from kyc.features.feature_sql import (
    CUSTOMER_SIGNALS_QUERY, PROSPECTS_QUERY, SCREENS_QUERY,
)


def list_prospects(spark, catalog: str) -> list[dict]:
    """Customers whose CDD has not completed — the batch onboarding population."""
    rows = spark.sql(PROSPECTS_QUERY.format(catalog=catalog)).collect()
    return [{"customer_id": r["customer_id"], "customer_type": r["customer_type"],
             "segment": r["segment"]} for r in rows]


def assemble_screens(spark, catalog: str, customer_id: str) -> list[ScreenHit]:
    """Read back the onboarding screening_checks rows for a prospect as ScreenHits.

    ``exact_active`` for a sanctions hit is read from the signal the screen pass wrote —
    ``match_score = 1.0`` (a confirmed exact + active-list designation, the ONLY auto-reject). A bare
    sanctions hit (alias/partial/inactive, match_score < 1.0) stays a review signal → escalate, not
    reject. It is NOT inferred from the presence of a matched_entry_id (every hit pins one)."""
    rows = spark.sql(SCREENS_QUERY.format(catalog=catalog, customer_id=customer_id)).collect()
    hits: list[ScreenHit] = []
    for r in rows:
        score = r["match_score"]
        hits.append(ScreenHit(
            screen_type=r["list_type"],
            status=r["match_status"],
            exact_active=(r["list_type"] == "sanctions" and r["match_status"] == "hit"
                          and score is not None and float(score) >= 1.0),
            matched_entry_id=r["matched_entry_id"],
        ))
    return hits


def assemble_input(spark, catalog: str, prospect: dict, *, required_evidence: RequiredEvidenceResult,
                   ownership: OwnershipResult | None = None) -> CaseEvidence:
    """Assemble the CaseEvidence for a prospect from its written signals (risk filled later).

    ``required_evidence`` is passed in (the check runs in orchestration, not SQL).
    ``risk_classification`` is left None here — risk_engine_client fills it from the Risk Engine."""
    cid = prospect["customer_id"]
    sig = spark.sql(CUSTOMER_SIGNALS_QUERY.format(catalog=catalog, customer_id=cid)).collect()
    row = sig[0] if sig else None
    id_verified = bool(row and row["id_verified"] == 1)
    id_attempts = int(row["id_attempts"]) if row else 0
    # address verification is recorded as a proof-of-address document + a screen-clear in the MVP;
    # here we treat "an identity verification attempt exists AND was verified" as identity, and read
    # address from a dedicated identity-verification of a proof-of-address doc in a later pass.
    identity = IdentityResult(
        verified=id_verified,
        document_present=id_attempts > 0,
        address_verified=id_verified,   # MVP proxy; refined when proof-of-address is modeled distinctly
    )
    screens = assemble_screens(spark, catalog, cid)
    return CaseEvidence(
        customer_id=cid,
        segment=prospect["segment"],
        identity=identity,
        screens=screens,
        required_evidence=required_evidence,
        ownership=ownership or OwnershipResult(),
        risk_classification=None,        # filled by risk_engine_client from the Risk Engine
    )
