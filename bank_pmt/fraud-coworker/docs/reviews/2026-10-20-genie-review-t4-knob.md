Databricks Genie CLI v0.1.0-beta.2
--------
workdir: ~/fraud-false-decline-demo-t4
model: gpt-5.6-sol
provider: databricks
approval: never
sandbox: read-only
reasoning effort: none
reasoning summaries: none
session id: 01a15ba3-3d28-79e0-8577-001734837848
--------
user
changes against 'c98339f'
exec
/bin/zsh -lc 'git diff --stat c98339fe810a35c470fee40114e11e033bb9306c && git diff --name-only c98339fe810a35c470fee40114e11e033bb9306c && find .. -name AGENTS.md -o -name AGENTS.override.md' in ~/fraud-false-decline-demo-t4
exec
/bin/zsh -lc 'git diff --find-renames c98339fe810a35c470fee40114e11e033bb9306c -- src/data/config/generator.yml src/data/generator/authorizations.py src/gates/plants.py src/gates/t4_offline_eval.py tests/gates/test_t4_offline.py tests/unit/test_hero_fraud_knob.py tests/unit/test_t4_method.py' in ~/fraud-false-decline-demo-t4
 succeeded in 101ms:
git: warning: confstr() failed with code 5: couldn't get path of DARWIN_USER_TEMP_DIR; using /tmp instead
git: error: couldn't create cache file '/tmp/xcrun_db-q9WX105y' (errno=Operation not permitted)
git: warning: confstr() failed with code 5: couldn't get path of DARWIN_USER_TEMP_DIR; using /tmp instead
git: error: couldn't create cache file '/tmp/xcrun_db-b2teLtmL' (errno=Operation not permitted)
diff --git a/src/data/config/generator.yml b/src/data/config/generator.yml
index d9ecb99..cddaa8c 100644
--- a/src/data/config/generator.yml
+++ b/src/data/config/generator.yml
@@ -1,6 +1,9 @@
 # Generator config (FR-4). Fixed seed. Every knob change for T4 is logged in the state file
 # Discoveries (R4); tuning reads the validation window only, never the test window.
-seed: 20261019
+# Fresh holdout (Genie A10, Spencer 2026-10-20): the knob and the T4 margin were set after a test-window
+# result on seed 20261019, so the rerun uses a seed whose test window nobody has seen.
+seed: 20261020
+holdout: {status: fresh_seed, previous_seed: 20261019, decided: "2026-10-20"}
 start_date: "2026-07-15"     # day 1; 90 days, last day 2026-10-12
 days: 90
 n_cardholders: 50000
