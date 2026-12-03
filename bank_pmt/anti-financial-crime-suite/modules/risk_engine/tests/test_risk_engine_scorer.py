"""Unit tests for the Risk Engine's pure scoring path — the AMLA RTS math and the deterministic
champion. No Spark: these exercise scoring_formula + DeterministicWeightedScorer directly, so they run in
any environment and pin the regulatory behaviour (tier bands, residual formula, renormalization,
fail-closed).

Run: ``python3 -m pytest tests/test_risk_engine_scorer.py`` (or ``python3 tests/test_risk_engine_scorer.py``).
"""
from __future__ import annotations

from decimal import Decimal as D

# `risk_engine` is importable via the editable install (`pip install -e modules/risk_engine`).
from risk_engine.core import scoring_formula as m  # noqa: E402
from risk_engine.core.schemas import RiskFeatures  # noqa: E402
from risk_engine.scorers.deterministic import DeterministicWeightedScorer  # noqa: E402

# the shipped default factor library — kept EXACTLY in sync with data_model/notebooks/seed_reference_tables.py
# FACTORS (test_shipped_config_matches_fixture asserts they never drift).
FACTORS = [
    ("customer", "pep_status", D("0.30")),
    ("customer", "adverse_media", D("0.20")),
    ("customer", "ownership_nominees", D("0.06")),
    ("customer", "ownership_indirect_control", D("0.045")),
    ("customer", "ownership_breadth", D("0.045")),
    ("customer", "sanctions_proximity", D("0.35")),
    ("product", "product_risk", D("0.55")),
    ("product", "cash_intensity", D("0.45")),
    ("product", "trade_finance", D("0.30")),
    ("channel", "non_face_to_face", D("0.40")),
    ("channel", "third_party_introduced", D("0.30")),
    ("channel", "correspondent_banking", D("0.30")),
    ("geography", "country_of_residence", D("0.50")),
    ("geography", "transaction_geography", D("0.50")),
]
VER = "2026.07-v1"
CQ = D("3.00")
CATEGORY_WEIGHTS = {"customer": D("0.25"), "product": D("0.25"),
                    "channel": D("0.25"), "geography": D("0.25")}


_SEGMENTS = ("retail_sme", "wealth", "corporate")


def _scorer(factors=FACTORS, category_weights=CATEGORY_WEIGHTS):
    # wrap the flat fixture into the per-segment shape (identical weights across lanes) — the
    # behavioural tests below assert the math, which is segment-independent for equal weights.
    return DeterministicWeightedScorer(
        {s: factors for s in _SEGMENTS},
        {s: category_weights for s in _SEGMENTS},
        risk_factors_version=VER)


def _score(features):
    return _scorer().score(features, risk_factors_version=VER, risk_category_weights_version=VER,
                           controls_quality=CQ, controls_quality_version=VER)


# ---- scoring_formula: tier bands ----
def test_tier_bands():
    assert m.classify(D("1.00")) == "low"
    assert m.classify(D("1.74")) == "low"
    assert m.classify(D("1.75")) == "medium"
    assert m.classify(D("2.49")) == "medium"
    assert m.classify(D("2.50")) == "substantial"
    assert m.classify(D("3.24")) == "substantial"
    assert m.classify(D("3.25")) == "high"
    assert m.classify(D("4.00")) == "high"


# ---- scoring_formula: residual formula (RSK-005, >= variant) ----
def test_residual_formula():
    assert m.residual_risk(D("3.00"), D("3.00")) == D("3.00")   # equal -> inherent (>= boundary)
    assert m.residual_risk(D("2.00"), D("3.00")) == D("2.00")   # controls stronger -> inherent
    assert m.residual_risk(D("4.00"), D("2.00")) == D("3.00")   # controls weaker  -> average
    assert m.residual_risk(D("3.00"), D("2.00")) == D("2.50")


