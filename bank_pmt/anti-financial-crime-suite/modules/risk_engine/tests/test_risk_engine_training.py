"""Unit tests for the learning pipeline — the "machine" we build and rehearse before real data.

These prove the pipeline end-to-end on the throwaway synthetic frame: build → train → the learned
scorer implements the interface and produces a valid AMLA decomposition → evaluate does a temporal
head-to-head vs the champion and makes a promote/reject call. They do NOT assert the model is good
(it's trained on fabricated labels); they assert the MACHINE works and fails loud on bad input.

Run: python3 tests/test_risk_engine_training.py   (or pytest)
"""
from __future__ import annotations

from decimal import Decimal as D

# `risk_engine` is importable via the editable install (`pip install -e modules/risk_engine`).
from risk_engine.core.schemas import RiskFeatures  # noqa: E402
from risk_engine.core.scorer import RiskScorer  # noqa: E402
from risk_engine.scorers.ml import LearnedRiskScorer  # noqa: E402
from risk_engine.training import evaluate as ev  # noqa: E402
from risk_engine.training import train as tr  # noqa: E402
from risk_engine.training.dataset import TrainingFrame, synthetic_rehearsal_frame  # noqa: E402

VER = "rehearsal-v1"
CQ = D("3.00")


def test_synthetic_frame_is_learnable():
    f = synthetic_rehearsal_frame()
    assert f.n >= 50 and 10 <= f.positives <= f.n - 10, "rehearsal frame must have both classes"
    assert len(f.feature_names) == len(f.categories)


def test_train_produces_a_valid_riskscorer():
    scorer = tr.train_scorer(synthetic_rehearsal_frame(), scoring_model_version=VER)
    assert isinstance(scorer, LearnedRiskScorer)
    assert isinstance(scorer, RiskScorer)   # implements the pluggable interface
    # it scores a real customer and yields a valid AMLA decomposition
    f = RiskFeatures(customer_id="T", segment="retail_sme", country_of_residence="IR",
                     country_risk_level="high", country_risk_id="CR-IR", pep_status="pep",
                     sanctions_proximity=True, non_face_to_face=False, third_party_introduced=False,
                     correspondent_banking=False, has_nominees=None, has_indirect_control=None, bo_count=None, product_risk_input=D("3.0"))
    r = scorer.score(f, risk_factors_version=VER, risk_category_weights_version=VER,
                     controls_quality=CQ, controls_quality_version=VER)
    assert D("1.00") <= r.residual_risk <= D("4.00")
    assert r.risk_classification in ("low", "medium", "substantial", "high")
    assert set(r.category_scores) == {"customer", "product", "channel", "geography"}
    assert r.scoring_model_version == VER


def test_train_fails_loud_on_too_few_rows():
    tiny = TrainingFrame(feature_names=["geography.country_of_residence"], categories=["geography"],
                         X=[[0.0]] * 10, y=[0] * 10, scored_at=["2025-01-01T00:00:00"] * 10)
    try:
        tr.train_scorer(tiny, scoring_model_version=VER)
        raise AssertionError("expected fail-loud on too few rows")
    except ValueError as e:
        assert "refusing to train" in str(e)


def test_train_fails_loud_on_single_class():
    f = synthetic_rehearsal_frame()
    allzero = TrainingFrame(feature_names=f.feature_names, categories=f.categories,
                            X=f.X, y=[0] * f.n, scored_at=f.scored_at)  # no positives
    try:
        tr.train_scorer(allzero, scoring_model_version=VER)
        raise AssertionError("expected fail-loud on single-class labels")
    except ValueError as e:
        assert "class imbalance" in str(e)


def test_evaluate_runs_headtohead_and_makes_a_call():
    frame = synthetic_rehearsal_frame()
    scorer = tr.train_scorer(frame, scoring_model_version=VER)
    names = frame.feature_names

    def _row_to_features(row):
        g = {n: v for n, v in zip(names, row)}
        return RiskFeatures(
            customer_id="E", segment="retail_sme",
            country_of_residence="XX", country_risk_id="CR-XX",
            country_risk_level=("high" if g["geography.country_of_residence"] >= 0.99 else "medium"
                                if g["geography.country_of_residence"] >= 0.34 else "low"),
            pep_status=("pep" if g["customer.pep_status"] >= 0.5 else "none"),
            sanctions_proximity=g["customer.sanctions_proximity"] >= 0.5,
            adverse_media_count=int(round(g["customer.adverse_media"] * 4)),
            product_risk_input=D(str(1 + 3 * g["product.product_risk"])),
            non_face_to_face=False, third_party_introduced=False, correspondent_banking=False,
            has_nominees=None, has_indirect_control=None, bo_count=None,
        )

    # champion = a flat scorer (no learned signal) so the learned challenger should win on this
    # frame with a KNOWN generating rule; challenger = the trained model. Both return residual.
    def champ_fn(row):
        return 2.0   # constant: knows nothing -> AUC ~ 0.5
    def chal_fn(row):
        r = scorer.score(_row_to_features(row), risk_factors_version=VER,
                         risk_category_weights_version=VER, controls_quality=CQ,
                         controls_quality_version=VER)
        return float(r.residual_risk)

    res = ev.evaluate(frame, champ_fn, chal_fn)
    assert res.n_test > 0 and 0 <= res.base_rate <= 1
    # the learned model should out-rank a know-nothing champion on the synthetic signal
    assert res.challenger_auc >= res.champion_auc
    assert isinstance(res.recommend_promote, bool)
    assert res.reason


def test_auc_helper_sanity():
    # perfect separation -> AUC 1.0 ; reversed -> 0.0 ; no positives -> nan
    assert ev._auc([0.9, 0.8, 0.1, 0.2], [1, 1, 0, 0]) == 1.0
    assert ev._auc([0.1, 0.2, 0.9, 0.8], [1, 1, 0, 0]) == 0.0
    import math
    assert math.isnan(ev._auc([0.5, 0.6], [0, 0]))


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"pass  {fn.__name__}")
    print(f"\nALL {len(fns)} TRAINING-PIPELINE TESTS PASSED")
