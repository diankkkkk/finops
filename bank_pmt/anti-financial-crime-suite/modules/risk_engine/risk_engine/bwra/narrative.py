"""BWRA narrative drafting — the PURE prompt core (no Spark, no ai_query), unit-tested directly.

Builds the grounded prompt an LLM (ai_query, run in the draft notebook) turns into a BWRA narrative
DRAFT, and declares the response schema. The agent narrates ONLY what the computed snapshot supports;
the AMLR Art. 10 sections that need inputs the book cannot provide — the Union/National RA incorporation, the
inventory-level product/service + delivery-channel risk, the AMLR Art. 10(1) TFS/PF assessment — are NOT in
the prompt's data, so the schema forces the model to list them in ``flagged_gaps`` for the MLRO rather
than invent them (fail-loud honesty, the same rule the aggregate honours with its markers).
"""
from __future__ import annotations

import json

# The AMLR Art. 10 sections a book-derived snapshot CANNOT ground — the agent must flag these, never fabricate.
# (key, why the snapshot can't produce it) — surfaced to the model AND stored as the gap taxonomy.
UNGROUNDABLE_SECTIONS = {
    "union_national_ra": "AMLD6 Arts. 7-8 Union/National risk-assessment incorporation — external documents, not in the book",
    "inventory_product_channel": "AMLR Art. 10(2) inventory-level product/service + delivery-channel risk — a product/channel no customer holds still carries inherent risk; the book only sees what customers use",
    "tfs_pf": "AMLR Art. 10(1) TFS-non-implementation/evasion + proliferation-financing assessment — no book-derivable signal in v1",
}

# The structured output ai_query must return (responseFormat DDL). ai_query requires exactly ONE
# top-level field, so both payload fields are wrapped in a single `draft` struct: narrative = the
# groundable prose; flagged_gaps = the ungroundable sections the model was told NOT to write, echoed
# back for the MLRO. The notebook reads resp["draft"]["narrative"] / ["flagged_gaps"].
RESPONSE_SCHEMA_DDL = (
    "STRUCT<draft: STRUCT<narrative: STRING, "
    "flagged_gaps: ARRAY<STRUCT<section: STRING, reason: STRING>>>>"
)

_INSTRUCTIONS = (
    "You are a financial-crime compliance analyst drafting the Business-Wide Risk Assessment (BWRA, "
    "AMLR Art. 10) narrative for an MLRO to review. You are given a COMPUTED firm-wide exposure snapshot "
    "aggregated from the institution's customer book. Write a factual, sober narrative (no marketing "
    "tone, no invented figures) covering ONLY what the snapshot supports: the firm-wide inherent / "
    "controls-quality / residual risk and classification, the residual-tier distribution across the "
    "book, and where exposure concentrates by customer segment, geography, and (where decomposable) "
    "product and channel. Explicitly note the unscored coverage tail and any honesty markers "
    "(channel_decomposable=false means channel exposure is NOT available; methodology_homogeneous=false "
    "means the aggregated population spans more than one methodology version). "
    "You MUST NOT write, guess, or imply any of the sections listed under UNGROUNDABLE — the snapshot "
    "does not contain their inputs. Instead, return each one in flagged_gaps with the given reason, for "
    "the MLRO to complete. Return ONLY the JSON object matching the schema."
)


def build_prompt(assessment: dict) -> str:
    """The full ai_query prompt for one bwra_assessments snapshot dict (VARIANT columns as JSON strings)."""
    snapshot = {
        "overall_inherent_risk_score": _s(assessment.get("overall_inherent_risk_score")),
        "overall_controls_quality": _s(assessment.get("overall_controls_quality")),
        "overall_residual": _s(assessment.get("overall_residual")),
        "overall_classification": assessment.get("overall_classification"),
        "customers_assessed": assessment.get("customers_assessed"),
        "current_customers_without_score": assessment.get("current_customers_without_score"),
        "score_completeness": _s(assessment.get("score_completeness")),
        "channel_decomposable": assessment.get("channel_decomposable"),
        "methodology_homogeneous": assessment.get("methodology_homogeneous"),
        "classification_distribution": _j(assessment.get("classification_distribution")),
        "exposure_by_customer": _j(assessment.get("exposure_by_customer")),
        "exposure_by_geography": _j(assessment.get("exposure_by_geography")),
        "exposure_by_product": _j(assessment.get("exposure_by_product")),
        "exposure_by_channel": _j(assessment.get("exposure_by_channel")),
        "input_as_of": _s(assessment.get("input_as_of")),
        "risk_factors_version": assessment.get("risk_factors_version"),
        "risk_category_weights_version": assessment.get("risk_category_weights_version"),
        "controls_quality_version": assessment.get("controls_quality_version"),
    }
    ungroundable = [{"section": k, "reason": v} for k, v in UNGROUNDABLE_SECTIONS.items()]
    return (
        f"{_INSTRUCTIONS}\n\n"
        f"COMPUTED SNAPSHOT (the only data you may narrate):\n{json.dumps(snapshot, indent=2)}\n\n"
        f"UNGROUNDABLE (do NOT narrate; return each in flagged_gaps):\n{json.dumps(ungroundable, indent=2)}"
    )


def _s(v):
    """Decimals/timestamps to string so json.dumps never floats a DECIMAL(3,2)."""
    return None if v is None else str(v)


def _j(v):
    """A VARIANT column already serialized to a JSON string → parsed back to an object for the prompt."""
    if v is None:
        return None
    return json.loads(v) if isinstance(v, str) else v