def test_composite_requires_four_categories():
    ok = {"customer": D("2"), "product": D("2"), "channel": D("2"), "geography": D("2")}
    allobs = {c: True for c in ok}
    assert m.composite_inherent(ok, CATEGORY_WEIGHTS, allobs) == D("2.00")
    try:
        m.composite_inherent({"customer": D("2")}, CATEGORY_WEIGHTS, {"customer": True})
        raise AssertionError("expected ValueError on missing categories")
    except ValueError:
        pass


def test_score_result_exposes_the_versioned_category_weights_used():
    result = _score(RiskFeatures(
        customer_id="WEIGHTS", segment="retail_sme", country_of_residence="US",
        country_risk_level="low", country_risk_id="CR-US",
    ))
    assert result.category_weights == CATEGORY_WEIGHTS


def test_composite_renormalizes_over_observed_categories():
    # only customer + geography observed (product/channel absent); their scores must NOT be diluted
    # by the two unobserved categories. Composite = weighted mean over observed only.
    scores = {"customer": D("4"), "product": D("1"), "channel": D("1"), "geography": D("4")}
    observed = {"customer": True, "product": False, "channel": False, "geography": True}
    # renormalized over customer+geography (0.25 each) -> mean(4,4) = 4.00, NOT mean(4,1,1,4)=2.5
    assert m.composite_inherent(scores, CATEGORY_WEIGHTS, observed) == D("4.00")
    # nothing observed -> fail loud
    try:
        m.composite_inherent(scores, CATEGORY_WEIGHTS, {c: False for c in scores})
        raise AssertionError("expected ValueError when no category observed")
    except ValueError:
        pass


def test_fail_open_fix_unobserved_category_does_not_drag_to_low():
    # a high-risk-country customer where the channel + product categories have NO assessed data at all
    # (all their factors absent/None). Those categories are UNOBSERVED and must be EXCLUDED from the
    # composite, not counted as 1.00. Composite over the 2 observed categories = mean(customer 1.00,
    # geography 4.00) = 2.50 (substantial). WITHOUT the fix it would be mean(1,1,1,4) = 1.75 — pulled
    # two tiers lower purely because that data was missing. That downward drift is the fail-open cured.
    f = RiskFeatures(customer_id="FO", segment="retail_sme", country_of_residence="IR",
                     country_risk_level="high", country_risk_id="CR-IR",
                     # explicitly unassessed product + channel (no False defaults sneaking in as observed)
                     product_risk_input=None, cash_intensity=None, trade_finance=None,
                     correspondent_banking=None, non_face_to_face=None, third_party_introduced=None)
    r = _score(f)
    assert not r.category_scores["channel"].observed   # channel excluded (all factors None)
    assert not r.category_scores["product"].observed   # product excluded (all factors None)
    assert r.category_scores["geography"].observed and r.category_scores["geography"].score == D("4.00")
    assert r.inherent_risk == D("2.50")                # renormalized over 2 observed, not diluted to 1.75
    assert r.score_completeness == D("0.500")          # 2 of 4 equal-weighted categories observed


def test_score_completeness_full_when_all_observed():
    hot = RiskFeatures(customer_id="FC", segment="corporate", country_of_residence="IR",
                       country_risk_level="high", country_risk_id="CR-IR", pep_status="pep",
                       adverse_media_count=2, sanctions_proximity=True, has_nominees=True, has_indirect_control=False, bo_count=2,
                       product_risk_input=D("3.0"), correspondent_banking=True, trade_finance=True,
                       non_face_to_face=True, third_party_introduced=True)
    r = _score(hot)
    assert r.score_completeness == D("1.000")


