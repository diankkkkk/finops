"""T4 method (Design, T4 method): t* from validation at equal catch, FDR and catch on test, and
the swap plant reproducing the baseline cannot pass."""
import numpy as np
import pandas as pd

from src.gates import t4_offline_eval as T4


def frame(rng, n, n_fraud, separation):
    is_fraud = np.zeros(n, bool)
    is_fraud[:n_fraud] = True
    base = np.where(is_fraud, rng.normal(780, 60, n), rng.normal(600, 90, n))
    inhouse = np.where(is_fraud, rng.normal(500 + separation, 80, n), rng.normal(300, 80, n))
    return pd.DataFrame({"is_fraud": is_fraud, "baseline_declined": base >= 700, "score": inhouse, "network": base})


def test_t_star_is_highest_threshold_at_target_catch():
    scores = np.array([900, 800, 700, 600, 100, 50])
    fraud = np.array([True, True, True, True, False, False])
    assert T4.choose_t_star(scores, fraud, 0.75) == 700  # 3 of 4 fraud caught
    assert T4.choose_t_star(scores, fraud, 0.76) == 600
    assert T4.choose_t_star(scores, fraud, 1.0) == 600


def test_separating_model_passes_and_swap_fails():
    rng = np.random.default_rng(1)
    val, test = frame(rng, 20000, 200, 450), frame(rng, 30000, 300, 450)
    good = T4.evaluate(val, test)
    assert good["passed"] and good["relative_reduction"] > 0.3
    swap = T4.evaluate(val.assign(score=val.network), test.assign(score=test.network))
    assert not swap["passed"]
    # The baseline's own score at the margin's higher catch pays for it in false declines.
    assert swap["relative_reduction"] < 0
    swap0 = T4.evaluate(val.assign(score=val.network), test.assign(score=test.network), z=0.0)
    assert not swap0["passed"] and abs(swap0["relative_reduction"]) < 0.1


def test_bootstrap_interval_brackets_point_estimate():
    rng = np.random.default_rng(2)
    test = frame(rng, 30000, 300, 450)
    declined_in = test.score >= 600
    rr = T4.relative_reduction(T4.rates(declined_in, test.is_fraud)["fdr"], T4.rates(test.baseline_declined, test.is_fraud)["fdr"])
    lo, hi = T4.bootstrap_interval(test.baseline_declined, declined_in, test.is_fraud, n=200)
    assert lo <= rr <= hi


def test_catch_margin_adds_two_standard_errors():
    # 94.0% baseline catch on 248 validation fraud: SE = sqrt(.94 * .06 / 248) = 0.01508.
    assert abs(T4.target_catch(0.94, 248) - (0.94 + 2 * 0.0150806)) < 1e-6
    assert T4.target_catch(0.99, 10) == 1.0  # capped
    assert T4.target_catch(0.5, 0) == 0.5


def test_catch_margin_lowers_t_star_and_z0_is_the_old_rule():
    rng = np.random.default_rng(3)
    val, test = frame(rng, 20000, 250, 300), frame(rng, 30000, 300, 300)
    old, new = T4.evaluate(val, test, z=0.0), T4.evaluate(val, test)
    base = T4.rates(val.baseline_declined, val.is_fraud)["catch"]
    assert old["target_catch"] == base
    assert old["t_star"] == T4.choose_t_star(val.score, val.is_fraud, base)  # plant: z=0 reproduces the pre-margin rule
    assert new["target_catch"] > base and new["t_star"] < old["t_star"]
    assert new["validation"]["inhouse"]["catch"] >= new["target_catch"]


def test_shuffled_scores_fail_and_name_the_clause():
    rng = np.random.default_rng(4)
    val, test = frame(rng, 20000, 250, 450), frame(rng, 30000, 300, 450)
    good = T4.evaluate(val, test)
    assert good["passed"] and good["failed_clause"] is None
    shuf = T4.evaluate(val.assign(score=rng.permutation(val.score.to_numpy())),
                       test.assign(score=rng.permutation(test.score.to_numpy())))
    assert not shuf["passed"] and shuf["failed_clause"] in ("fdr", "both")


def test_paired_catch_interval_brackets_the_difference():
    rng = np.random.default_rng(5)
    test = frame(rng, 30000, 300, 450)
    declined_in = test.score >= 600
    d = T4.rates(declined_in, test.is_fraud)["catch"] - T4.rates(test.baseline_declined, test.is_fraud)["catch"]
    lo, hi = T4.paired_catch_interval(test.baseline_declined, declined_in, test.is_fraud, n=300)
    assert lo <= d <= hi


def test_no_validation_fraud_fails_the_gate_cleanly():
    rng = np.random.default_rng(6)
    val, test = frame(rng, 5000, 0, 450), frame(rng, 30000, 300, 450)
    res = T4.evaluate(val, test)
    assert res["t_star"] == float("inf") and not res["passed"] and res["failed_clause"] in ("catch", "both")


def matrix_frame(rng, seg, n, n_fraud, sep):
    """One segment, both splits; sep[source] = how far that source's fraud scores sit above the goods."""
    out = []
    for split in ("validation", "test"):
        f = np.zeros(n, bool); f[:n_fraud] = True
        d = {"split": split, "segment_code": seg, "is_fraud": f}
        for src in T4.MATRIX_SOURCES:
            d[src] = rng.normal(0, 1, n) + np.where(f, sep[src], 0.0)
        out.append(pd.DataFrame(d))
    return pd.concat(out, ignore_index=True)


def test_source_matrix_names_the_lowest_fdr_source_per_segment():
    rng = np.random.default_rng(7)
    hero = matrix_frame(rng, "T3OXTRV", 40000, 1000, {"network_di": 1.0, "plaid": 0.2, "ews": 0.3, "issuer_inhouse": 3.0})
    young = matrix_frame(rng, "T1ODRET", 40000, 1000, {"network_di": 0.5, "plaid": 0.4, "ews": 3.0, "issuer_inhouse": 0.8})
    thin = matrix_frame(rng, "T2PDGRO", 20000, 10, {s: 2.0 for s in T4.MATRIX_SOURCES})  # under min fraud: left out
    rows = T4.source_matrix(pd.concat([hero, young, thin]))
    assert {r["segment_code"] for r in rows} == {"T3OXTRV", "T1ODRET"}
    assert all(abs(r["catch"] - 0.80) < 0.05 for r in rows)  # same 80% catch, chosen on validation
    summ = T4.matrix_summary(rows, ("T3OXTRV",))
    assert summ["non_issuer_segments"] == ["T1ODRET"] and summ["issuer_lowest_in_hero"]
    # plant: a signal-free issuer model is no longer lowest in the hero segment
    shuf = hero.assign(issuer_inhouse=rng.permutation(hero.issuer_inhouse.to_numpy()))
    assert not T4.matrix_summary(T4.source_matrix(shuf), ("T3OXTRV",))["issuer_lowest_in_hero"]
