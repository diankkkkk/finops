"""T4L (gate-2 AC-7/AC-8): the screens' sources trace to the champion T4 run; a shifted window fails the trace."""

from src.gates import plants
from src.gates import t4_live_check as L

T4 = [{"scope": "hero", "n_good": 25699, "n_fraud": 773, "fdr_baseline": 0.128021, "fdr_inhouse": 0.073349,
       "catch_baseline": 0.831824, "catch_inhouse": 0.862872},
      {"scope": "T3PXTRV", "n_good": 18611, "n_fraud": 318, "fdr_baseline": 0.0809199, "fdr_inhouse": 0.0602869,
       "catch_baseline": 0.7672956, "catch_inhouse": 0.7861635},
      {"scope": "T3OXTRV", "n_good": 10043, "n_fraud": 411, "fdr_baseline": 0.1716619, "fdr_inhouse": 0.0677089,
       "catch_baseline": 0.8783455, "catch_inhouse": 0.9051095},
      {"scope": "T3MXTRV", "n_good": 5015, "n_fraud": 71, "fdr_baseline": 0.1730808, "fdr_inhouse": 0.0388833,
       "catch_baseline": 0.8732394, "catch_inhouse": 0.9154930}]


def sm_from(t4, shift=0.0):
    out = []
    for t in t4:
        scope, code = ("hero", "HERO") if t["scope"] == "hero" else ("segment", t["scope"])
        for src, (f, c) in L.PAIRS.items():
            out.append({"scope": scope, "segment_code": code, "score_source": src, "n_good": t["n_good"],
                        "n_fraud": t["n_fraud"], "false_decline_rate": t[f] + shift, "fraud_catch": t[c]})
    return out


def test_the_live_trace_passes_when_segment_metrics_equal_the_t4_rows():
    assert L.trace_mismatches(T4, sm_from(T4)) == []


def test_a_shifted_window_fails_the_trace_and_names_each_field():
    bad = L.trace_mismatches(T4, sm_from(T4, shift=0.01))
    assert len(bad) == 8 and all(" fdr: " in b for b in bad)
    assert L.trace_mismatches(T4, sm_from(T4)[:-1]) == ["T3MXTRV issuer_inhouse: no segment_metrics row"]


def test_the_replay_equals_the_counts_derived_from_the_t4_rows():
    codes = ["T3MXTRV", "T3OXTRV", "T3PXTRV"]
    replay = {"approvals_recovered": 2101, "fraud_caught_baseline": 667, "fraud_caught_proposed": 687}
    assert L.replay_mismatches(T4, codes, replay) == []
    assert L.replay_mismatches(T4, codes, {**replay, "approvals_recovered": 2110}) == [
        "replay approvals_recovered: 2110 vs derived 2101"]


def test_the_plant_is_registered():
    assert plants.check("T4L", "shift_window") == "shift_window"


def test_a_rate_undefined_on_both_sides_is_equal_but_not_on_one_side():
    t4 = [{**T4[1], "catch_baseline": None, "catch_inhouse": None}]
    sm = [{**r, "fraud_catch": None} for r in sm_from(t4)]
    assert L.trace_mismatches(t4, sm) == []
    assert L.trace_mismatches(t4, sm_from([{**T4[1], "catch_baseline": None, "catch_inhouse": None}])[:1] + sm[1:]) == []
    one_sided = [{**sm[0], "fraud_catch": 0.5}] + sm[1:]
    assert L.trace_mismatches(t4, one_sided) == ["T3PXTRV network_di catch: T4 None vs segment_metrics 0.5"]