def test_product_risk_input_is_consumed():
    base = dict(segment="corporate", country_of_residence="NL", country_risk_level="low",
                country_risk_id="CR-NL", non_face_to_face=False, third_party_introduced=False,
                has_nominees=False, has_indirect_control=False, bo_count=2)
    low_prod = _score(RiskFeatures(customer_id="P1", product_risk_input=D("1.0"), **base))
    high_prod = _score(RiskFeatures(customer_id="P2", product_risk_input=D("4.0"), **base))
    # a higher product-risk input must raise the product category score
    assert high_prod.category_scores["product"].score > low_prod.category_scores["product"].score


# ---- deterministic scorer: clean case is low, hot case is high ----
def test_clean_retail_is_low():
    clean = RiskFeatures(customer_id="C1", segment="retail_sme", country_of_residence="NL",
                         country_risk_level="low", country_risk_id="CR-NL", pep_status="none",
                         adverse_media_count=0, sanctions_proximity=False, has_nominees=None, has_indirect_control=None, bo_count=None,
                         cash_intensity=0.0, non_face_to_face=False, third_party_introduced=False)
    r = _score(clean)
    assert r.risk_classification == "low"
    assert r.inherent_risk == D("1.00")
    assert r.scoring_model_version == f"det-{VER}"


def test_hot_corporate_is_high():
    hot = RiskFeatures(customer_id="C2", segment="corporate", country_of_residence="IR",
                       country_risk_level="high", country_risk_id="CR-IR", pep_status="pep",
                       adverse_media_count=4, sanctions_proximity=True, has_nominees=True, has_indirect_control=True, bo_count=5,
                       cash_intensity=0.8, correspondent_banking=True, trade_finance=True,
                       non_face_to_face=True, third_party_introduced=True)
    r = _score(hot)
    assert r.risk_classification in ("substantial", "high")
    assert r.inherent_risk > D("3.00")
    # composite is the mean of the four category scores (within rounding)
    cats = [r.category_scores[c].score for c in ("customer", "product", "channel", "geography")]
    assert abs(r.inherent_risk - sum(cats) / D(4)) <= D("0.01")


# ---- renormalization: an absent factor does not drag the score toward low ----
def test_renormalization_excludes_absent_factors():
    # a legal-entity-less individual with ONLY a high country tier should score geography high,
    # not be diluted by the absent transaction_geography factor
    f = RiskFeatures(customer_id="C3", segment="retail_sme", country_of_residence="IR",
                     country_risk_level="high", country_risk_id="CR-IR",
                     transaction_geography_level=None)  # absent flow factor
    r = _score(f)
    # geography category rests on the present country factor alone -> maximum (4.00), not halved
    assert r.category_scores["geography"].score == D("4.00")
    present = [c for c in r.category_scores["geography"].contributions if c.factor_name == "transaction_geography"]
    assert present and present[0].present is False


def test_optional_investigation_factors_preserve_onboarding_score_and_raise_confirmed_case():
    investigation = [
        ("customer", "investigation_confirmed_alias", D("9.9999")),
        ("customer", "investigation_undisclosed_beneficial_owner", D("9.9999")),
        ("product", "investigation_source_of_funds_variance", D("9.9999")),
        ("channel", "investigation_structuring_pattern", D("9.9999")),
        ("channel", "investigation_related_party_round_tripping", D("9.9999")),
        ("geography", "investigation_related_party_network", D("9.9999")),
    ]
    demo_weights = {"customer": D("0.30"), "product": D("0.25"),
                    "channel": D("0.15"), "geography": D("0.30")}
    old = _scorer(factors=FACTORS, category_weights=demo_weights)
    extended = _scorer(factors=FACTORS + investigation, category_weights=demo_weights)
    base = dict(
        customer_id="ORG-US-0417", segment="corporate", country_of_residence="US",
        country_risk_level="low", country_risk_id="CR-DEMO-US",
        transaction_geography_level="high", pep_status="none", adverse_media_count=1,
        sanctions_proximity=False, has_nominees=False, has_indirect_control=True, bo_count=1,
        product_risk_input=D("4.00"), cash_intensity=0.60, trade_finance=False,
        correspondent_banking=True, non_face_to_face=True, third_party_introduced=True,
    )
    kwargs = dict(risk_factors_version=VER, risk_category_weights_version=VER,
                  controls_quality=D("2.66"), controls_quality_version="2026.08-controls-v5-investigations")
    before = old.score(RiskFeatures(**base), **kwargs)
    absent = extended.score(RiskFeatures(**base), **kwargs)
    assert absent.residual_risk == before.residual_risk
    assert absent.inherent_risk == before.inherent_risk
    assert all(
        not contribution.present
        for category in absent.category_scores.values()
        for contribution in category.contributions
        if contribution.factor_name.startswith("investigation_")
    )

    confirmed = extended.score(RiskFeatures(
        **base, structuring_pattern_score=1.0, source_of_funds_variance_ratio=1.0,
        related_party_round_tripping=True, confirmed_alias=True,
        undisclosed_beneficial_owner=True,
    ), **kwargs)
    assert confirmed.inherent_risk == D("3.89")
    assert confirmed.residual_risk == D("3.28")
    assert confirmed.risk_classification == "high"


