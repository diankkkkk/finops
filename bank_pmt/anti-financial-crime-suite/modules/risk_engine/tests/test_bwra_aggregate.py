"""Unit tests for the BWRA pure aggregate core (no Spark). Pins the firm-wide rollup math, the
honesty markers (channel_decomposable, methodology_homogeneous, unscored tail), and the fail-closed
empty-book raise. See modules/risk_engine/docs/risk_engine_next.md §2.

Run: python3 -m pytest tests/test_bwra_aggregate.py
"""
from __future__ import annotations

from decimal import Decimal as D

import pytest

from risk_engine.bwra.aggregate import ChampionScore, aggregate_bwra


def _score(cid, inherent, controls, residual, cls, *, seg="retail_sme", country="NL",
           product=D("2.00"), pep="none", channel="standard", rfv="rf-1", rcwv="rcw-1"):
    return ChampionScore(
        customer_id=cid, inherent_risk=D(inherent), controls_quality=D(controls),
        residual_risk=D(residual), risk_classification=cls, segment_scored=seg,
        country_of_residence_scored=country, product_risk_scored=product, pep_status_scored=pep,
        channel_scored=channel, risk_factors_version=rfv, risk_category_weights_version=rcwv)


def _agg(scores, **kw):
    defaults = dict(current_customers_without_score=0, controls_quality_version="cq-1",
                    risk_factors_version="rf-1", risk_category_weights_version="rcw-1")
    defaults.update(kw)
    return aggregate_bwra(scores, **defaults)


def test_known_set_overall_and_distribution():
    # controls (3.00) >= inherent (2.00) for the first → residual = inherent; standard RTS math.
    scores = [
        _score("c1", "2.00", "3.00", "2.00", "medium"),
        _score("c2", "3.00", "2.00", "2.50", "substantial"),
        _score("c3", "4.00", "1.00", "2.50", "substantial"),
    ]
    agg = _agg(scores)
    # firm inherent = mean(2,3,4)=3.00 ; controls = mean(3,2,1)=2.00 ; controls<inherent → (3+2)/2=2.50
    assert agg["overall_inherent_risk_score"] == D("3.00")
    assert agg["overall_controls_quality"] == D("2.00")
    assert agg["overall_residual"] == D("2.50")
    assert agg["overall_classification"] == "substantial"  # 2.50 → substantial band
    assert agg["customers_assessed"] == 3
    dist = agg["classification_distribution"]
    assert dist["medium"]["count"] == 1 and dist["substantial"]["count"] == 2
    assert dist["low"]["count"] == 0 and dist["high"]["count"] == 0
    assert dist["substantial"]["pct"] == pytest.approx(66.67, abs=0.01)


def test_unscored_tail_and_completeness():
    agg = _agg([_score("c1", "2.00", "3.00", "2.00", "medium")], current_customers_without_score=3)
    assert agg["customers_assessed"] == 1
    assert agg["current_customers_without_score"] == 3
    assert agg["score_completeness"] == D("0.250")  # 1 / (1+3)


def test_empty_book_raises_fail_closed():
    with pytest.raises(ValueError, match="no champion-scored"):
        _agg([])


def test_channel_not_decomposable_marker_never_fabricated():
    # one row predates the channel_scored snapshot (None) → channel is NOT decomposable
    scores = [
        _score("c1", "2.00", "3.00", "2.00", "medium", channel="standard"),
        _score("c2", "2.00", "3.00", "2.00", "medium", channel=None),
    ]
    agg = _agg(scores)
    assert agg["channel_decomposable"] is False
    # the marker, never a fabricated distribution
    assert agg["exposure_by_channel"] == {
        "_marker": "not_decomposable",
        "reason": "population predates channel_scored snapshot"}


def test_channel_decomposable_when_all_present():
    scores = [
        _score("c1", "2.00", "3.00", "2.00", "medium", channel="standard"),
        _score("c2", "2.00", "3.00", "2.00", "medium", channel="non_face_to_face"),
    ]
    agg = _agg(scores)
    assert agg["channel_decomposable"] is True
    assert set(agg["exposure_by_channel"]) == {"standard", "non_face_to_face"}


def test_methodology_homogeneous_flags_mixed_versions():
    same = [
        _score("c1", "2.00", "3.00", "2.00", "medium", rfv="rf-1"),
        _score("c2", "2.00", "3.00", "2.00", "medium", rfv="rf-1"),
    ]
    assert _agg(same)["methodology_homogeneous"] is True
    mixed = [
        _score("c1", "2.00", "3.00", "2.00", "medium", rfv="rf-1"),
        _score("c2", "2.00", "3.00", "2.00", "medium", rfv="rf-2"),  # different factor version
    ]
    assert _agg(mixed)["methodology_homogeneous"] is False


def test_exposure_by_geography_is_book_proxy():
    scores = [
        _score("c1", "2.00", "3.00", "2.00", "medium", country="NL"),
        _score("c2", "3.00", "2.00", "2.50", "substantial", country="NL"),
        _score("c3", "4.00", "1.00", "2.50", "substantial", country="RU"),
    ]
    geo = _agg(scores)["exposure_by_geography"]
    assert geo["NL"]["count"] == 2
    assert geo["RU"]["count"] == 1
