"""BWRA Spark reads — pull champion-latest scores from the append-only score history and the
unscored-customer tail, then hands plain records to the pure aggregate core (aggregate.py).

Reads ``gold.customer_risk_profiles`` DIRECTLY (not ``v_customers_current``): the snapshot columns the
BWRA aggregates — inherent/controls/residual + segment/geography/product/pep/channel_scored — live only
on the score-history table; the current-customer view exposes only risk_score/classification/scored_at.
There is no ``v_customer_risk_current`` view, so the champion-latest window is computed here.

``input_as_of`` bounds the population: latest champion per customer WHERE scored_at <= input_as_of.
This documents the population, not the figure — the immutable figure is the stored snapshot row.
"""
from __future__ import annotations

from agent_framework.schema import fq

from decimal import Decimal

from .aggregate import ChampionScore

# Latest champion score per customer as of a boundary timestamp. ROW_NUMBER mirrors v_customers_current's
# champion-latest pattern (ORDER BY scored_at DESC, risk_profile_id DESC), bounded by input_as_of.
_CHAMPION_LATEST_SQL = """
WITH ranked AS (
  SELECT *,
         ROW_NUMBER() OVER (PARTITION BY customer_id
                            ORDER BY scored_at DESC, risk_profile_id DESC) AS rn
  FROM {fq(catalog, 'gold', 'customer_risk_profiles')}
  WHERE scoring_role = 'champion' AND scored_at <= to_timestamp('{as_of}')
)
SELECT customer_id, inherent_risk, controls_quality, residual_risk, risk_classification,
       segment_scored, country_of_residence_scored, product_risk_scored, pep_status_scored,
       channel_scored, risk_factors_version, risk_category_weights_version
FROM ranked WHERE rn = 1
"""

# Current customers with NO champion score at all — the coverage tail (surfaced, not hidden).
_UNSCORED_SQL = """
SELECT COUNT(*) AS n FROM {fq(catalog, 'silver', 'customers')} c
WHERE NOT EXISTS (
  SELECT 1 FROM {fq(catalog, 'gold', 'customer_risk_profiles')} p
  WHERE p.customer_id = c.customer_id AND p.scoring_role = 'champion'
    AND p.scored_at <= to_timestamp('{as_of}')
)
"""


def _dec(v) -> Decimal | None:
    return Decimal(str(v)) if v is not None else None


def read_champion_scores(spark, catalog: str, *, input_as_of: str) -> list[ChampionScore]:
    """Champion-latest score per customer as of ``input_as_of`` (ISO timestamp string)."""
    rows = spark.sql(_CHAMPION_LATEST_SQL.format(catalog=catalog, as_of=input_as_of)).collect()
    return [
        ChampionScore(
            customer_id=r["customer_id"],
            inherent_risk=_dec(r["inherent_risk"]),
            controls_quality=_dec(r["controls_quality"]),
            residual_risk=_dec(r["residual_risk"]),
            risk_classification=r["risk_classification"],
            segment_scored=r["segment_scored"],
            country_of_residence_scored=r["country_of_residence_scored"],
            product_risk_scored=_dec(r["product_risk_scored"]),
            pep_status_scored=r["pep_status_scored"],
            channel_scored=r["channel_scored"],
            risk_factors_version=r["risk_factors_version"],
            risk_category_weights_version=r["risk_category_weights_version"],
        )
        for r in rows
    ]


def count_unscored(spark, catalog: str, *, input_as_of: str) -> int:
    return int(spark.sql(_UNSCORED_SQL.format(catalog=catalog, as_of=input_as_of)).collect()[0]["n"])


def read_latest_assessment(spark, catalog: str, *, scope: str, scope_entity_id: str) -> dict | None:
    """The most recent computed bwra_assessments snapshot for a scope — the row the draft agent narrates.
    Returns a plain dict (VARIANT exposure columns as JSON strings), or None when none computed yet."""
    rows = spark.sql(
        f"SELECT bwra_assessment_id, overall_inherent_risk_score, overall_controls_quality, overall_residual, "
        f"overall_classification, to_json(classification_distribution) AS classification_distribution, "
        f"customers_assessed, current_customers_without_score, score_completeness, channel_decomposable, "
        f"methodology_homogeneous, to_json(exposure_by_customer) AS exposure_by_customer, "
        f"to_json(exposure_by_geography) AS exposure_by_geography, "
        f"to_json(exposure_by_product) AS exposure_by_product, "
        f"to_json(exposure_by_channel) AS exposure_by_channel, input_as_of, "
        f"risk_factors_version, risk_category_weights_version, controls_quality_version, "
        f"trigger_type, computed_at "
        f"FROM {fq(catalog, 'governance', 'bwra_assessments')} "
        f"WHERE scope = '{scope}' AND scope_entity_id = '{scope_entity_id}' "
        f"ORDER BY computed_at DESC LIMIT 1"
    ).collect()
    return rows[0].asDict() if rows else None


def max_scored_at(spark, catalog: str) -> str | None:
    """The most recent champion scored_at — the natural input_as_of when the caller doesn't pin one.
    None when no champion score exists (the driver then fails closed)."""
    r = spark.sql(
        f"SELECT MAX(scored_at) AS m FROM {fq(catalog, 'gold', 'customer_risk_profiles')} "
        f"WHERE scoring_role = 'champion'"
    ).collect()[0]["m"]
    return r.isoformat(sep=" ") if r is not None else None