def test_unknown_investigation_evidence_is_absent_not_low():
    features = RiskFeatures(
        customer_id="UNKNOWN-EVIDENCE", segment="retail_sme", country_of_residence="US",
        country_risk_level="low", country_risk_id="CR-DEMO-US",
    )
    from risk_engine.scorers.deterministic import FACTOR_FEATURE_MAP
    for factor in (
        "investigation_structuring_pattern", "investigation_source_of_funds_variance",
        "investigation_related_party_round_tripping", "investigation_confirmed_alias",
        "investigation_undisclosed_beneficial_owner", "investigation_related_party_network",
    ):
        assert FACTOR_FEATURE_MAP[factor](features) == (0.0, False)


def test_demo_onboarding_scores_are_pinned_before_investigation_deployment():
    investigation = [
        ("customer", "investigation_confirmed_alias", D("9.9999")),
        ("customer", "investigation_undisclosed_beneficial_owner", D("9.9999")),
        ("product", "investigation_source_of_funds_variance", D("9.9999")),
        ("channel", "investigation_structuring_pattern", D("9.9999")),
        ("channel", "investigation_related_party_round_tripping", D("9.9999")),
        ("geography", "investigation_related_party_network", D("9.9999")),
    ]
    corporate_overrides = {
        "pep_status": D("0.20"), "adverse_media": D("0.10"),
        "ownership_nominees": D("0.20"), "ownership_indirect_control": D("0.15"),
        "ownership_breadth": D("0.15"), "sanctions_proximity": D("0.20"),
    }
    corporate = [(category, name, corporate_overrides.get(name, weight))
                 for category, name, weight in FACTORS]
    scorer = DeterministicWeightedScorer(
        {"retail_sme": FACTORS + investigation, "corporate": corporate + investigation},
        {
            "retail_sme": {"customer": D("0.30"), "product": D("0.15"),
                           "channel": D("0.15"), "geography": D("0.40")},
            "corporate": {"customer": D("0.30"), "product": D("0.25"),
                          "channel": D("0.15"), "geography": D("0.30")},
        },
        risk_factors_version="2026.08-v4-investigations-preserve-onboarding",
    )
    common = dict(country_of_residence="US", country_risk_level="low",
                  country_risk_id="CR-US", pep_status="none", adverse_media_count=0,
                  sanctions_proximity=False)
    cases = [
        (RiskFeatures(
            customer_id="CUST-US-4471902", segment="retail_sme",
            product_risk_input=D("1.35"), cash_intensity=0.05, trade_finance=False,
            correspondent_banking=False, non_face_to_face=True,
            third_party_introduced=False, **common,
        ), D("1.21")),
        (RiskFeatures(
            customer_id="ORG-US-2207", segment="corporate", has_nominees=False,
            has_indirect_control=False, bo_count=1, product_risk_input=D("3.20"),
            cash_intensity=0.85, trade_finance=False, correspondent_banking=False,
            non_face_to_face=True, third_party_introduced=True, **common,
        ), D("1.77")),
        (RiskFeatures(
            customer_id="ORG-US-0417", segment="corporate", has_nominees=False,
            has_indirect_control=True, bo_count=1, product_risk_input=D("4.00"),
            cash_intensity=0.60, trade_finance=False, correspondent_banking=True,
            non_face_to_face=True, third_party_introduced=True,
            transaction_geography_level="high", **common,
        ), D("2.51")),
    ]
    for features, expected in cases:
        result = scorer.score(
            features, risk_factors_version="2026.08-v4-investigations-preserve-onboarding",
            risk_category_weights_version="2026.08-v4-investigations-preserve-onboarding",
            controls_quality=D("2.66"),
            controls_quality_version="2026.08-controls-v5-investigations",
        )
        assert result.risk_score == expected, features.customer_id