@@ -50,10 +53,13 @@ hour_weights_local: [1, 0.5, 0.3, 0.3, 0.4, 0.8, 2, 4, 6, 7, 8, 9, 10, 9, 8, 8,
 
 fraud:
   # incidents per cardholder over the window; auths per incident = min + Poisson(extra)
-  card_testing: {rate: 0.0056, min_auths: 4, extra_auths: 4.0, amount: [0.5, 4.99], gap_s: [10, 90], cross_border: 0.5}
-  account_takeover: {rate: 0.0180, min_auths: 1, extra_auths: 1.5, median: 600.0, sigma: 0.6, gap_s: [60, 900], digital: 0.7}
+  card_testing: {rate: 0.00196, min_auths: 4, extra_auths: 4.0, amount: [0.5, 4.99], gap_s: [10, 90], cross_border: 0.5}
+  account_takeover: {rate: 0.0063, min_auths: 1, extra_auths: 1.5, median: 600.0, sigma: 0.6, gap_s: [60, 900], digital: 0.7}
   cross_border_cashout: {rate: 0.0150, min_auths: 2, extra_auths: 2.0, median: 1100.0, sigma: 0.5, gap_s: [120, 1800],
                          travel_mcc: 0.8, victim_t3_premium_share: 0.7, channel_mix: {online: 0.5, pos: 0.4, mobile: 0.1}}
+  # T4 knob iteration 1 (Spencer 2026-10-20): 2.7x hero-cohort cash-out over all days; card testing and account
+  # takeover rates scaled 0.35x (from 0.0056 and 0.0180) so overall prevalence stays inside AC-4 (0.12%-0.18%).
+  hero_fraud_mult: 2.7
   hour_uniform: true
   new_device_cnp: 0.9                                # fraud CNP auths on a device the card never used
 
diff --git a/src/data/generator/authorizations.py b/src/data/generator/authorizations.py
index 5533323..3968caa 100644
--- a/src/data/generator/authorizations.py
+++ b/src/data/generator/authorizations.py
@@ -121,6 +121,13 @@ def fraud(cfg, hidden, chunk, rng):
         f = fc[kind]
         victims, sizes = _incidents(rng, f, n_ch, pool if kind == "cross_border_cashout" else None,
                                     f.get("victim_t3_premium_share", 0.0))
+        mult = fc.get("hero_fraud_mult", 1.0)
+        if kind == "cross_border_cashout" and mult > 1.0 and len(pool):
+            # T4 knob (iteration 1, Spencer 2026-10-20): more cash-out incidents on 5y+ premium cards, spread
+            # uniformly over all days like the rest, so validation and test keep the same fraud mix.
+            k = rng.poisson(f["rate"] * n_ch * f.get("victim_t3_premium_share", 0.0) * (mult - 1.0))
+            victims = np.r_[victims, pool[rng.integers(len(pool), size=k)]]
+            sizes = np.r_[sizes, f["min_auths"] + rng.poisson(f["extra_auths"], size=k)]
         if not len(victims):
             continue
         ch = np.repeat(victims, sizes)
diff --git a/src/gates/plants.py b/src/gates/plants.py
index b0e54fe..dddc754 100644
--- a/src/gates/plants.py
+++ b/src/gates/plants.py
@@ -4,7 +4,7 @@ counts. `none` is the real run.
 PLANTS = {
     "T1": ("delay_60ms",),
     "T2": ("drop_reasons",),
-    "T4": ("swap_scores",),
+    "T4": ("swap_scores", "inhouse_shuffled"),
     "T7": ("pan_row",),
 }
 NONE = "none"
diff --git a/src/gates/t4_offline_eval.py b/src/gates/t4_offline_eval.py
index 8912c31..8226c6d 100644
--- a/src/gates/t4_offline_eval.py
+++ b/src/gates/t4_offline_eval.py
@@ -2,10 +2,14 @@
 
 Baseline decline = auth_status 'declined' (routing version 1, network DI plus static rules).
 In-house decline = issuer_inhouse score >= t*, where t* is the highest threshold whose
-hero-cohort fraud catch on the VALIDATION window is at least the baseline's validation catch.
+hero-cohort fraud catch on the VALIDATION window is at least the baseline's validation catch
+plus a margin of CATCH_MARGIN_Z binomial standard errors (amended by Spencer 2026-10-20: matching
+catch exactly on validation makes the test comparison a coin flip).
 t* is never tuned on the test window. Pass when, on test, FDR_inhouse <= 0.70 * FDR_baseline
 and catch_inhouse >= catch_baseline. Plant swap_scores puts the network DI score (after static
-rules, the score the baseline decides on) in place of the in-house score.
+rules, the score the baseline decides on) in place of the in-house score. Plant inhouse_shuffled
+(Genie A13) permutes the in-house scores within the hero cohort of each split, so the model keeps
+its score distribution but loses its signal.
 """
 import sys
 from pathlib import Path
@@ -20,6 +24,7 @@ import numpy as np  # noqa: E402
 
 GATE = "T4"
 MAX_RATIO = 0.70
+CATCH_MARGIN_Z = 2.0  # fixed before any rerun (Spencer 2026-10-20)
 N_BOOT, BOOT_SEED = 1000, 20261020
 
 
@@ -59,16 +64,44 @@ def bootstrap_interval(base_declined, in_declined, is_fraud, n=N_BOOT, seed=BOOT
     return float(lo), float(hi)
 
 
-def evaluate(val, test, threshold=None):
+def paired_catch_interval(base_declined, in_declined, is_fraud, n=N_BOOT, seed=BOOT_SEED):
+    """95% interval of catch_inhouse - catch_baseline, resampling the same fraud cases for both."""
+    rng = np.random.default_rng(seed)
+    fraud = np.asarray(is_fraud, bool)
+    b = np.asarray(base_declined, bool)[fraud].astype(float)
+    i = np.asarray(in_declined, bool)[fraud].astype(float)
+    if not len(b):
+        return float("nan"), float("nan")
+    d = np.empty(n)
+    for r in range(n):
+        idx = rng.integers(0, len(b), len(b))
+        d[r] = i[idx].mean() - b[idx].mean()
+    lo, hi = np.percentile(d, [2.5, 97.5])
+    return float(lo), float(hi)
+
+
+def target_catch(base_catch, n_fraud, z=CATCH_MARGIN_Z):
+    """Baseline validation catch plus z binomial standard errors, capped at 1."""
+    if not n_fraud:
+        return base_catch
+    return min(1.0, base_catch + z * math.sqrt(max(base_catch * (1.0 - base_catch), 0.0) / n_fraud))
+
+
+def evaluate(val, test, threshold=None, z=CATCH_MARGIN_Z):
     """val/test: frames with is_fraud, baseline_declined, score (hero cohort rows only)."""
     base_val = rates(val["baseline_declined"], val["is_fraud"])
-    t_star = choose_t_star(val["score"], val["is_fraud"], base_val["catch"]) if threshold is None else threshold
+    target = target_catch(base_val["catch"], base_val["n_fraud"], z)
+    t_star = choose_t_star(val["score"], val["is_fraud"], target) if threshold is None else threshold
     in_val = rates(val["score"] >= t_star, val["is_fraud"])
     base_test = rates(test["baseline_declined"], test["is_fraud"])
     in_test = rates(test["score"] >= t_star, test["is_fraud"])
     rr = relative_reduction(in_test["fdr"], base_test["fdr"])
-    passed = bool(in_test["fdr"] <= MAX_RATIO * base_test["fdr"] and in_test["catch"] >= base_test["catch"])
-    return {"t_star": t_star, "validation": {"baseline": base_val, "inhouse": in_val},
+    fdr_ok = bool(in_test["fdr"] <= MAX_RATIO * base_test["fdr"])
+    catch_ok = bool(in_test["catch"] >= base_test["catch"])
+    passed = fdr_ok and catch_ok
+    failed = None if passed else ("both" if not (fdr_ok or catch_ok) else ("fdr" if not fdr_ok else "catch"))
+    return {"t_star": t_star, "target_catch": target, "catch_margin_z": z, "failed_clause": failed,
+            "validation": {"baseline": base_val, "inhouse": in_val},
             "test": {"baseline": base_test, "inhouse": in_test}, "relative_reduction": rr, "passed": passed}
 
 
@@ -106,9 +139,17 @@ def main():
             .join(score, "authorization_id", "left"))
     missing = rows.where("score IS NULL").count()
     hero = rows.where("is_hero_cohort").select("split", "is_fraud", "baseline_declined", "score").toPandas()
+    if plant == "inhouse_shuffled":
+        rng = np.random.default_rng(BOOT_SEED)
+        for split in ("validation", "test"):
+            m = (hero.split == split).to_numpy()
+            hero.loc[m, "score"] = rng.permutation(hero.loc[m, "score"].to_numpy())
+        score_source = "issuer_inhouse (plant inhouse_shuffled)"
     val, test = hero[hero.split == "validation"], hero[hero.split == "test"]
     res = evaluate(val, test)
     ci = bootstrap_interval(test["baseline_declined"], test["score"] >= res["t_star"], test["is_fraud"])
+    catch_ci = paired_catch_interval(test["baseline_declined"], test["score"] >= res["t_star"], test["is_fraud"])
+    portfolio = rows.where("split = 'test'").agg(F.avg(F.col("is_fraud").cast("double")).alias("p")).collect()[0]["p"]
     passed = res["passed"] and missing == 0
     t_star = res["t_star"]
 
@@ -146,8 +187,16 @@ def main():
                "fdr_baseline": bt["fdr"], "fdr_inhouse": it["fdr"], "catch_baseline": bt["catch"], "catch_inhouse": it["catch"],
                "n_good": bt["n_good"], "n_fraud": bt["n_fraud"], "missing_scores": missing,
                "validation_catch_baseline": res["validation"]["baseline"]["catch"],
-               "validation_catch_inhouse": res["validation"]["inhouse"]["catch"]}
+               "validation_catch_inhouse": res["validation"]["inhouse"]["catch"],
+               "target_catch": res["target_catch"], "catch_margin_z": res["catch_margin_z"],
+               "failed_clause": res["failed_clause"],
+               "n_val_hero_fraud": res["validation"]["baseline"]["n_fraud"], "n_test_hero_fraud": bt["n_fraud"],
+               "catch_diff_ci_low": catch_ci[0], "catch_diff_ci_high": catch_ci[1],
+               "hero_fraud_rate": bt["n_fraud"] / (bt["n_fraud"] + bt["n_good"]) if (bt["n_fraud"] + bt["n_good"]) else None,
+               "portfolio_fraud_rate": portfolio}
     run_cfg = {"catalog": catalog, "splits": cfg["splits"], "start_date": cfg["start_date"], "t_star_from": "validation",
+               "seed": cfg["seed"], "holdout": cfg.get("holdout", {"status": "reused"}),
+               "catch_margin_z": CATCH_MARGIN_Z,
                "max_ratio": MAX_RATIO, "score_source": score_source, "bootstrap": {"n": N_BOOT, "seed": BOOT_SEED}}
     gate_record.write(spark, catalog, args, rid, passed, metrics, run_cfg)
     if not passed:
diff --git a/tests/gates/test_t4_offline.py b/tests/gates/test_t4_offline.py
index 35945cf..aa5e94e 100644
--- a/tests/gates/test_t4_offline.py
+++ b/tests/gates/test_t4_offline.py
@@ -23,10 +23,20 @@ def test_t4_fails_on_planted_score_swap(sql, catalog):
     print(m)
     assert r["git_sha"] == git_sha()
     assert r["passed"] == "false"
-    # PRD expects ~0%. t* is the k-th highest validation fraud score, which lands a hair above the
-    # routing v1 decline threshold, so a few test goods drop out (observed 3.1% at 27599f1).
-    # Assert "no material reduction": far below the 30% pass line.
-    assert abs(m["relative_reduction"]) < 0.05, m["relative_reduction"]
+    # No material reduction. With the 2 SE catch margin (Spencer 2026-10-20) the baseline's own score
+    # must catch more than the baseline does, so it declines more goods and the reduction goes negative.
+    assert m["relative_reduction"] < 0.05, m["relative_reduction"]
+    assert m["catch_margin_z"] == 2.0 and m["target_catch"] > m["validation_catch_baseline"]
+    assert m["failed_clause"] in ("fdr", "both"), m["failed_clause"]
+
+
+def test_t4_fails_on_planted_shuffle(sql, catalog):
+    run_bundle_job("gate_t4", plant="inhouse_shuffled")
+    r, m, _ = latest_run(sql, catalog, "inhouse_shuffled")
+    print(m)
+    assert r["git_sha"] == git_sha()
+    assert r["passed"] == "false"
+    assert m["failed_clause"] in ("fdr", "both"), m["failed_clause"]  # signal gone: the FDR clause must fail
 
 
 def test_t4_hero_fdr_30pct_lower_at_equal_catch(sql, catalog):
@@ -35,6 +45,10 @@ def test_t4_hero_fdr_30pct_lower_at_equal_catch(sql, catalog):
     print(m)
     assert r["git_sha"] == git_sha()
     assert cfg["t_star_from"] == "validation" and cfg["score_source"] == "issuer_inhouse"
+    assert cfg["catch_margin_z"] == 2.0 and m["validation_catch_inhouse"] >= m["target_catch"]
+    assert cfg["holdout"]["status"] == "fresh_seed" and cfg["seed"] == 20261020
+    for k in ("n_val_hero_fraud", "n_test_hero_fraud", "catch_diff_ci_low", "hero_fraud_rate", "portfolio_fraud_rate"):
+        assert m[k] is not None, k
     assert m["missing_scores"] == 0
     assert m["fdr_inhouse"] <= 0.70 * m["fdr_baseline"]
     assert m["catch_inhouse"] >= m["catch_baseline"]
diff --git a/tests/unit/test_hero_fraud_knob.py b/tests/unit/test_hero_fraud_knob.py
new file mode 100644
index 0000000..687b1cc
--- /dev/null
+++ b/tests/unit/test_hero_fraud_knob.py
@@ -0,0 +1,43 @@
+"""T4 knob (Spencer 2026-10-20): fraud.hero_fraud_mult adds cross-border cash-out incidents on
+5y+ premium cards, uniform over all days, while overall prevalence stays inside AC-4."""
+import copy
+from pathlib import Path
+
+import numpy as np
+import yaml
+
+from src.data.generator import authorizations, cardholders
+from src.data.generator import chunk as C
+
+CONFIG = Path(__file__).resolve().parents[2] / "src" / "data" / "config" / "generator.yml"
+CHUNKS = range(8)
+
+
+def fraud_counts(cfg):
+    hero = total = 0
+    days = []
+    for k in CHUNKS:
+        hidden, _, _, _ = cardholders.generate(cfg, k, C.rng_for(cfg, k, "cardholders"))
+        f = authorizations.fraud(cfg, hidden, k, np.random.default_rng([cfg["seed"], k, 99]))
+        prem = hidden["is_t3_premium"].to_numpy()[f["ch"].to_numpy()]
+        hero += int((prem & (f["fraud_type"] == "cross_border_cashout").to_numpy()).sum())
+        total += len(f)
+        days.append(((f["ts"].to_numpy() - np.datetime64(cfg["start_date"], "s")) // np.timedelta64(1, "D")))
+    return hero, total, np.concatenate(days)
+
+
+def test_knob_raises_hero_fraud_and_keeps_prevalence_in_band():
+    cfg = yaml.safe_load(CONFIG.read_text())
+    assert cfg["fraud"]["hero_fraud_mult"] == 2.7
+    off = copy.deepcopy(cfg)
+    off["fraud"]["hero_fraud_mult"] = 1.0  # plant: knob off must not move hero fraud
+    hero_on, total_on, days_on = fraud_counts(cfg)
+    hero_off, _, _ = fraud_counts(off)
+    # Expected 2.7x; over 8 chunks incident sizes move it about +/-0.5 (2.4 on seed 20261019, 3.2 on 20261020).
+    assert 2.2 <= hero_on / hero_off <= 3.3, (hero_on, hero_off)
+    genuine = cfg["target_authorizations"] / cfg["n_chunks"] * len(CHUNKS)
+    prevalence = total_on / (genuine + total_on)
+    assert 0.0012 <= prevalence <= 0.0018, prevalence
+    # Spread over all days: the last 30 days hold close to a third of the fraud.
+    late = (days_on >= cfg["days"] - 30).mean()
+    assert 0.25 <= late <= 0.42, late
diff --git a/tests/unit/test_t4_method.py b/tests/unit/test_t4_method.py
index c68eaa2..56c580f 100644
--- a/tests/unit/test_t4_method.py
+++ b/tests/unit/test_t4_method.py
@@ -29,7 +29,10 @@ def test_separating_model_passes_and_swap_fails():
     assert good["passed"] and good["relative_reduction"] > 0.3
     swap = T4.evaluate(val.assign(score=val.network), test.assign(score=test.network))
     assert not swap["passed"]
-    assert abs(swap["relative_reduction"]) < 0.1
+    # The baseline's own score at the margin's higher catch pays for it in false declines.
+    assert swap["relative_reduction"] < 0
+    swap0 = T4.evaluate(val.assign(score=val.network), test.assign(score=test.network), z=0.0)
+    assert not swap0["passed"] and abs(swap0["relative_reduction"]) < 0.1
 
 
 def test_bootstrap_interval_brackets_point_estimate():
@@ -39,3 +42,40 @@ def test_bootstrap_interval_brackets_point_estimate():
     rr = T4.relative_reduction(T4.rates(declined_in, test.is_fraud)["fdr"], T4.rates(test.baseline_declined, test.is_fraud)["fdr"])
     lo, hi = T4.bootstrap_interval(test.baseline_declined, declined_in, test.is_fraud, n=200)
     assert lo <= rr <= hi
+
+
+def test_catch_margin_adds_two_standard_errors():
+    # 94.0% baseline catch on 248 validation fraud: SE = sqrt(.94 * .06 / 248) = 0.01508.
+    assert abs(T4.target_catch(0.94, 248) - (0.94 + 2 * 0.0150806)) < 1e-6
+    assert T4.target_catch(0.99, 10) == 1.0  # capped
+    assert T4.target_catch(0.5, 0) == 0.5
+
+
+def test_catch_margin_lowers_t_star_and_z0_is_the_old_rule():
+    rng = np.random.default_rng(3)
+    val, test = frame(rng, 20000, 250, 300), frame(rng, 30000, 300, 300)
+    old, new = T4.evaluate(val, test, z=0.0), T4.evaluate(val, test)
+    base = T4.rates(val.baseline_declined, val.is_fraud)["catch"]
+    assert old["target_catch"] == base
+    assert old["t_star"] == T4.choose_t_star(val.score, val.is_fraud, base)  # plant: z=0 reproduces the pre-margin rule
+    assert new["target_catch"] > base and new["t_star"] < old["t_star"]
+    assert new["validation"]["inhouse"]["catch"] >= new["target_catch"]
+
+
+def test_shuffled_scores_fail_and_name_the_clause():
+    rng = np.random.default_rng(4)
+    val, test = frame(rng, 20000, 250, 450), frame(rng, 30000, 300, 450)
+    good = T4.evaluate(val, test)
+    assert good["passed"] and good["failed_clause"] is None
+    shuf = T4.evaluate(val.assign(score=rng.permutation(val.score.to_numpy())),
+                       test.assign(score=rng.permutation(test.score.to_numpy())))
+    assert not shuf["passed"] and shuf["failed_clause"] in ("fdr", "both")
+
+
+def test_paired_catch_interval_brackets_the_difference():
+    rng = np.random.default_rng(5)
+    test = frame(rng, 30000, 300, 450)
+    declined_in = test.score >= 600
+    d = T4.rates(declined_in, test.is_fraud)["catch"] - T4.rates(test.baseline_declined, test.is_fraud)["catch"]
+    lo, hi = T4.paired_catch_interval(test.baseline_declined, declined_in, test.is_fraud, n=300)
+    assert lo <= d <= hi

exec
/bin/zsh -lc "sed -n '1,240p' src/data/generator/authorizations.py; sed -n '1,240p' src/gates/t4_offline_eval.py; grep -R \"hero_fraud_mult\\|fraud(cfg\" -n src tests | head -50; find . -maxdepth 3 \\( -name AGENTS.md -o -name AGENTS.override.md \\) -print" in ~/fraud-false-decline-demo-t4
 succeeded in 75ms:
src/data/config/generator.yml:62:  hero_fraud_mult: 2.7
Binary file src/data/generator/__pycache__/authorizations.cpython-312.pyc matches
src/data/generator/authorizations.py:111:def fraud(cfg, hidden, chunk, rng):
src/data/generator/authorizations.py:124:        mult = fc.get("hero_fraud_mult", 1.0)
src/data/generator/authorizations.py:174:    auths = pd.concat([genuine(cfg, hidden, on_trip, trip_currency, rng, n_target), fraud(cfg, hidden, chunk, rng)],
tests/unit/test_hero_fraud_knob.py:1:"""T4 knob (Spencer 2026-10-20): fraud.hero_fraud_mult adds cross-border cash-out incidents on
tests/unit/test_hero_fraud_knob.py:21:        f = authorizations.fraud(cfg, hidden, k, np.random.default_rng([cfg["seed"], k, 99]))
tests/unit/test_hero_fraud_knob.py:31:    assert cfg["fraud"]["hero_fraud_mult"] == 2.7
tests/unit/test_hero_fraud_knob.py:33:    off["fraud"]["hero_fraud_mult"] = 1.0  # plant: knob off must not move hero fraud
Binary file tests/unit/__pycache__/test_hero_fraud_knob.cpython-312-pytest-9.1.1.pyc matches

