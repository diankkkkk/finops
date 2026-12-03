"""Unit tests for the pure BWRA narrative prompt core (bwra/narrative.py) — no Spark, no ai_query."""
from __future__ import annotations

import json

from risk_engine.bwra import narrative


def _assessment() -> dict:
    """A snapshot dict shaped like read.read_latest_assessment returns (VARIANT cols as JSON strings)."""
    return {
        "bwra_assessment_id": "A1",
        "overall_inherent_risk_score": "1.50",
        "overall_controls_quality": "3.00",
        "overall_residual": "1.50",
        "overall_classification": "low",
        "customers_assessed": 259,
        "current_customers_without_score": 3,
        "score_completeness": "0.989",
        "channel_decomposable": False,
        "methodology_homogeneous": True,
        "classification_distribution": json.dumps({"low": {"count": 200, "pct": 77.2}}),
        "exposure_by_geography": json.dumps({"TR": {"count": 5, "mean_residual": 2.66}}),
        "exposure_by_customer": json.dumps({"retail_sme|pep=none": {"count": 100, "mean_residual": 1.2}}),
        "exposure_by_product": json.dumps({"1.0": {"count": 50, "mean_residual": 1.1}}),
        "exposure_by_channel": json.dumps({"_marker": "not_decomposable"}),
        "input_as_of": "2026-07-28 10:00:00",
        "risk_factors_version": "rf-v1",
        "risk_category_weights_version": "rcw-v1",
        "controls_quality_version": "cq-v1",
    }


def test_response_schema_has_single_top_level_field_wrapping_both():
    # ai_query allows exactly ONE top-level field — both payload fields must nest under `draft`.
    ddl = narrative.RESPONSE_SCHEMA_DDL
    assert ddl.startswith("STRUCT<draft: STRUCT<")
    assert "narrative: STRING" in ddl
    assert "flagged_gaps: ARRAY<STRUCT<section: STRING, reason: STRING>>" in ddl


def test_prompt_includes_groundable_figures():
    p = narrative.build_prompt(_assessment())
    # The snapshot figures the agent MAY narrate are present.
    assert "1.50" in p and "low" in p
    assert "259" in p  # customers_assessed
    assert "TR" in p  # geography exposure key


def test_prompt_lists_every_ungroundable_section_and_forbids_narrating_them():
    p = narrative.build_prompt(_assessment())
    for key in narrative.UNGROUNDABLE_SECTIONS:
        assert key in p
    assert "MUST NOT" in p  # the explicit do-not-fabricate instruction
    assert "flagged_gaps" in p


def test_ungroundable_covers_the_three_art10_gaps():
    # The regulatory sections a book-derived snapshot genuinely cannot ground.
    assert set(narrative.UNGROUNDABLE_SECTIONS) == {
        "union_national_ra", "inventory_product_channel", "tfs_pf"}


def test_decimals_and_variants_survive_json_dumps():
    # build_prompt must not raise on Decimal-as-string or JSON-string VARIANT columns.
    p = narrative.build_prompt(_assessment())
    # geography VARIANT was a JSON string; it is parsed and re-embedded as an object (nested key present).
    assert "mean_residual" in p


def test_none_variant_columns_are_tolerated():
    a = _assessment()
    a["exposure_by_channel"] = None
    a["classification_distribution"] = None
    p = narrative.build_prompt(a)  # must not raise
    assert "null" in p  # a None column serializes as JSON null in the snapshot block