# ---- fail-closed: missing residence-country tier raises, no score ----
def test_fail_closed_on_missing_country():
    bad = RiskFeatures(customer_id="C4", segment="retail_sme", country_of_residence="ZZ",
                       country_risk_level=None, country_risk_id=None)
    try:
        _score(bad)
        raise AssertionError("expected fail-closed ValueError")
    except ValueError as e:
        assert "fail-closed" in str(e)


# ---- ownership opacity: the three raw factors differentiate a complex entity from a simple one ----
def test_ownership_opacity_raises_entity_score():
    base = dict(segment="corporate", country_of_residence="NL", country_risk_level="low",
                country_risk_id="CR-NL", non_face_to_face=False, third_party_introduced=False)
    # simple entity: 2 direct owners, no nominees, no layers → all three ownership factors 0.0
    simple = _score(RiskFeatures(customer_id="S", has_nominees=False, has_indirect_control=False,
                                 bo_count=2, **base))
    # complex entity: nominees + indirect control + >3 owners → all three ownership factors 1.0
    complex_ = _score(RiskFeatures(customer_id="X", has_nominees=True, has_indirect_control=True,
                                   bo_count=5, **base))
    # the complex ownership must lift the customer category (and thus the inherent score)
    assert complex_.category_scores["customer"].score > simple.category_scores["customer"].score
    assert complex_.inherent_risk > simple.inherent_risk


def test_ownership_factors_absent_for_individuals():
    # an individual sends None for all three ownership facts → they are absent, not zero-risk
    indiv = RiskFeatures(customer_id="I", segment="retail_sme", country_of_residence="NL",
                         country_risk_level="low", country_risk_id="CR-NL",
                         has_nominees=None, has_indirect_control=None, bo_count=None,
                         non_face_to_face=False, third_party_introduced=False)
    r = _score(indiv)
    own = [c for c in r.category_scores["customer"].contributions
           if c.factor_name.startswith("ownership_")]
    assert own and all(c.present is False for c in own)   # present=False → renormalized out


# ---- unknown factor in config is rejected at construction ----
def test_unknown_factor_rejected():
    try:
        _scorer(factors=[("customer", "made_up_factor", D("1.0"))])
        raise AssertionError("expected ValueError on unmapped factor")
    except ValueError as e:
        assert "no feature mapping" in str(e)


# ---- per-segment: an unknown/uncovered segment fails closed ----
def test_unknown_segment_fails_closed():
    # a scorer configured for only retail must refuse to score a corporate customer (fail-closed)
    sc = DeterministicWeightedScorer({"retail_sme": FACTORS}, {"retail_sme": CATEGORY_WEIGHTS},
                                     risk_factors_version=VER)
    corp = RiskFeatures(customer_id="C", segment="corporate", country_of_residence="NL",
                        country_risk_level="low", country_risk_id="CR-NL")
    try:
        sc.score(corp, risk_factors_version=VER, risk_category_weights_version=VER,
                 controls_quality=CQ, controls_quality_version=VER)
        raise AssertionError("expected fail-closed on uncovered segment")
    except ValueError as e:
        assert "segment" in str(e).lower()


