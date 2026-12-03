"""Run the feature SQL and assemble :class:`RiskFeatures` — the bridge from Spark rows to the pure
scoring path.

Derivations that turn raw governed signals into the scorer's normalized inputs live here (and are
mirrored by the ``scoring_logic`` text in the factor config, for auditors): PEP status folds the
customer's own PEP screening hit together with any PEP-family/close-associate relationship; ownership
opacity is derived from beneficial-owner count + indirect control + nominee presence. None of these
fabricate data — an absent source yields an absent (None) feature, which the scorer renormalizes over
rather than treating as zero-risk. ``cash_intensity`` is deliberately left absent until a
monitoring-time cash *ratio* exists (a keyword scan of free-text declarations would be a brittle
rulebook feature, not a measured signal — so it is not derived here).
"""
from __future__ import annotations

from decimal import Decimal

from ..core.schemas import RiskFeatures, Segment
from .feature_sql import FEATURE_QUERY


def _pep_status(pep_match_status, is_pep_linked) -> str:
    if pep_match_status == "hit":
        return "pep"
    if is_pep_linked == 1:
        return "family_member"
    return "none"


def _row_to_features(row) -> RiskFeatures:
    segment: Segment = row["segment"]
    product_risk = row["product_risk_input"] if "product_risk_input" in row.asDict() else None
    return RiskFeatures(
        customer_id=row["customer_id"],
        segment=segment,
        country_of_residence=row["country_of_residence"],
        country_risk_level=row["country_risk_level"],
        country_risk_id=row["country_risk_id"],
        nationalities=list(row["nationalities"]) if row["nationalities"] else [],
        transaction_geography_level=None,   # no flows at onboarding; set at monitoring re-score
        pep_status=_pep_status(row["pep_match_status"], row["is_pep_linked"]),
        adverse_media_count=int(row["adverse_media_count"] or 0),
        sanctions_proximity=(row["sanctions_match_status"] == "hit"),
        # Ownership opacity — RAW FACTS only (the Risk Engine's scorer weights them). None for
        # individuals: no ownership structure to assess (absent, not zero).
        has_nominees=(len(row["nominee_names"]) > 0 if row["nominee_names"] else False)
            if row["customer_type"] == "legal_entity" else None,
        has_indirect_control=(row["has_indirect"] == 1)
            if row["customer_type"] == "legal_entity" else None,
        bo_count=int(row["bo_count"] or 0) if row["customer_type"] == "legal_entity" else None,
        product_risk_input=Decimal(str(product_risk)) if product_risk is not None else None,
        cash_intensity=None,                # absent until a monitoring-time cash ratio exists (no keyword proxy)
        # correspondent_banking IS observed: the relationships table was queried, so absence of a
        # correspondent relationship is a real negative (False), not missing data.
        correspondent_banking=(row["is_correspondent"] == 1),
        trade_finance=None,                 # no source column in v1 seed → not assessed (absent), not False
        non_face_to_face=None,              # application flag, supplied by KYC at onboarding (absent in batch)
        third_party_introduced=None,
    )


def extract_features(spark, catalog: str, *, customer_id: str | None = None,
                     segment: str | None = None) -> list[RiskFeatures]:
    """Extract feature vectors for the whole catalog, one customer, or one segment lane.

    A ``segment`` filter is how the per-segment batch/serving path selects its population.
    """
    clauses = []
    if customer_id:
        clauses.append(f"g.customer_id = '{customer_id}'")
    if segment:
        clauses.append(f"g.segment = '{segment}'")
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    sql = FEATURE_QUERY.format(catalog=catalog, where=where)
    return [_row_to_features(r) for r in spark.sql(sql).collect()]