exec
/bin/zsh -lc "nl -ba src/gates/t4_offline_eval.py | sed -n '135,175p'" in ~/fraud-false-decline-demo-t4
 succeeded in 0ms:
   135	    rows = (spark.table(t("ml", "auth_features"))
   136	            .where("split IN ('validation', 'test')")
   137	            .select("authorization_id", "split", "segment_code", "is_hero_cohort", "is_fraud",
   138	                    (F.col("auth_status") == "declined").alias("baseline_declined"))
   139	            .join(score, "authorization_id", "left"))
   140	    missing = rows.where("score IS NULL").count()
   141	    hero = rows.where("is_hero_cohort").select("split", "is_fraud", "baseline_declined", "score").toPandas()
   142	    if plant == "inhouse_shuffled":
   143	        rng = np.random.default_rng(BOOT_SEED)
   144	        for split in ("validation", "test"):
   145	            m = (hero.split == split).to_numpy()
   146	            hero.loc[m, "score"] = rng.permutation(hero.loc[m, "score"].to_numpy())
   147	        score_source = "issuer_inhouse (plant inhouse_shuffled)"
   148	    val, test = hero[hero.split == "validation"], hero[hero.split == "test"]
   149	    res = evaluate(val, test)
   150	    ci = bootstrap_interval(test["baseline_declined"], test["score"] >= res["t_star"], test["is_fraud"])
   151	    catch_ci = paired_catch_interval(test["baseline_declined"], test["score"] >= res["t_star"], test["is_fraud"])
   152	    portfolio = rows.where("split = 'test'").agg(F.avg(F.col("is_fraud").cast("double")).alias("p")).collect()[0]["p"]
   153	    passed = res["passed"] and missing == 0
   154	    t_star = res["t_star"]
   155	
   156	    # Every segment on test at the hero t* (input for F7 at gate 2); aggregated on Spark.
   157	    seg = (rows.where("split = 'test'").groupBy("segment_code").agg(
   158	        F.sum((~F.col("is_fraud")).cast("long")).alias("n_good"), F.sum(F.col("is_fraud").cast("long")).alias("n_fraud"),
   159	        F.sum((F.col("baseline_declined") & ~F.col("is_fraud")).cast("long")).alias("fp_base"),
   160	        F.sum(((F.col("score") >= t_star) & ~F.col("is_fraud")).cast("long")).alias("fp_in"),
   161	        F.sum((F.col("baseline_declined") & F.col("is_fraud")).cast("long")).alias("tp_base"),
   162	        F.sum(((F.col("score") >= t_star) & F.col("is_fraud")).cast("long")).alias("tp_in")).collect())
   163	
   164	    from pyspark.sql import types as T
   165	    schema = spark.table(t("ops", "t4_offline_result")).schema
   166	    run_ts = F.current_timestamp()
   167	    out = []
   168	    for split in ("validation", "test"):
   169	        b, i = res[split]["baseline"], res[split]["inhouse"]
   170	        rr = relative_reduction(i["fdr"], b["fdr"])
   171	        out.append(("hero", split, b["n_good"], b["n_fraud"], b["fdr"], i["fdr"], b["catch"], i["catch"], t_star, rr,
   172	                    ci[0] if split == "test" else None, ci[1] if split == "test" else None,
   173	                    passed if split == "test" else None))
   174	    div = lambda a, n: float(a) / n if n else None  # noqa: E731
   175	    for r in seg:

Genie
The shuffled-score plant is applied inconsistently, so persisted results contain metrics from two different score assignments.

Review comment:

- [P2] Apply shuffled scores to segment results — ~/fraud-false-decline-demo-t4/src/gates/t4_offline_eval.py:142-147
  When `inhouse_shuffled` is selected, only the pandas `hero` frame is permuted; the subsequent per-segment aggregation still reads the original scores from Spark `rows`. Consequently, `ops.t4_offline_result` mixes shuffled hero metrics with unshuffled segment metrics, producing misleading F7 inputs for this planted run. Propagate the permutation to the Spark data or avoid emitting unaffected segment results.
The shuffled-score plant is applied inconsistently, so persisted results contain metrics from two different score assignments.

Review comment:

- [P2] Apply shuffled scores to segment results — ~/fraud-false-decline-demo-t4/src/gates/t4_offline_eval.py:142-147
  When `inhouse_shuffled` is selected, only the pandas `hero` frame is permuted; the subsequent per-segment aggregation still reads the original scores from Spark `rows`. Consequently, `ops.t4_offline_result` mixes shuffled hero metrics with unshuffled segment metrics, producing misleading F7 inputs for this planted run. Propagate the permutation to the Spark data or avoid emitting unaffected segment results.