def test_per_segment_weights_change_the_score():
    # the same customer scored under two different segment weightings must differ — proves segment
    # selection is load-bearing (corporate weights ownership far higher than retail here).
    feats = dict(country_of_residence="NL", country_risk_level="low", country_risk_id="CR-NL",
                 has_nominees=True, has_indirect_control=True, bo_count=5,
                 non_face_to_face=False, third_party_introduced=False)
    heavy = [(c, n, D("0.40") if n.startswith("ownership_") else w) for c, n, w in FACTORS]
    sc = DeterministicWeightedScorer(
        {"retail_sme": FACTORS, "corporate": heavy},
        {"retail_sme": CATEGORY_WEIGHTS, "corporate": CATEGORY_WEIGHTS},
        risk_factors_version=VER)
    r_retail = sc.score(RiskFeatures(customer_id="R", segment="retail_sme", **feats),
                        risk_factors_version=VER, risk_category_weights_version=VER,
                        controls_quality=CQ, controls_quality_version=VER)
    r_corp = sc.score(RiskFeatures(customer_id="X", segment="corporate", **feats),
                      risk_factors_version=VER, risk_category_weights_version=VER,
                      controls_quality=CQ, controls_quality_version=VER)
    assert r_corp.category_scores["customer"].score > r_retail.category_scores["customer"].score


def test_shipped_config_matches_fixture():
    # Guard against the fixture drifting from what afc_data_model_seed_reference actually ships. Config now ships
    # PER-SEGMENT: BASE_FACTORS + FACTOR_OVERRIDES + CATEGORY_WEIGHTS_BY_SEGMENT. Assert the fixture's
    # flat FACTORS equals the shipped BASE_FACTORS, and every shipped factor has a deriver.
    import ast
    import os

    cfg_path = os.path.join(os.path.dirname(__file__), "..", "..", "..", "data_model", "notebooks", "seed_reference_tables.py")
    tree = ast.parse(open(cfg_path).read())
    base = overrides = catweights = segments = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and node.targets and isinstance(node.targets[0], ast.Name):
            nm = node.targets[0].id
            if nm == "BASE_FACTORS":
                base = [(t[0], t[1], D(str(t[2]))) for t in ast.literal_eval(node.value)]
            elif nm == "CATEGORY_WEIGHTS_BY_SEGMENT":
                catweights = {s: {c: D(str(w)) for c, w in cw.items()}
                              for s, cw in ast.literal_eval(node.value).items()}
            elif nm == "SEGMENTS":
                segments = tuple(ast.literal_eval(node.value))
    assert base is not None, "could not find BASE_FACTORS in seed_reference_tables.py"
    assert {(c, n, w) for c, n, w in FACTORS} == {(c, n, w) for c, n, w in base}, \
        "test fixture FACTORS drifted from shipped BASE_FACTORS"
    # every shipped category-weight column covers the 4 categories and sums to 1.00
    for seg, cw in catweights.items():
        assert set(cw) == {"customer", "product", "channel", "geography"}, f"{seg} missing a category"
        assert abs(sum(cw.values()) - D("1.00")) < D("0.001"), f"{seg} category weights != 1.00"
    assert set(segments) == set(catweights) == set(_SEGMENTS)
    from risk_engine.scorers.deterministic import FACTOR_FEATURE_MAP
    assert {n for _, n, _ in base} <= set(FACTOR_FEATURE_MAP), \
        "a shipped factor has no deriver in FACTOR_FEATURE_MAP"


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print(f"pass  {fn.__name__}")
    print(f"\nALL {len(fns)} TESTS PASSED")
