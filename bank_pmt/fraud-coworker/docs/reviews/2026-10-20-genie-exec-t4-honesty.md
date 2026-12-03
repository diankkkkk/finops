Reading additional input from stdin...
Databricks Genie CLI v0.1.0-beta.2
--------
workdir: ~/fraud-false-decline-demo-t4
model: gpt-5.6-sol
provider: databricks
approval: never
sandbox: read-only
reasoning effort: none
reasoning summaries: none
session id: 01a15ba3-3d28-70f3-889c-404caa7638bd
--------
user
Read-only review of git diff c98339f..HEAD in this repo (fraud false-decline demo, T4 offline gate). Check statistical honesty and gate integrity: (1) is the 2 SE catch margin in src/gates/t4_offline_eval.py free of test-window leakage; (2) does the hero_fraud_mult knob in src/data/generator/authorizations.py make T4 pass for the wrong reason; (3) do the swap_scores and inhouse_shuffled plants prove the gate can fail on a model without signal; (4) any bug that makes the gate pass or fail wrongly. Cite file:line. Do not modify files.
Genie
I’ll trace the diff, gate math, generator knob, and planted controls, then verify the relevant tests and call out only integrity-impacting findings.
  → Inspect diff and repository guidance
  • Trace gate statistics and leakage
  • Assess generator and negative controls
  • Verify tests and report findings
exec
/bin/zsh -lc "pwd && rg --files -g 'AGENTS.md' -g '"'!**/.git/**'"' && git status --short && git diff --stat c98339f..HEAD && git diff --name-only c98339f..HEAD" in ~/fraud-false-decline-demo-t4
 exited 1 in 0ms:
~/fraud-false-decline-demo-t4

Genie
The initial inventory stopped on an empty guidance-file search. I’m rerunning the diff inspection without chained failure behavior.
exec
/bin/zsh -lc "(rg --files -g 'AGENTS.md' -g '"'!**/.git/**'"' || true); git status --short; git diff --stat c98339f..HEAD; git diff --name-only c98339f..HEAD" in ~/fraud-false-decline-demo-t4
 succeeded in 34ms:
 src/data/config/generator.yml        | 12 +++++--
 src/data/generator/authorizations.py |  7 ++++
 src/gates/plants.py                  |  2 +-
 src/gates/t4_offline_eval.py         | 63 ++++++++++++++++++++++++++++++++----
 tests/gates/test_t4_offline.py       | 22 ++++++++++---
 tests/unit/test_hero_fraud_knob.py   | 43 ++++++++++++++++++++++++
 tests/unit/test_t4_method.py         | 42 +++++++++++++++++++++++-
 7 files changed, 175 insertions(+), 16 deletions(-)
git: warning: confstr() failed with code 5: couldn't get path of DARWIN_USER_TEMP_DIR; using /tmp instead
git: error: couldn't create cache file '/tmp/xcrun_db-WpezbxvV' (errno=Operation not permitted)
git: warning: confstr() failed with code 5: couldn't get path of DARWIN_USER_TEMP_DIR; using /tmp instead
git: error: couldn't create cache file '/tmp/xcrun_db-Ym69qIou' (errno=Operation not permitted)
src/data/config/generator.yml
src/data/generator/authorizations.py
src/gates/plants.py
src/gates/t4_offline_eval.py
tests/gates/test_t4_offline.py
tests/unit/test_hero_fraud_knob.py
tests/unit/test_t4_method.py

exec
/bin/zsh -lc 'git diff --no-ext-diff --unified=80 c98339f..HEAD -- src/gates/t4_offline_eval.py src/data/generator/authorizations.py src/data/config/generator.yml src/gates/plants.py tests/gates/test_t4_offline.py tests/unit/test_hero_fraud_knob.py tests/unit/test_t4_method.py' in ~/fraud-false-decline-demo-t4
 succeeded in 0ms:
git: warning: confstr() failed with code 5: couldn't get path of DARWIN_USER_TEMP_DIR; using /tmp instead
git: error: couldn't create cache file '/tmp/xcrun_db-xOx24AUz' (errno=Operation not permitted)
git: warning: confstr() failed with code 5: couldn't get path of DARWIN_USER_TEMP_DIR; using /tmp instead
git: error: couldn't create cache file '/tmp/xcrun_db-PVLS35uB' (errno=Operation not permitted)
diff --git a/src/data/config/generator.yml b/src/data/config/generator.yml
index d9ecb99..cddaa8c 100644
--- a/src/data/config/generator.yml
+++ b/src/data/config/generator.yml
@@ -1,79 +1,85 @@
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
 n_chunks: 64
 n_merchants: 20000
 target_authorizations: 5000000
 
 splits:                      # by request date, inclusive day numbers (day 1 = start_date)
   warmup: [1, 30]
   train: [31, 65]
   validation: [66, 75]
   test: [76, 90]
 
 cardholders:
   tenure_mix: {T1: 0.18, T2: 0.42, T3: 0.40}       # <1y, 1-5y, 5y+ at day 1
   t3_extra_years_mean: 4.0                          # 5y+ tenure = 5 + Exp(mean)
   traveler_rate: {T1: 0.06, T2: 0.10, T3: 0.30}
   tier_mix_t3_traveler: {standard: 0.05, gold: 0.10, platinum: 0.60, enterprise: 0.25}
   tier_mix_other: {standard: 0.60, gold: 0.25, platinum: 0.11, enterprise: 0.04}
   card_type_mix: {credit: 0.62, debit: 0.28, prepaid: 0.03, commercial: 0.04, corporate: 0.03}
   channel_mix: {pos: 0.55, online: 0.30, mobile: 0.15}
   channel_concentration: 8.0                        # Dirichlet concentration per cardholder
   home_currency_mix: {USD: 0.70, EUR: 0.15, GBP: 0.10, CAD: 0.05}
   activity_gamma_shape: 2.0
   device_switch_rate: 0.10                          # share of cards that get a new phone in the window
   plaid_link_age_mean_days: 240
   plaid_fresh_link_rate: 0.08                       # share relinked in the 30 days before day 1
 
 travel:
   trips_mean: {traveler: 3.0, other: 0.15}
   trip_days: [4, 14]
   trip_activity_mult: 2.0
   trip_cross_border: 0.90
   trip_travel_mcc: 0.60
   home_cross_border_online: 0.04
   home_travel_mcc: 0.05
 
 mcc:                         # codes per group, with amount log-normal (median, sigma)
   TRV: {codes: ["3001", "3058", "3256", "3509", "3640", "3750", "4411", "4511", "4722", "7011"], median: 320.0, sigma: 0.85}
   GRO: {codes: ["5411", "5422", "5441", "5451"], median: 58.0, sigma: 0.6}
   DIG: {codes: ["5815", "5816", "5817", "5818"], median: 22.0, sigma: 0.9}
   RET: {codes: ["5311", "5331", "5651", "5712", "5732", "5812", "5814", "5912", "5942", "5999"], median: 75.0, sigma: 0.9}
   home_mix: {GRO: 0.30, DIG: 0.10, RET: 0.60}       # non-travel auths at home
   premium_amount_mult: 1.4
 
 hour_weights_local: [1, 0.5, 0.3, 0.3, 0.4, 0.8, 2, 4, 6, 7, 8, 9, 10, 9, 8, 8, 8, 9, 9, 8, 6, 4, 3, 2]
 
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
 
 routing_v1:
   deciding_source: network_di_rules
   decline_threshold: 700
   review_threshold: 650
   static_rules:
     - {name: cnp_high_amount, when: {is_card_present: false, amount_gte: 1500}, points: 60}
     - {name: digital_goods_cnp, when: {is_card_present: false, mcc_group_in: [DIG], amount_gte: 200}, points: 40}
 
 vendor_sim:                  # SIMULATED, not vendor output
   network_di: {base: 170.0, amount_coef: 28.0, cnp_points: 35.0, noise_sd: 70.0, fraud_points: 330.0, signal_min: 0.25,
                xb_travel_penalty: 250.0, risk_reason_points: 120.0}
   plaid: {base: 180.0, link_fresh_points: 320.0, link_tau_days: 21.0, signal_points: 360.0, cnp_points: 25.0,
           noise_sd: 55.0, reason_points: 90.0}
   ews: {base: 170.0, new_account_points: 380.0, age_tau_days: 120.0, signal_points: 340.0, amount_coef: 10.0,
         noise_sd: 55.0, reason_points: 90.0}
   thresholds: {decline: 700, review: 650}            # per-source advisory thresholds for score_event.recommended_action
   latency_ms: {network_di: [3, 9], plaid: [25, 80], ews: [15, 60]}
   account_signals:
     plaid: {mean: 0.15, sd: 0.08, ato_victim_lift: 0.30}
     ews: {mean: 0.15, sd: 0.08, victim_lift: 0.15}
diff --git a/src/data/generator/authorizations.py b/src/data/generator/authorizations.py
index 5533323..3968caa 100644
--- a/src/data/generator/authorizations.py
+++ b/src/data/generator/authorizations.py
@@ -44,133 +44,140 @@ def _foreign(rng, home, cfg):
         others = np.asarray([c for c in cur if c != h], dtype=object)
         out[sel] = others[rng.integers(len(others), size=sel.sum())]
     return out
 
 
 def _local_ts(rng, cfg, day, tz_offset, hour=None):
     start = np.datetime64(cfg["start_date"], "s")
     if hour is None:
         w = np.asarray(cfg["hour_weights_local"], dtype=float)
         hour = rng.choice(24, size=len(day), p=w / w.sum())
     secs = day * 86400 + hour * 3600 + rng.integers(0, 3600, size=len(day)) - tz_offset * 3600
     return start + secs.astype("timedelta64[s]")
 
 
 def genuine(cfg, hidden, on_trip, trip_currency, rng, n_target):
     n, days = on_trip.shape
     t = cfg["travel"]
     mult = np.where(on_trip, t["trip_activity_mult"], 1.0)
     rate = hidden["activity"].to_numpy()[:, None] * mult
     rate *= n_target / rate.sum()
     counts = rng.poisson(rate)
     ch, day = np.nonzero(counts)
     reps = counts[ch, day]
     ch, day = np.repeat(ch, reps), np.repeat(day, reps)
     m = len(ch)
     trip = on_trip[ch, day]
 
     probs = hidden[["p_pos", "p_online", "p_mobile"]].to_numpy()[ch]
     u = rng.random(m)
     channel = np.where(u < probs[:, 0], "pos", np.where(u < probs[:, 0] + probs[:, 1], "online", "mobile")).astype(object)
     mix = cfg["mcc"]["home_mix"]
     home_groups = np.asarray(list(mix), dtype=object)[rng.choice(len(mix), size=m, p=np.asarray(list(mix.values())))]
     travel_mcc = rng.random(m) < np.where(trip, t["trip_travel_mcc"], t["home_travel_mcc"])
     groups = np.where(travel_mcc, "TRV", home_groups).astype(object)
     xb = np.where(trip, rng.random(m) < t["trip_cross_border"],
                   (channel != "pos") & (rng.random(m) < t["home_cross_border_online"]))
     home = hidden["home_currency"].to_numpy()[ch]
     trip_cur = trip_currency[ch, day]
     currency = np.where(xb, np.where(trip, trip_cur, _foreign(rng, home, cfg)), home)
     currency = np.where(pd.isna(currency), home, currency)
 
     base = hidden["device_base"].to_numpy()[ch]
     switched = day >= hidden["switch_day"].to_numpy()[ch]
     phone = np.where(switched, base + 2, base)
     device = np.where(channel == "mobile", phone, np.where(rng.random(m) < 0.7, base + 1, phone))
     device = pd.array(np.where(channel == "pos", 0, device), dtype="Int64")
     device[channel == "pos"] = pd.NA
 
     premium = np.isin(hidden["account_tier"].to_numpy()[ch], ("platinum", "enterprise"))
     return pd.DataFrame({
         "ch": ch, "ts": _local_ts(rng, cfg, day, hidden["tz_offset_h"].to_numpy()[ch]),
         "payment_channel": channel, "mcc_group": groups, "merchant_category_code": _codes(rng, cfg, groups),
         "amount_requested": _amounts(rng, cfg, groups, premium), "is_cross_border": xb.astype(bool),
         "currency_code": currency, "merchant_id": _merchants(rng, groups), "device_id": device,
         "is_fraud": False, "fraud_type": None})
 
 
 def _incidents(rng, f, n_ch, victims_pool=None, pool_share=0.0):
     k = rng.poisson(f["rate"] * n_ch)
     victims = rng.integers(n_ch, size=k)
     if victims_pool is not None and len(victims_pool):
         use_pool = rng.random(k) < pool_share
         victims[use_pool] = victims_pool[rng.integers(len(victims_pool), size=use_pool.sum())]
     sizes = f["min_auths"] + rng.poisson(f["extra_auths"], size=k)
     return victims, sizes
 
 
 def fraud(cfg, hidden, chunk, rng):
     """Fraud auths. Times are uniform over the window and hours uniform (the fraudster's clock)."""
     n_ch = len(hidden)
     fc = cfg["fraud"]
     window_s = cfg["days"] * 86400
     start = np.datetime64(cfg["start_date"], "s")
     home = hidden["home_currency"].to_numpy()
     frames, inc_no = [], 0
     pool = np.nonzero(hidden["is_t3_premium"].to_numpy())[0]
     for kind in ("card_testing", "account_takeover", "cross_border_cashout"):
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
         inc = np.repeat(np.arange(len(victims)) + inc_no, sizes)
         inc_no += len(victims)
         first = np.repeat(rng.integers(0, window_s, size=len(victims)), sizes)
         gaps = rng.integers(f["gap_s"][0], f["gap_s"][1] + 1, size=len(ch))
         starts = np.r_[0, np.cumsum(sizes)[:-1]]
         csum = np.cumsum(gaps)
         offset = csum - np.repeat(csum[starts], sizes)
         ts = start + (first + offset).astype("timedelta64[s]")
         m = len(ch)
         if kind == "card_testing":
             channel = np.full(m, "online", dtype=object)
             groups = np.where(rng.random(m) < 0.5, "DIG", "RET").astype(object)
             amount = np.round(rng.uniform(*f["amount"], size=m), 2)
             xb = np.repeat(rng.random(len(victims)) < f["cross_border"], sizes)
         elif kind == "account_takeover":
             channel = np.where(rng.random(m) < 0.5, "online", "mobile").astype(object)
             groups = np.where(rng.random(m) < f["digital"], "DIG", "RET").astype(object)
             amount = np.round(f["median"] * np.exp(f["sigma"] * rng.standard_normal(m)), 2)
             xb = np.zeros(m, dtype=bool)
         else:
             mix = f["channel_mix"]
             channel = np.asarray(list(mix), dtype=object)[rng.choice(len(mix), size=m, p=np.asarray(list(mix.values())))]
             groups = np.where(rng.random(m) < f["travel_mcc"], "TRV", "RET").astype(object)
             amount = np.round(f["median"] * np.exp(f["sigma"] * rng.standard_normal(m)), 2)
             xb = np.ones(m, dtype=bool)
         fraud_device = ids.BASE["device"] + chunk * ids.CHUNK_STRIDE + FRAUD_DEVICE_OFFSET + inc
         own_phone = hidden["device_base"].to_numpy()[ch]
         device = np.where(rng.random(m) < fc["new_device_cnp"], fraud_device, own_phone)
         device = pd.array(device, dtype="Int64")
         device[channel == "pos"] = pd.NA
         frames.append(pd.DataFrame({
             "ch": ch, "ts": ts, "payment_channel": channel, "mcc_group": groups,
             "merchant_category_code": _codes(rng, cfg, groups), "amount_requested": np.maximum(amount, 0.5),
             "is_cross_border": xb, "currency_code": np.where(xb, _foreign(rng, home[ch], cfg), home[ch]),
             "merchant_id": _merchants(rng, groups), "device_id": device, "is_fraud": True, "fraud_type": kind}))
     out = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)
     return out[out["ts"] < start + np.timedelta64(window_s, "s")]
 
 
 def generate(cfg, hidden, on_trip, trip_currency, chunk, rng, n_target):
     auths = pd.concat([genuine(cfg, hidden, on_trip, trip_currency, rng, n_target), fraud(cfg, hidden, chunk, rng)],
                       ignore_index=True)
     start = np.datetime64(cfg["start_date"], "s")
     end = start + np.timedelta64(cfg["days"] * 86400, "s")
     auths = auths[(auths["ts"] >= start) & (auths["ts"] < end)]
     auths = auths.sort_values(["ch", "ts", "is_fraud", "amount_requested"], kind="stable").reset_index(drop=True)
     auths["authorization_id"] = ids.chunk_ids("authorization", chunk, len(auths))
     auths["day"] = (  # 1-based like the Splits
         (auths["ts"].to_numpy() - start) // np.timedelta64(1, "D")).astype(np.int64) + 1
     return auths
diff --git a/src/gates/plants.py b/src/gates/plants.py
index b0e54fe..dddc754 100644
--- a/src/gates/plants.py
+++ b/src/gates/plants.py
@@ -1,17 +1,17 @@
 """Planted failure modes per gate (FR-11). A gate must fail on its plant before its real run
 counts. `none` is the real run.
 """
 PLANTS = {
     "T1": ("delay_60ms",),
     "T2": ("drop_reasons",),
-    "T4": ("swap_scores",),
+    "T4": ("swap_scores", "inhouse_shuffled"),
     "T7": ("pan_row",),
 }
 NONE = "none"
 ENV_VAR = "FRAUD_DEMO_PLANT"  # set only on the scratch endpoint, never on fraud-demo-scoring
 
 
 def check(gate_id, plant):
     if plant != NONE and plant not in PLANTS[gate_id]:
         raise SystemExit(f"unknown plant {plant!r} for {gate_id}; expected none or one of {PLANTS[gate_id]}")
     return plant
diff --git a/src/gates/t4_offline_eval.py b/src/gates/t4_offline_eval.py
index 8912c31..8226c6d 100644
--- a/src/gates/t4_offline_eval.py
+++ b/src/gates/t4_offline_eval.py
@@ -1,158 +1,207 @@
 """Gate job T4 offline (FR-14, Design T4 method). Hero cohort, held-out labeled history.
 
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
 
 # spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
 ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
 sys.path.insert(0, str(ROOT))
 
 import math  # noqa: E402
 
 import numpy as np  # noqa: E402
 
 GATE = "T4"
 MAX_RATIO = 0.70
+CATCH_MARGIN_Z = 2.0  # fixed before any rerun (Spencer 2026-10-20)
 N_BOOT, BOOT_SEED = 1000, 20261020
 
 
 def rates(declined, is_fraud):
     declined, is_fraud = np.asarray(declined, bool), np.asarray(is_fraud, bool)
     n_fraud, n_good = int(is_fraud.sum()), int((~is_fraud).sum())
     return {"n_good": n_good, "n_fraud": n_fraud,
             "fdr": float((declined & ~is_fraud).sum() / n_good) if n_good else float("nan"),
             "catch": float((declined & is_fraud).sum() / n_fraud) if n_fraud else float("nan")}
 
 
 def choose_t_star(scores, is_fraud, target_catch):
     """Highest threshold t with share(fraud score >= t) >= target_catch: the k-th highest
     fraud score, k = ceil(target_catch * n_fraud)."""
     fraud_scores = np.sort(np.asarray(scores, float)[np.asarray(is_fraud, bool)])[::-1]
     k = max(1, math.ceil(round(target_catch * len(fraud_scores), 9)))
     return float(fraud_scores[min(k, len(fraud_scores)) - 1])
 
 
 def relative_reduction(fdr_inhouse, fdr_baseline):
     return 1.0 - fdr_inhouse / fdr_baseline if fdr_baseline > 0 else float("nan")
 
 
 def bootstrap_interval(base_declined, in_declined, is_fraud, n=N_BOOT, seed=BOOT_SEED):
     """95% percentile interval of the relative reduction over n resamples of the test rows."""
     rng = np.random.default_rng(seed)
     good = ~np.asarray(is_fraud, bool)
     b = (np.asarray(base_declined, bool) & good).astype(np.int64)
     i = (np.asarray(in_declined, bool) & good).astype(np.int64)
     m = len(b)
     out = np.empty(n)
     for r in range(n):
         idx = rng.integers(0, m, m)
         nb = b[idx].sum()
         out[r] = 1.0 - i[idx].sum() / nb if nb else np.nan
     lo, hi = np.nanpercentile(out, [2.5, 97.5])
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
 
 
 def main():
     import yaml
     from pyspark.sql import SparkSession
     from pyspark.sql import functions as F
 
     from src.common import config, ids
     from src.gates import gate_record, plants
 
     ap = gate_record.parser(__doc__, GATE)
     ap.add_argument("--config", default=str(ROOT / "src" / "data" / "config" / "generator.yml"))
     args = ap.parse_args()
     catalog = config.check_catalog(args)
     plant = plants.check(GATE, args.plant)
     cfg = yaml.safe_load(Path(args.config).read_text())
     rid = gate_record.run_id(args)
     spark = SparkSession.builder.getOrCreate()
     spark.conf.set("spark.sql.session.timeZone", "UTC")
     t = lambda s, n: config.table(catalog, s, n)  # noqa: E731
 
     if plant == "swap_scores":
         score = spark.table(t("transaction", "authorization")).select("authorization_id", F.col("fraud_score").cast("double").alias("score"))
         score_source = "network_di_after_rules (plant swap_scores)"
     else:
         inhouse = ids.SCORE_SOURCES.index("issuer_inhouse")
         score = (spark.table(t("fraud", "score_event")).where(f"pmod(score_event_id, 4) = {inhouse}")
                  .select("authorization_id", F.col("fraud_score").cast("double").alias("score")))
         score_source = "issuer_inhouse"
     rows = (spark.table(t("ml", "auth_features"))
             .where("split IN ('validation', 'test')")
             .select("authorization_id", "split", "segment_code", "is_hero_cohort", "is_fraud",
                     (F.col("auth_status") == "declined").alias("baseline_declined"))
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
 
     # Every segment on test at the hero t* (input for F7 at gate 2); aggregated on Spark.
     seg = (rows.where("split = 'test'").groupBy("segment_code").agg(
         F.sum((~F.col("is_fraud")).cast("long")).alias("n_good"), F.sum(F.col("is_fraud").cast("long")).alias("n_fraud"),
         F.sum((F.col("baseline_declined") & ~F.col("is_fraud")).cast("long")).alias("fp_base"),
         F.sum(((F.col("score") >= t_star) & ~F.col("is_fraud")).cast("long")).alias("fp_in"),
         F.sum((F.col("baseline_declined") & F.col("is_fraud")).cast("long")).alias("tp_base"),
         F.sum(((F.col("score") >= t_star) & F.col("is_fraud")).cast("long")).alias("tp_in")).collect())
 
     from pyspark.sql import types as T
     schema = spark.table(t("ops", "t4_offline_result")).schema
     run_ts = F.current_timestamp()
     out = []
     for split in ("validation", "test"):
         b, i = res[split]["baseline"], res[split]["inhouse"]
         rr = relative_reduction(i["fdr"], b["fdr"])
         out.append(("hero", split, b["n_good"], b["n_fraud"], b["fdr"], i["fdr"], b["catch"], i["catch"], t_star, rr,
                     ci[0] if split == "test" else None, ci[1] if split == "test" else None,
                     passed if split == "test" else None))
     div = lambda a, n: float(a) / n if n else None  # noqa: E731
     for r in seg:
         fb, fi = div(r.fp_base, r.n_good), div(r.fp_in, r.n_good)
         out.append((r.segment_code, "test", r.n_good, r.n_fraud, fb, fi, div(r.tp_base, r.n_fraud), div(r.tp_in, r.n_fraud),
                     t_star, relative_reduction(fi, fb) if fb else None, None, None, None))
     cols = [f.name for f in schema if f.name not in ("run_id", "run_ts", "plant")]
     body = T.StructType([schema[c] for c in cols])
     df = spark.createDataFrame([tuple(None if isinstance(v, float) and math.isnan(v) else v for v in o) for o in out], body)
     (df.select(F.lit(rid).alias("run_id"), run_ts.alias("run_ts"), F.lit(plant).alias("plant"), *cols)
      .select(*[f.name for f in schema]).write.insertInto(t("ops", "t4_offline_result")))
 
     bt, it = res["test"]["baseline"], res["test"]["inhouse"]
     metrics = {"t_star": t_star, "relative_reduction": res["relative_reduction"], "ci_low": ci[0], "ci_high": ci[1],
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
         raise SystemExit(f"T4 failed (plant={plant}): relative reduction {res['relative_reduction']:.4f}")
 
 
 if __name__ == "__main__":
     main()
diff --git a/tests/gates/test_t4_offline.py b/tests/gates/test_t4_offline.py
index 35945cf..aa5e94e 100644
--- a/tests/gates/test_t4_offline.py
+++ b/tests/gates/test_t4_offline.py
@@ -1,45 +1,59 @@
 """AC-11 then AC-12: T4 offline fails on the swap_scores plant, then passes on the champion.
 Run the plant test first (pytest runs this file top to bottom)."""
 import json
 
 import pytest
 
 from tests.gates.conftest import git_sha, run_bundle_job
 
 pytestmark = pytest.mark.timeout(2400)
 
 
 def latest_run(sql, catalog, plant):
     rows = sql(f"""SELECT run_id, git_sha, passed, metrics, config FROM `{catalog}`.`ops`.`gate_run`
                    WHERE gate_id = 'T4' AND plant = '{plant}' ORDER BY run_ts DESC LIMIT 1""")
     assert rows, f"no T4 gate_run row for plant {plant}"
     r = rows[0]
     return r, json.loads(r["metrics"]), json.loads(r["config"])
 
 
 def test_t4_fails_on_planted_score_swap(sql, catalog):
     run_bundle_job("gate_t4", plant="swap_scores")
     r, m, _ = latest_run(sql, catalog, "swap_scores")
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
     run_bundle_job("gate_t4", plant="none")
     r, m, cfg = latest_run(sql, catalog, "none")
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
     assert m["ci_low"] is not None and m["ci_high"] is not None
     hero = sql(f"""SELECT count(*) AS n FROM `{catalog}`.`ops`.`t4_offline_result`
                    WHERE run_id = '{r['run_id']}' AND scope = 'hero' AND split = 'test' AND ci_low IS NOT NULL""")
     assert int(hero[0]["n"]) == 1
     assert r["passed"] == "true"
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
@@ -1,41 +1,81 @@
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
-    assert abs(swap["relative_reduction"]) < 0.1
+    # The baseline's own score at the margin's higher catch pays for it in false declines.
+    assert swap["relative_reduction"] < 0
+    swap0 = T4.evaluate(val.assign(score=val.network), test.assign(score=test.network), z=0.0)
+    assert not swap0["passed"] and abs(swap0["relative_reduction"]) < 0.1
 
 
 def test_bootstrap_interval_brackets_point_estimate():
     rng = np.random.default_rng(2)
     test = frame(rng, 30000, 300, 450)
     declined_in = test.score >= 600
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

Genie
I’ve confirmed the margin is computed from validation inputs only. Next I’m tracing how hero membership and each score react to the added cash-out fraud, plus whether the controls can pass accidentally.
  ✓ Inspect diff and repository guidance
  → Trace gate statistics and leakage
  • Assess generator and negative controls
  • Verify tests and report findings
exec
/bin/zsh -lc "rg -n \"is_hero_cohort|issuer_inhouse|fraud_score|cross_border_cashout|auth_status|decline_threshold|static_rules\" src tests | head -250; nl -ba src/gates/t4_offline_eval.py | sed -n '1,260p'; nl -ba src/data/generator/authorizations.py | sed -n '80,180p'; nl -ba src/data/config/generator.yml | sed -n '1,105p'; nl -ba src/gates/plants.py" in ~/fraud-false-decline-demo-t4
 succeeded in 37ms:
     1	"""Gate job T4 offline (FR-14, Design T4 method). Hero cohort, held-out labeled history.
     2	
     3	Baseline decline = auth_status 'declined' (routing version 1, network DI plus static rules).
     4	In-house decline = issuer_inhouse score >= t*, where t* is the highest threshold whose
     5	hero-cohort fraud catch on the VALIDATION window is at least the baseline's validation catch
     6	plus a margin of CATCH_MARGIN_Z binomial standard errors (amended by Spencer 2026-10-20: matching
     7	catch exactly on validation makes the test comparison a coin flip).
     8	t* is never tuned on the test window. Pass when, on test, FDR_inhouse <= 0.70 * FDR_baseline
     9	and catch_inhouse >= catch_baseline. Plant swap_scores puts the network DI score (after static
    10	rules, the score the baseline decides on) in place of the in-house score. Plant inhouse_shuffled
    11	(Genie A13) permutes the in-house scores within the hero cohort of each split, so the model keeps
    12	its score distribution but loses its signal.
    13	"""
    14	import sys
    15	from pathlib import Path
    16	
    17	# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
    18	ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
    19	sys.path.insert(0, str(ROOT))
    20	
    21	import math  # noqa: E402
    22	
    23	import numpy as np  # noqa: E402
    24	
    25	GATE = "T4"
    26	MAX_RATIO = 0.70
    27	CATCH_MARGIN_Z = 2.0  # fixed before any rerun (Spencer 2026-10-20)
    28	N_BOOT, BOOT_SEED = 1000, 20261020
    29	
    30	
    31	def rates(declined, is_fraud):
    32	    declined, is_fraud = np.asarray(declined, bool), np.asarray(is_fraud, bool)
    33	    n_fraud, n_good = int(is_fraud.sum()), int((~is_fraud).sum())
    34	    return {"n_good": n_good, "n_fraud": n_fraud,
    35	            "fdr": float((declined & ~is_fraud).sum() / n_good) if n_good else float("nan"),
    36	            "catch": float((declined & is_fraud).sum() / n_fraud) if n_fraud else float("nan")}
    37	
    38	
    39	def choose_t_star(scores, is_fraud, target_catch):
    40	    """Highest threshold t with share(fraud score >= t) >= target_catch: the k-th highest
    41	    fraud score, k = ceil(target_catch * n_fraud)."""
    42	    fraud_scores = np.sort(np.asarray(scores, float)[np.asarray(is_fraud, bool)])[::-1]
    43	    k = max(1, math.ceil(round(target_catch * len(fraud_scores), 9)))
    44	    return float(fraud_scores[min(k, len(fraud_scores)) - 1])
    45	
    46	
    47	def relative_reduction(fdr_inhouse, fdr_baseline):
    48	    return 1.0 - fdr_inhouse / fdr_baseline if fdr_baseline > 0 else float("nan")
    49	
    50	
    51	def bootstrap_interval(base_declined, in_declined, is_fraud, n=N_BOOT, seed=BOOT_SEED):
    52	    """95% percentile interval of the relative reduction over n resamples of the test rows."""
    53	    rng = np.random.default_rng(seed)
    54	    good = ~np.asarray(is_fraud, bool)
    55	    b = (np.asarray(base_declined, bool) & good).astype(np.int64)
    56	    i = (np.asarray(in_declined, bool) & good).astype(np.int64)
    57	    m = len(b)
    58	    out = np.empty(n)
    59	    for r in range(n):
    60	        idx = rng.integers(0, m, m)
    61	        nb = b[idx].sum()
    62	        out[r] = 1.0 - i[idx].sum() / nb if nb else np.nan
    63	    lo, hi = np.nanpercentile(out, [2.5, 97.5])
    64	    return float(lo), float(hi)
    65	
    66	
    67	def paired_catch_interval(base_declined, in_declined, is_fraud, n=N_BOOT, seed=BOOT_SEED):
    68	    """95% interval of catch_inhouse - catch_baseline, resampling the same fraud cases for both."""
    69	    rng = np.random.default_rng(seed)
    70	    fraud = np.asarray(is_fraud, bool)
    71	    b = np.asarray(base_declined, bool)[fraud].astype(float)
    72	    i = np.asarray(in_declined, bool)[fraud].astype(float)
    73	    if not len(b):
    74	        return float("nan"), float("nan")
    75	    d = np.empty(n)
    76	    for r in range(n):
    77	        idx = rng.integers(0, len(b), len(b))
    78	        d[r] = i[idx].mean() - b[idx].mean()
    79	    lo, hi = np.percentile(d, [2.5, 97.5])
    80	    return float(lo), float(hi)
    81	
    82	
    83	def target_catch(base_catch, n_fraud, z=CATCH_MARGIN_Z):
    84	    """Baseline validation catch plus z binomial standard errors, capped at 1."""
    85	    if not n_fraud:
    86	        return base_catch
    87	    return min(1.0, base_catch + z * math.sqrt(max(base_catch * (1.0 - base_catch), 0.0) / n_fraud))
    88	
    89	
    90	def evaluate(val, test, threshold=None, z=CATCH_MARGIN_Z):
    91	    """val/test: frames with is_fraud, baseline_declined, score (hero cohort rows only)."""
    92	    base_val = rates(val["baseline_declined"], val["is_fraud"])
    93	    target = target_catch(base_val["catch"], base_val["n_fraud"], z)
    94	    t_star = choose_t_star(val["score"], val["is_fraud"], target) if threshold is None else threshold
    95	    in_val = rates(val["score"] >= t_star, val["is_fraud"])
    96	    base_test = rates(test["baseline_declined"], test["is_fraud"])
    97	    in_test = rates(test["score"] >= t_star, test["is_fraud"])
    98	    rr = relative_reduction(in_test["fdr"], base_test["fdr"])
    99	    fdr_ok = bool(in_test["fdr"] <= MAX_RATIO * base_test["fdr"])
   100	    catch_ok = bool(in_test["catch"] >= base_test["catch"])
   101	    passed = fdr_ok and catch_ok
   102	    failed = None if passed else ("both" if not (fdr_ok or catch_ok) else ("fdr" if not fdr_ok else "catch"))
   103	    return {"t_star": t_star, "target_catch": target, "catch_margin_z": z, "failed_clause": failed,
   104	            "validation": {"baseline": base_val, "inhouse": in_val},
   105	            "test": {"baseline": base_test, "inhouse": in_test}, "relative_reduction": rr, "passed": passed}
   106	
   107	
   108	def main():
   109	    import yaml
   110	    from pyspark.sql import SparkSession
   111	    from pyspark.sql import functions as F
   112	
   113	    from src.common import config, ids
   114	    from src.gates import gate_record, plants
   115	
   116	    ap = gate_record.parser(__doc__, GATE)
   117	    ap.add_argument("--config", default=str(ROOT / "src" / "data" / "config" / "generator.yml"))
   118	    args = ap.parse_args()
   119	    catalog = config.check_catalog(args)
   120	    plant = plants.check(GATE, args.plant)
   121	    cfg = yaml.safe_load(Path(args.config).read_text())
   122	    rid = gate_record.run_id(args)
   123	    spark = SparkSession.builder.getOrCreate()
   124	    spark.conf.set("spark.sql.session.timeZone", "UTC")
   125	    t = lambda s, n: config.table(catalog, s, n)  # noqa: E731
   126	
   127	    if plant == "swap_scores":
   128	        score = spark.table(t("transaction", "authorization")).select("authorization_id", F.col("fraud_score").cast("double").alias("score"))
   129	        score_source = "network_di_after_rules (plant swap_scores)"
   130	    else:
   131	        inhouse = ids.SCORE_SOURCES.index("issuer_inhouse")
   132	        score = (spark.table(t("fraud", "score_event")).where(f"pmod(score_event_id, 4) = {inhouse}")
   133	                 .select("authorization_id", F.col("fraud_score").cast("double").alias("score")))
   134	        score_source = "issuer_inhouse"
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
   176	        fb, fi = div(r.fp_base, r.n_good), div(r.fp_in, r.n_good)
   177	        out.append((r.segment_code, "test", r.n_good, r.n_fraud, fb, fi, div(r.tp_base, r.n_fraud), div(r.tp_in, r.n_fraud),
   178	                    t_star, relative_reduction(fi, fb) if fb else None, None, None, None))
   179	    cols = [f.name for f in schema if f.name not in ("run_id", "run_ts", "plant")]
   180	    body = T.StructType([schema[c] for c in cols])
   181	    df = spark.createDataFrame([tuple(None if isinstance(v, float) and math.isnan(v) else v for v in o) for o in out], body)
   182	    (df.select(F.lit(rid).alias("run_id"), run_ts.alias("run_ts"), F.lit(plant).alias("plant"), *cols)
   183	     .select(*[f.name for f in schema]).write.insertInto(t("ops", "t4_offline_result")))
   184	
   185	    bt, it = res["test"]["baseline"], res["test"]["inhouse"]
   186	    metrics = {"t_star": t_star, "relative_reduction": res["relative_reduction"], "ci_low": ci[0], "ci_high": ci[1],
   187	               "fdr_baseline": bt["fdr"], "fdr_inhouse": it["fdr"], "catch_baseline": bt["catch"], "catch_inhouse": it["catch"],
   188	               "n_good": bt["n_good"], "n_fraud": bt["n_fraud"], "missing_scores": missing,
   189	               "validation_catch_baseline": res["validation"]["baseline"]["catch"],
   190	               "validation_catch_inhouse": res["validation"]["inhouse"]["catch"],
   191	               "target_catch": res["target_catch"], "catch_margin_z": res["catch_margin_z"],
   192	               "failed_clause": res["failed_clause"],
   193	               "n_val_hero_fraud": res["validation"]["baseline"]["n_fraud"], "n_test_hero_fraud": bt["n_fraud"],
   194	               "catch_diff_ci_low": catch_ci[0], "catch_diff_ci_high": catch_ci[1],
   195	               "hero_fraud_rate": bt["n_fraud"] / (bt["n_fraud"] + bt["n_good"]) if (bt["n_fraud"] + bt["n_good"]) else None,
   196	               "portfolio_fraud_rate": portfolio}
   197	    run_cfg = {"catalog": catalog, "splits": cfg["splits"], "start_date": cfg["start_date"], "t_star_from": "validation",
   198	               "seed": cfg["seed"], "holdout": cfg.get("holdout", {"status": "reused"}),
   199	               "catch_margin_z": CATCH_MARGIN_Z,
   200	               "max_ratio": MAX_RATIO, "score_source": score_source, "bootstrap": {"n": N_BOOT, "seed": BOOT_SEED}}
   201	    gate_record.write(spark, catalog, args, rid, passed, metrics, run_cfg)
   202	    if not passed:
   203	        raise SystemExit(f"T4 failed (plant={plant}): relative reduction {res['relative_reduction']:.4f}")
   204	
   205	
   206	if __name__ == "__main__":
   207	    main()
    80	    home = hidden["home_currency"].to_numpy()[ch]
    81	    trip_cur = trip_currency[ch, day]
    82	    currency = np.where(xb, np.where(trip, trip_cur, _foreign(rng, home, cfg)), home)
    83	    currency = np.where(pd.isna(currency), home, currency)
    84	
    85	    base = hidden["device_base"].to_numpy()[ch]
    86	    switched = day >= hidden["switch_day"].to_numpy()[ch]
    87	    phone = np.where(switched, base + 2, base)
    88	    device = np.where(channel == "mobile", phone, np.where(rng.random(m) < 0.7, base + 1, phone))
    89	    device = pd.array(np.where(channel == "pos", 0, device), dtype="Int64")
    90	    device[channel == "pos"] = pd.NA
    91	
    92	    premium = np.isin(hidden["account_tier"].to_numpy()[ch], ("platinum", "enterprise"))
    93	    return pd.DataFrame({
    94	        "ch": ch, "ts": _local_ts(rng, cfg, day, hidden["tz_offset_h"].to_numpy()[ch]),
    95	        "payment_channel": channel, "mcc_group": groups, "merchant_category_code": _codes(rng, cfg, groups),
    96	        "amount_requested": _amounts(rng, cfg, groups, premium), "is_cross_border": xb.astype(bool),
    97	        "currency_code": currency, "merchant_id": _merchants(rng, groups), "device_id": device,
    98	        "is_fraud": False, "fraud_type": None})
    99	
   100	
   101	def _incidents(rng, f, n_ch, victims_pool=None, pool_share=0.0):
   102	    k = rng.poisson(f["rate"] * n_ch)
   103	    victims = rng.integers(n_ch, size=k)
   104	    if victims_pool is not None and len(victims_pool):
   105	        use_pool = rng.random(k) < pool_share
   106	        victims[use_pool] = victims_pool[rng.integers(len(victims_pool), size=use_pool.sum())]
   107	    sizes = f["min_auths"] + rng.poisson(f["extra_auths"], size=k)
   108	    return victims, sizes
   109	
   110	
   111	def fraud(cfg, hidden, chunk, rng):
   112	    """Fraud auths. Times are uniform over the window and hours uniform (the fraudster's clock)."""
   113	    n_ch = len(hidden)
   114	    fc = cfg["fraud"]
   115	    window_s = cfg["days"] * 86400
   116	    start = np.datetime64(cfg["start_date"], "s")
   117	    home = hidden["home_currency"].to_numpy()
   118	    frames, inc_no = [], 0
   119	    pool = np.nonzero(hidden["is_t3_premium"].to_numpy())[0]
   120	    for kind in ("card_testing", "account_takeover", "cross_border_cashout"):
   121	        f = fc[kind]
   122	        victims, sizes = _incidents(rng, f, n_ch, pool if kind == "cross_border_cashout" else None,
   123	                                    f.get("victim_t3_premium_share", 0.0))
   124	        mult = fc.get("hero_fraud_mult", 1.0)
   125	        if kind == "cross_border_cashout" and mult > 1.0 and len(pool):
   126	            # T4 knob (iteration 1, Spencer 2026-10-20): more cash-out incidents on 5y+ premium cards, spread
   127	            # uniformly over all days like the rest, so validation and test keep the same fraud mix.
   128	            k = rng.poisson(f["rate"] * n_ch * f.get("victim_t3_premium_share", 0.0) * (mult - 1.0))
   129	            victims = np.r_[victims, pool[rng.integers(len(pool), size=k)]]
   130	            sizes = np.r_[sizes, f["min_auths"] + rng.poisson(f["extra_auths"], size=k)]
   131	        if not len(victims):
   132	            continue
   133	        ch = np.repeat(victims, sizes)
   134	        inc = np.repeat(np.arange(len(victims)) + inc_no, sizes)
   135	        inc_no += len(victims)
   136	        first = np.repeat(rng.integers(0, window_s, size=len(victims)), sizes)
   137	        gaps = rng.integers(f["gap_s"][0], f["gap_s"][1] + 1, size=len(ch))
   138	        starts = np.r_[0, np.cumsum(sizes)[:-1]]
   139	        csum = np.cumsum(gaps)
   140	        offset = csum - np.repeat(csum[starts], sizes)
   141	        ts = start + (first + offset).astype("timedelta64[s]")
   142	        m = len(ch)
   143	        if kind == "card_testing":
   144	            channel = np.full(m, "online", dtype=object)
   145	            groups = np.where(rng.random(m) < 0.5, "DIG", "RET").astype(object)
   146	            amount = np.round(rng.uniform(*f["amount"], size=m), 2)
   147	            xb = np.repeat(rng.random(len(victims)) < f["cross_border"], sizes)
   148	        elif kind == "account_takeover":
   149	            channel = np.where(rng.random(m) < 0.5, "online", "mobile").astype(object)
   150	            groups = np.where(rng.random(m) < f["digital"], "DIG", "RET").astype(object)
   151	            amount = np.round(f["median"] * np.exp(f["sigma"] * rng.standard_normal(m)), 2)
   152	            xb = np.zeros(m, dtype=bool)
   153	        else:
   154	            mix = f["channel_mix"]
   155	            channel = np.asarray(list(mix), dtype=object)[rng.choice(len(mix), size=m, p=np.asarray(list(mix.values())))]
   156	            groups = np.where(rng.random(m) < f["travel_mcc"], "TRV", "RET").astype(object)
   157	            amount = np.round(f["median"] * np.exp(f["sigma"] * rng.standard_normal(m)), 2)
   158	            xb = np.ones(m, dtype=bool)
   159	        fraud_device = ids.BASE["device"] + chunk * ids.CHUNK_STRIDE + FRAUD_DEVICE_OFFSET + inc
   160	        own_phone = hidden["device_base"].to_numpy()[ch]
   161	        device = np.where(rng.random(m) < fc["new_device_cnp"], fraud_device, own_phone)
   162	        device = pd.array(device, dtype="Int64")
   163	        device[channel == "pos"] = pd.NA
   164	        frames.append(pd.DataFrame({
   165	            "ch": ch, "ts": ts, "payment_channel": channel, "mcc_group": groups,
   166	            "merchant_category_code": _codes(rng, cfg, groups), "amount_requested": np.maximum(amount, 0.5),
   167	            "is_cross_border": xb, "currency_code": np.where(xb, _foreign(rng, home[ch], cfg), home[ch]),
   168	            "merchant_id": _merchants(rng, groups), "device_id": device, "is_fraud": True, "fraud_type": kind}))
   169	    out = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)
   170	    return out[out["ts"] < start + np.timedelta64(window_s, "s")]
   171	
   172	
   173	def generate(cfg, hidden, on_trip, trip_currency, chunk, rng, n_target):
   174	    auths = pd.concat([genuine(cfg, hidden, on_trip, trip_currency, rng, n_target), fraud(cfg, hidden, chunk, rng)],
   175	                      ignore_index=True)
   176	    start = np.datetime64(cfg["start_date"], "s")
   177	    end = start + np.timedelta64(cfg["days"] * 86400, "s")
   178	    auths = auths[(auths["ts"] >= start) & (auths["ts"] < end)]
   179	    auths = auths.sort_values(["ch", "ts", "is_fraud", "amount_requested"], kind="stable").reset_index(drop=True)
   180	    auths["authorization_id"] = ids.chunk_ids("authorization", chunk, len(auths))
     1	# Generator config (FR-4). Fixed seed. Every knob change for T4 is logged in the state file
     2	# Discoveries (R4); tuning reads the validation window only, never the test window.
     3	# Fresh holdout (Genie A10, Spencer 2026-10-20): the knob and the T4 margin were set after a test-window
     4	# result on seed 20261019, so the rerun uses a seed whose test window nobody has seen.
     5	seed: 20261020
     6	holdout: {status: fresh_seed, previous_seed: 20261019, decided: "2026-10-20"}
     7	start_date: "2026-07-15"     # day 1; 90 days, last day 2026-10-12
     8	days: 90
     9	n_cardholders: 50000
    10	n_chunks: 64
    11	n_merchants: 20000
    12	target_authorizations: 5000000
    13	
    14	splits:                      # by request date, inclusive day numbers (day 1 = start_date)
    15	  warmup: [1, 30]
    16	  train: [31, 65]
    17	  validation: [66, 75]
    18	  test: [76, 90]
    19	
    20	cardholders:
    21	  tenure_mix: {T1: 0.18, T2: 0.42, T3: 0.40}       # <1y, 1-5y, 5y+ at day 1
    22	  t3_extra_years_mean: 4.0                          # 5y+ tenure = 5 + Exp(mean)
    23	  traveler_rate: {T1: 0.06, T2: 0.10, T3: 0.30}
    24	  tier_mix_t3_traveler: {standard: 0.05, gold: 0.10, platinum: 0.60, enterprise: 0.25}
    25	  tier_mix_other: {standard: 0.60, gold: 0.25, platinum: 0.11, enterprise: 0.04}
    26	  card_type_mix: {credit: 0.62, debit: 0.28, prepaid: 0.03, commercial: 0.04, corporate: 0.03}
    27	  channel_mix: {pos: 0.55, online: 0.30, mobile: 0.15}
    28	  channel_concentration: 8.0                        # Dirichlet concentration per cardholder
    29	  home_currency_mix: {USD: 0.70, EUR: 0.15, GBP: 0.10, CAD: 0.05}
    30	  activity_gamma_shape: 2.0
    31	  device_switch_rate: 0.10                          # share of cards that get a new phone in the window
    32	  plaid_link_age_mean_days: 240
    33	  plaid_fresh_link_rate: 0.08                       # share relinked in the 30 days before day 1
    34	
    35	travel:
    36	  trips_mean: {traveler: 3.0, other: 0.15}
    37	  trip_days: [4, 14]
    38	  trip_activity_mult: 2.0
    39	  trip_cross_border: 0.90
    40	  trip_travel_mcc: 0.60
    41	  home_cross_border_online: 0.04
    42	  home_travel_mcc: 0.05
    43	
    44	mcc:                         # codes per group, with amount log-normal (median, sigma)
    45	  TRV: {codes: ["3001", "3058", "3256", "3509", "3640", "3750", "4411", "4511", "4722", "7011"], median: 320.0, sigma: 0.85}
    46	  GRO: {codes: ["5411", "5422", "5441", "5451"], median: 58.0, sigma: 0.6}
    47	  DIG: {codes: ["5815", "5816", "5817", "5818"], median: 22.0, sigma: 0.9}
    48	  RET: {codes: ["5311", "5331", "5651", "5712", "5732", "5812", "5814", "5912", "5942", "5999"], median: 75.0, sigma: 0.9}
    49	  home_mix: {GRO: 0.30, DIG: 0.10, RET: 0.60}       # non-travel auths at home
    50	  premium_amount_mult: 1.4
    51	
    52	hour_weights_local: [1, 0.5, 0.3, 0.3, 0.4, 0.8, 2, 4, 6, 7, 8, 9, 10, 9, 8, 8, 8, 9, 9, 8, 6, 4, 3, 2]
    53	
    54	fraud:
    55	  # incidents per cardholder over the window; auths per incident = min + Poisson(extra)
    56	  card_testing: {rate: 0.00196, min_auths: 4, extra_auths: 4.0, amount: [0.5, 4.99], gap_s: [10, 90], cross_border: 0.5}
    57	  account_takeover: {rate: 0.0063, min_auths: 1, extra_auths: 1.5, median: 600.0, sigma: 0.6, gap_s: [60, 900], digital: 0.7}
    58	  cross_border_cashout: {rate: 0.0150, min_auths: 2, extra_auths: 2.0, median: 1100.0, sigma: 0.5, gap_s: [120, 1800],
    59	                         travel_mcc: 0.8, victim_t3_premium_share: 0.7, channel_mix: {online: 0.5, pos: 0.4, mobile: 0.1}}
    60	  # T4 knob iteration 1 (Spencer 2026-10-20): 2.7x hero-cohort cash-out over all days; card testing and account
    61	  # takeover rates scaled 0.35x (from 0.0056 and 0.0180) so overall prevalence stays inside AC-4 (0.12%-0.18%).
    62	  hero_fraud_mult: 2.7
    63	  hour_uniform: true
    64	  new_device_cnp: 0.9                                # fraud CNP auths on a device the card never used
    65	
    66	routing_v1:
    67	  deciding_source: network_di_rules
    68	  decline_threshold: 700
    69	  review_threshold: 650
    70	  static_rules:
    71	    - {name: cnp_high_amount, when: {is_card_present: false, amount_gte: 1500}, points: 60}
    72	    - {name: digital_goods_cnp, when: {is_card_present: false, mcc_group_in: [DIG], amount_gte: 200}, points: 40}
    73	
    74	vendor_sim:                  # SIMULATED, not vendor output
    75	  network_di: {base: 170.0, amount_coef: 28.0, cnp_points: 35.0, noise_sd: 70.0, fraud_points: 330.0, signal_min: 0.25,
    76	               xb_travel_penalty: 250.0, risk_reason_points: 120.0}
    77	  plaid: {base: 180.0, link_fresh_points: 320.0, link_tau_days: 21.0, signal_points: 360.0, cnp_points: 25.0,
    78	          noise_sd: 55.0, reason_points: 90.0}
    79	  ews: {base: 170.0, new_account_points: 380.0, age_tau_days: 120.0, signal_points: 340.0, amount_coef: 10.0,
    80	        noise_sd: 55.0, reason_points: 90.0}
    81	  thresholds: {decline: 700, review: 650}            # per-source advisory thresholds for score_event.recommended_action
    82	  latency_ms: {network_di: [3, 9], plaid: [25, 80], ews: [15, 60]}
    83	  account_signals:
    84	    plaid: {mean: 0.15, sd: 0.08, ato_victim_lift: 0.30}
    85	    ews: {mean: 0.15, sd: 0.08, victim_lift: 0.15}
     1	"""Planted failure modes per gate (FR-11). A gate must fail on its plant before its real run
     2	counts. `none` is the real run.
     3	"""
     4	PLANTS = {
     5	    "T1": ("delay_60ms",),
     6	    "T2": ("drop_reasons",),
     7	    "T4": ("swap_scores", "inhouse_shuffled"),
     8	    "T7": ("pan_row",),
     9	}
    10	NONE = "none"
    11	ENV_VAR = "FRAUD_DEMO_PLANT"  # set only on the scratch endpoint, never on fraud-demo-scoring
    12	
    13	
    14	def check(gate_id, plant):
    15	    if plant != NONE and plant not in PLANTS[gate_id]:
    16	        raise SystemExit(f"unknown plant {plant!r} for {gate_id}; expected none or one of {PLANTS[gate_id]}")
    17	    return plant

exec
/bin/zsh -lc "nl -ba src/common/segments.py 2>/dev/null || true; nl -ba src/features/build_training_features.py | sed -n '60,105p'; nl -ba src/model/train_xgb_ray.py | sed -n '1,180p'; nl -ba src/common/vendor_sim.py | sed -n '1,180p'; nl -ba src/data/generator/chunk.py | sed -n '35,80p'; nl -ba tests/gates/test_t4_offline.py; nl -ba tests/unit/test_t4_method.py; nl -ba tests/unit/test_hero_fraud_knob.py" in ~/fraud-false-decline-demo-t4
 succeeded in 0ms:
     1	"""Segment assignment (FR-3). The single definition, imported by the generator, training,
     2	batch scoring and the scoring endpoint. `segment_code_sql` renders the same rules as a
     3	Spark SQL expression for views and Spark jobs, built from the same constants.
     4	
     5	Code shape: T{tenure}{channel}{X|D}{mcc group}, e.g. T3OXTRV. Seven characters, matches
     6	the upstream segment_code rule ^[A-Z0-9]{3,10}$. Tenure is measured at request time
     7	from cardholder_account.open_date.
     8	"""
     9	import itertools
    10	import json
    11	
    12	TENURE_BANDS = [("T1", "<1y", 0, 365), ("T2", "1-5y", 365, 1826), ("T3", "5y+", 1826, None)]
    13	CHANNELS = {"pos": "P", "online": "O", "mobile": "M"}
    14	CROSS_BORDER = {True: "X", False: "D"}
    15	MCC_GROUPS = ["TRV", "GRO", "DIG", "RET"]
    16	MCC_GROUP_NAMES = {"TRV": "travel", "GRO": "grocery", "DIG": "digital goods", "RET": "general retail"}
    17	
    18	# Inclusive MCC ranges per group; anything else is general retail.
    19	MCC_RANGES = {
    20	    "TRV": [(3000, 3299), (3501, 3999), (4411, 4411), (4511, 4511), (4722, 4722), (7011, 7011)],
    21	    "GRO": [(5411, 5411), (5422, 5422), (5441, 5441), (5451, 5451)],
    22	    "DIG": [(5815, 5818)],
    23	}
    24	
    25	HERO_SEGMENTS = ("T3PXTRV", "T3OXTRV", "T3MXTRV")
    26	HERO_TIERS = ("platinum", "enterprise")
    27	FALLBACK_CODE = "FALLBACK"
    28	CRITERIA_VERSION = "v1"
    29	
    30	
    31	def tenure_band(tenure_days):
    32	    for code, _, lo, hi in TENURE_BANDS:
    33	        if tenure_days >= lo and (hi is None or tenure_days < hi):
    34	            return code
    35	    raise ValueError(f"negative tenure: {tenure_days}")
    36	
    37	
    38	def mcc_group(mcc):
    39	    m = int(mcc)
    40	    for group, ranges in MCC_RANGES.items():
    41	        if any(lo <= m <= hi for lo, hi in ranges):
    42	            return group
    43	    return "RET"
    44	
    45	
    46	def segment_code(tenure_days, payment_channel, is_cross_border, mcc):
    47	    return f"{tenure_band(tenure_days)}{CHANNELS[payment_channel]}{CROSS_BORDER[bool(is_cross_border)]}{mcc_group(mcc)}"
    48	
    49	
    50	def is_hero(segment, account_tier):
    51	    return segment in HERO_SEGMENTS and account_tier in HERO_TIERS
    52	
    53	
    54	def all_segments():
    55	    """The 72 segment codes in a stable order (tenure, channel, cross-border, MCC group)."""
    56	    return [f"{t[0]}{c}{x}{g}" for t, c, x, g in itertools.product(
    57	        TENURE_BANDS, CHANNELS.values(), ("X", "D"), MCC_GROUPS)]
    58	
    59	
    60	def describe(code):
    61	    """Name, description and criteria JSON for one segment code (cardholder.segment row)."""
    62	    band = next(b for b in TENURE_BANDS if b[0] == code[:2])
    63	    channel = next(k for k, v in CHANNELS.items() if v == code[2])
    64	    xb = code[3] == "X"
    65	    group = code[4:]
    66	    name = f"{band[1]} {channel} {'cross-border' if xb else 'domestic'} {MCC_GROUP_NAMES[group]}"
    67	    criteria = {"tenure_band": band[1], "tenure_days_min": band[2], "tenure_days_max_exclusive": band[3],
    68	                "payment_channel": channel, "is_cross_border": xb, "mcc_group": MCC_GROUP_NAMES[group],
    69	                "mcc_ranges": MCC_RANGES.get(group, "not in travel, grocery or digital goods ranges")}
    70	    return name, f"Authorizations by {name} cardholders. Assigned per authorization.", json.dumps(criteria, sort_keys=True)
    71	
    72	
    73	def mcc_group_sql(mcc_col):
    74	    m = f"CAST({mcc_col} AS INT)"
    75	    whens = []
    76	    for group, ranges in MCC_RANGES.items():
    77	        cond = " OR ".join(f"{m} BETWEEN {lo} AND {hi}" for lo, hi in ranges)
    78	        whens.append(f"WHEN {cond} THEN '{group}'")
    79	    return f"CASE {' '.join(whens)} ELSE 'RET' END"
    80	
    81	
    82	def tenure_band_sql(tenure_days_col):
    83	    whens = " ".join(f"WHEN {tenure_days_col} < {hi} THEN '{code}'" for code, _, _, hi in TENURE_BANDS if hi)
    84	    return f"CASE {whens} ELSE '{TENURE_BANDS[-1][0]}' END"
    85	
    86	
    87	def segment_code_sql(tenure_days_col, channel_col, cross_border_col, mcc_col):
    88	    ch = " ".join(f"WHEN '{k}' THEN '{v}'" for k, v in CHANNELS.items())
    89	    return (f"concat({tenure_band_sql(tenure_days_col)}, CASE {channel_col} {ch} END, "
    90	            f"CASE WHEN {cross_border_col} THEN 'X' ELSE 'D' END, {mcc_group_sql(mcc_col)})")
    91	
    92	
    93	def is_hero_sql(segment_col, tier_col):
    94	    segs = ", ".join(f"'{s}'" for s in HERO_SEGMENTS)
    95	    tiers = ", ".join(f"'{t}'" for t in HERO_TIERS)
    96	    return f"({segment_col} IN ({segs}) AND {tier_col} IN ({tiers}))"
    60	    spark = SparkSession.builder.getOrCreate()
    61	    spark.conf.set("spark.sql.session.timeZone", "UTC")
    62	    t = lambda s, n: spark.table(config.table(catalog, s, n))  # noqa: E731
    63	
    64	    start_day = F.lit(int(spark.sql(f"SELECT unix_date(DATE'{cfg['start_date']}')").first()[0]))
    65	    split = F.lit(None).cast("string")
    66	    for name in ("warmup", "train", "validation", "test"):
    67	        lo, hi = cfg["splits"][name]
    68	        split = F.when(F.col("day").between(lo, hi), name).otherwise(split)
    69	
    70	    tz = F.create_map(*[x for k, v in D.TZ_OFFSET_H.items() for x in (F.lit(k), F.lit(v))])
    71	    tier = F.create_map(*[x for k, v in D.ENCODINGS["account_tier_ord"].items() for x in (F.lit(k), F.lit(v))])
    72	    a = (t("transaction", "authorization").alias("a")
    73	         .join(t("transaction", "payment_txn").select("payment_txn_id", "is_cross_border", "device_id"), "payment_txn_id")
    74	         .join(t("cardholder", "cardholder_account").select("cardholder_account_id", "account_tier", "open_date"), "cardholder_account_id")
    75	         .join(t("cardholder", "cardholder_profile").select("cardholder_profile_id", "time_zone"), "cardholder_profile_id")
    76	         .join(t("ml", "account_vendor_inputs").select("cardholder_account_id", "plaid_signal", "ews_signal"), "cardholder_account_id")
    77	         .join(t("idm_ext", "auth_ground_truth").select("authorization_id", "is_fraud"), "authorization_id")
    78	         .withColumn("ts", F.unix_seconds("request_timestamp"))
    79	         .withColumn("day", utc_day(F.col("request_timestamp")) - start_day + 1)
    80	         .withColumn("split", split)
    81	         .withColumn("tenure_days", F.date_diff(F.date_from_unix_date(utc_day(F.col("request_timestamp"))), F.col("open_date")))
    82	         .withColumn("mcc_grp", F.expr(segments.mcc_group_sql("merchant_category_code")))
    83	         .withColumn("segment_code", F.expr(segments.segment_code_sql("tenure_days", "payment_channel", "is_cross_border",
    84	                                                                     "merchant_category_code")))
    85	         .withColumn("is_hero_cohort", F.expr(segments.is_hero_sql("segment_code", "account_tier")))
    86	         .withColumn("account_tier_ord", tier[F.col("account_tier")])
    87	         .withColumn("tz_offset_h", F.coalesce(tz[F.col("time_zone")], F.lit(0)))
    88	         .withColumn("amount_requested", F.col("amount_requested").cast("double")))
    89	    a = card_state(a).repartition(64, "pan_record_id")
    90	
    91	    request_cols = ["amount_requested", "merchant_category_code", "payment_channel", "is_card_present", "is_cross_border"]
    92	    inputs = [k for k, _ in KEYS] + request_cols + D.CARD_STATE + D.ACCOUNT_STATE
    93	    out_schema = T.StructType([T.StructField(k, v) for k, v in KEYS] + [T.StructField(n, T.DoubleType()) for n in D.FEATURE_NAMES])
    94	    root = str(ROOT)
    95	
    96	    def derive(batches):
    97	        sys.path.insert(0, root)
    98	        from src.features import definitions
    99	        for b in batches:
   100	            feats = definitions.derive(b)
   101	            yield b[[k for k, _ in KEYS]].join(feats)
   102	
   103	    df = (a.select(*inputs).mapInPandas(derive, out_schema)
   104	          .withColumn("feature_set_hash", F.lit(D.feature_set_hash())))
   105	    target = config.table(catalog, "ml", "auth_features")
     1	"""Job task: train the issuer in-house XGBoost on Ray (FR-6), register it in UC and set the
     2	`champion` alias.
     3	
     4	Ray runs on the job's Spark cluster (ray.util.spark.setup_ray_cluster); Ray Train's
     5	XGBoostTrainer (Ray 2.37 API) runs distributed xgboost.train across the Ray workers. Split by request day
     6	(Data model, Splits): train for fitting, validation for early stopping. The test window is
     7	never read here. Class imbalance via scale_pos_weight = negatives / positives in train.
     8	"""
     9	import sys
    10	from pathlib import Path
    11	
    12	# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
    13	ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
    14	sys.path.insert(0, str(ROOT))
    15	
    16	import datetime as dt  # noqa: E402
    17	import os  # noqa: E402
    18	
    19	import mlflow  # noqa: E402
    20	import numpy as np  # noqa: E402
    21	import yaml  # noqa: E402
    22	from pyspark.sql import SparkSession  # noqa: E402
    23	from pyspark.sql import functions as F  # noqa: E402
    24	
    25	from src.common import config  # noqa: E402
    26	from src.features import definitions as D  # noqa: E402
    27	
    28	CONFIG = ROOT / "src" / "data" / "config" / "generator.yml"
    29	MODEL = "issuer_inhouse_xgb"
    30	EXPERIMENT_DIR = "fraud-demo-mlflow"
    31	# Capped so pred_contribs stays well under 5ms per record at serving (R2).
    32	PARAMS = {"objective": "binary:logistic", "eval_metric": ["aucpr", "logloss"], "tree_method": "hist",
    33	          "max_depth": 6, "eta": 0.08, "subsample": 0.9, "colsample_bytree": 0.9, "min_child_weight": 2.0, "seed": 7}
    34	NUM_BOOST_ROUND, EARLY_STOP = 400, 40
    35	RAY_WORKERS, CPUS_PER_NODE = 2, 4
    36	
    37	
    38	def split_dates(cfg):
    39	    start = dt.date.fromisoformat(cfg["start_date"])
    40	    return {name: ((start + dt.timedelta(days=lo - 1)).isoformat(), (start + dt.timedelta(days=hi - 1)).isoformat())
    41	            for name, (lo, hi) in cfg["splits"].items()}
    42	
    43	
    44	def fit(train_pdf, val_pdf, params, storage_path, workers=RAY_WORKERS, cpus_per_worker=CPUS_PER_NODE - 1):
    45	    """Ray Train XGBoostTrainer, Ray 2.37 API (datasets + label_column; the trainer runs
    46	    xgboost.train per worker on its shard). Early stopping on the validation set. Returns
    47	    (booster sliced to the best iteration, Ray Train result)."""
    48	    import ray
    49	    from ray.train import RunConfig, ScalingConfig
    50	    from ray.train.xgboost import RayTrainReportCallback, XGBoostTrainer
    51	    trainer = XGBoostTrainer(
    52	        datasets={"train": ray.data.from_pandas(train_pdf), "validation": ray.data.from_pandas(val_pdf)},
    53	        label_column="label", params=params, num_boost_round=NUM_BOOST_ROUND,
    54	        scaling_config=ScalingConfig(num_workers=workers, resources_per_worker={"CPU": cpus_per_worker}),
    55	        run_config=RunConfig(name=MODEL, storage_path=storage_path),
    56	        early_stopping_rounds=EARLY_STOP, verbose_eval=25,
    57	        callbacks=[RayTrainReportCallback(frequency=0, checkpoint_at_end=True)])
    58	    result = trainer.fit()
    59	    booster = RayTrainReportCallback.get_model(result.checkpoint)
    60	    best = booster.attr("best_iteration")
    61	    if best is not None:  # xgboost.train returns the last round; keep rounds up to the best one
    62	        booster = booster[: int(best) + 1]
    63	    return booster, result
    64	
    65	
    66	def main():
    67	    ap = config.parser(__doc__)
    68	    ap.add_argument("--config", default=str(CONFIG))
    69	    ap.add_argument("--git-sha", default="unknown")
    70	    ap.add_argument("--dbr-ml-version", default="unknown", help="cluster spark_version (bundle var dbr_ml_version)")
    71	    args = ap.parse_args()
    72	    catalog = config.check_catalog(args)
    73	    cfg = yaml.safe_load(Path(args.config).read_text())
    74	    spark = SparkSession.builder.getOrCreate()
    75	
    76	    import ray
    77	    from ray.util.spark import setup_ray_cluster, shutdown_ray_cluster
    78	    import xgboost
    79	
    80	    feats = spark.table(config.table(catalog, "ml", "auth_features"))
    81	    # float32 halves the Ray object store footprint; DMatrix holds features as float32 anyway.
    82	    cols = [F.col(n).cast("float").alias(n) for n in D.FEATURE_NAMES] + [F.col("is_fraud").cast("tinyint").alias("label")]
    83	    train_pdf = feats.where("split = 'train'").select(*cols).toPandas()
    84	    val_pdf = feats.where("split = 'validation'").select(*cols).toPandas()
    85	    pos = int(train_pdf["label"].sum())
    86	    params = dict(PARAMS, scale_pos_weight=(len(train_pdf) - pos) / max(pos, 1))
    87	    print(f"TRAIN rows train={len(train_pdf)} (fraud {pos}) validation={len(val_pdf)} (fraud {int(val_pdf['label'].sum())})")
    88	
    89	    setup_ray_cluster(max_worker_nodes=RAY_WORKERS, num_cpus_worker_node=CPUS_PER_NODE, num_gpus_worker_node=0)
    90	    try:
    91	        ray.init(ignore_reinit_error=True)
    92	        booster, result = fit(train_pdf, val_pdf, params, f"/Volumes/{catalog}/ops/scratch/ray_train")
    93	        ray_version = ray.__version__
    94	        metrics = {k: float(v) for k, v in (result.metrics or {}).items() if isinstance(v, (int, float))}
    95	    finally:
    96	        shutdown_ray_cluster()
    97	
    98	    from databricks.sdk import WorkspaceClient
    99	    user = WorkspaceClient().current_user.me().user_name
   100	    WorkspaceClient().workspace.mkdirs(f"/Users/{user}/{EXPERIMENT_DIR}")
   101	    mlflow.set_registry_uri("databricks-uc")
   102	    mlflow.set_experiment(f"/Users/{user}/{EXPERIMENT_DIR}/{MODEL}")
   103	    name = f"{catalog}.ml.{MODEL}"
   104	    splits = split_dates(cfg)
   105	    with mlflow.start_run(run_name=f"{MODEL}-ray") as run:
   106	        mlflow.set_tags({"trainer": "ray", "ray_version": ray_version,
   107	                         "dbr_version": os.environ.get("DATABRICKS_RUNTIME_VERSION", "unknown"),
   108	                         "dbr_ml_version": args.dbr_ml_version,
   109	                         "git_sha": args.git_sha, "feature_set_hash": D.feature_set_hash(),
   110	                         **{f"{k}_start": v[0] for k, v in splits.items()}, **{f"{k}_end": v[1] for k, v in splits.items()}})
   111	        mlflow.log_params({**{k: str(v) for k, v in params.items()}, "num_boost_round": NUM_BOOST_ROUND,
   112	                           "early_stopping_rounds": EARLY_STOP, "best_iteration": booster.num_boosted_rounds(),
   113	                           "ray_workers": RAY_WORKERS, "train_rows": len(train_pdf), "train_fraud": pos})
   114	        mlflow.log_metrics(metrics)
   115	        example = val_pdf[D.FEATURE_NAMES].head(5)
   116	        info = mlflow.xgboost.log_model(
   117	            booster, name="model", registered_model_name=name, input_example=example,
   118	            signature=mlflow.models.infer_signature(example, booster.predict(xgboost.DMatrix(example))),
   119	            pip_requirements=[f"xgboost=={xgboost.__version__}", f"numpy=={np.__version__}"])
   120	    version = info.registered_model_version
   121	    mlflow.MlflowClient().set_registered_model_alias(name, "champion", version)
   122	    print(f"TRAIN registered {name} v{version} @champion run {run.info.run_id} rounds {booster.num_boosted_rounds()}")
   123	
   124	
   125	if __name__ == "__main__":
   126	    main()
     1	"""Deterministic simulated vendor scores: network_di, plaid, ews (F2). SIMULATED, not vendor
     2	output. One module for history and live traffic, so a score is the same wherever it is computed.
     3	
     4	Noise comes from a keyed hash of authorization_id, not from an RNG stream, so the scoring
     5	endpoint can recompute exactly the plaid and ews scores the generator stored.
     6	
     7	Documented biases (BUILD-SPEC section 2):
     8	- network_di adds a cross-border travel penalty that does not depend on tenure.
     9	- plaid scores freshly linked bank accounts high (account-linkage freshness).
    10	- ews scores young accounts high (new-account risk).
    11	All scores are on 0 to 999, rounded to 2 decimals (score_event.fraud_score is DECIMAL(18,2)).
    12	"""
    13	from pathlib import Path
    14	
    15	import numpy as np
    16	import yaml
    17	
    18	CONFIG = Path(__file__).resolve().parents[1] / "data" / "config" / "generator.yml"
    19	SALTS = {"ndi_noise": 0x9E37, "ndi_signal": 0x85EB, "plaid_noise": 0xC2B2, "ews_noise": 0x27D4, "latency": 0x1656}
    20	BANDS = ((300.0, "low"), (600.0, "medium"), (800.0, "high"))
    21	
    22	
    23	def load_params(path=CONFIG):
    24	    return yaml.safe_load(Path(path).read_text())["vendor_sim"]
    25	
    26	
    27	def _mix64(x):
    28	    """splitmix64 finalizer on uint64 arrays."""
    29	    with np.errstate(over="ignore"):
    30	        x = (x ^ (x >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    31	        x = (x ^ (x >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    32	        return x ^ (x >> np.uint64(31))
    33	
    34	
    35	def uniform(ids, salt):
    36	    """Uniform [0, 1) keyed by (id, salt). Same id and salt give the same value everywhere."""
    37	    x = np.asarray(ids, dtype=np.int64).astype(np.uint64)
    38	    with np.errstate(over="ignore"):
    39	        x = _mix64(x * np.uint64(0x100000001B3) + np.uint64(SALTS[salt]))
    40	    return (x >> np.uint64(11)).astype(np.float64) * 2.0**-53
    41	
    42	
    43	def normal(ids, salt):
    44	    u1 = np.maximum(uniform(ids, salt), 1e-12)
    45	    u2 = uniform(np.asarray(ids, dtype=np.int64) ^ 0x5DEECE66D, salt)
    46	    return np.sqrt(-2.0 * np.log(u1)) * np.cos(2.0 * np.pi * u2)
    47	
    48	
    49	def _finish(raw):
    50	    return np.round(np.clip(raw, 0.0, 999.0), 2)
    51	
    52	
    53	def score_band(score):
    54	    score = np.asarray(score)
    55	    out = np.full(score.shape, "critical", dtype=object)
    56	    for hi, name in reversed(BANDS):
    57	        out[score < hi] = name
    58	    return out
    59	
    60	
    61	def network_signal(authorization_id, is_fraud, p):
    62	    """What the network sees of a fraud: a strength in [signal_min, 1] for fraud, 0 otherwise."""
    63	    q = p["network_di"]
    64	    u = uniform(authorization_id, "ndi_signal")
    65	    return np.where(np.asarray(is_fraud, dtype=bool), q["signal_min"] + (1.0 - q["signal_min"]) * u, 0.0)
    66	
    67	
    68	def network_di(authorization_id, amount, mcc_group, is_cross_border, is_card_present, signal, p):
    69	    """Simulated network DI score and reason code. The XB_TRAVEL penalty ignores tenure (the planted bias)."""
    70	    q = p["network_di"]
    71	    xb_travel = np.asarray(is_cross_border, dtype=bool) & (np.asarray(mcc_group) == "TRV")
    72	    cnp = ~np.asarray(is_card_present, dtype=bool)
    73	    risk = q["fraud_points"] * np.asarray(signal) + q["noise_sd"] * normal(authorization_id, "ndi_noise")
    74	    raw = (q["base"] + q["amount_coef"] * np.log1p(np.asarray(amount, dtype=float)) + q["cnp_points"] * cnp
    75	           + q["xb_travel_penalty"] * xb_travel + risk)
    76	    reason = np.where(xb_travel, "XB_TRAVEL", np.where(risk > q["risk_reason_points"], "RISK_PATTERN",
    77	                                                      np.where(cnp, "CNP", "BASELINE")))
    78	    return _finish(raw), reason
    79	
    80	
    81	def plaid(authorization_id, plaid_signal, plaid_link_age_days, payment_channel, p):
    82	    """Simulated Plaid score. Fresh bank linkage scores high whatever the customer's history (the bias)."""
    83	    q = p["plaid"]
    84	    fresh = q["link_fresh_points"] * np.exp(-np.asarray(plaid_link_age_days, dtype=float) / q["link_tau_days"])
    85	    signal = q["signal_points"] * np.asarray(plaid_signal, dtype=float)
    86	    raw = (q["base"] + fresh + signal + q["cnp_points"] * (np.asarray(payment_channel) != "pos")
    87	           + q["noise_sd"] * normal(authorization_id, "plaid_noise"))
    88	    reason = np.where(fresh >= np.maximum(signal, q["reason_points"]), "LINK_FRESH",
    89	                      np.where(signal >= q["reason_points"], "ACCOUNT_SIGNAL", "BASELINE"))
    90	    return _finish(raw), reason
    91	
    92	
    93	def ews(authorization_id, ews_signal, ews_account_age_days, amount, p):
    94	    """Simulated EWS score. Young accounts score high whatever their behaviour (the bias)."""
    95	    q = p["ews"]
    96	    young = q["new_account_points"] * np.exp(-np.asarray(ews_account_age_days, dtype=float) / q["age_tau_days"])
    97	    signal = q["signal_points"] * np.asarray(ews_signal, dtype=float)
    98	    raw = (q["base"] + young + signal + q["amount_coef"] * np.log1p(np.asarray(amount, dtype=float))
    99	           + q["noise_sd"] * normal(authorization_id, "ews_noise"))
   100	    reason = np.where(young >= np.maximum(signal, q["reason_points"]), "NEW_ACCOUNT",
   101	                      np.where(signal >= q["reason_points"], "ACCOUNT_SIGNAL", "BASELINE"))
   102	    return _finish(raw), reason
   103	
   104	
   105	def latency_ms(authorization_id, source, p):
   106	    lo, hi = p["latency_ms"][source]
   107	    return np.floor(lo + (hi - lo) * uniform(authorization_id, "latency")).astype(np.int64)
    35	        a[col] = h[col].to_numpy()
    36	    req_day = a["ts"].to_numpy().astype("datetime64[D]")
    37	    a["tenure_days"] = (req_day - pd.to_datetime(h["open_date"]).to_numpy().astype("datetime64[D]")).astype(np.int64)
    38	    a["plaid_link_age_days"] = (req_day - pd.to_datetime(h["plaid_link_date"]).to_numpy().astype("datetime64[D]")).astype(np.int64)
    39	    a["segment_code"] = [segments.segment_code(t, c, x, m) for t, c, x, m in zip(
    40	        a["tenure_days"], a["payment_channel"], a["is_cross_border"], a["merchant_category_code"])]
    41	    a["payment_txn_id"] = ids.payment_txn_id(a["authorization_id"].to_numpy())
    42	    rule_ids = routing_seed.rule_ids(cfg)
    43	    a["fraud_rule_id"] = a["segment_code"].map(lambda s: rule_ids[s][0]).to_numpy()
    44	
    45	    p = cfg["vendor_sim"]
    46	    sc = scores.vendor_scores(p, a)
    47	    row = routing_seed.active_row(cfg, "v1")  # version 1 is identical for every segment
    48	    deciding, rec = routing.apply(row, {k: v[0] for k, v in sc.items()}, a["amount_requested"].to_numpy(),
    49	                                  a["payment_channel"].to_numpy(), a["payment_channel"].to_numpy() == "pos",
    50	                                  a["is_cross_border"].to_numpy(), a["mcc_group"].to_numpy())
    51	    status = pd.Series(rec).map(routing.AUTH_STATUS).to_numpy()
    52	    approved = rec == "approve"
    53	    rng = rng_for(cfg, chunk, "misc")
    54	    response_ms = rng.integers(60, 240, size=len(a))
    55	    resp = [routing.RESPONSE[r] for r in rec]
    56	    is_pos = (a["payment_channel"] == "pos").to_numpy()
    57	
    58	    out["authorization"] = pd.DataFrame({
    59	        "authorization_id": a["authorization_id"], "payment_txn_id": a["payment_txn_id"],
    60	        "cardholder_account_id": a["cardholder_account_id"], "cardholder_profile_id": a["cardholder_profile_id"],
    61	        "pan_record_id": a["pan_record_id"], "merchant_id": a["merchant_id"], "amount_requested": a["amount_requested"],
    62	        "amount_authorized": np.where(approved, a["amount_requested"], 0.0), "auth_status": status,
    63	        "merchant_category_code": a["merchant_category_code"], "payment_channel": a["payment_channel"],
    64	        "is_card_present": is_pos, "card_type": a["card_type"], "currency_code": a["currency_code"],
    65	        "request_timestamp": a["ts"], "response_timestamp": a["ts"].to_numpy() + response_ms.astype("timedelta64[ms]"),
    66	        "token_used": True, "auth_source": "real_time", "fraud_score": deciding, "fraud_flag": pd.Series(rec).map(FRAUD_FLAG).to_numpy()})
    67	    out["payment_txn"] = pd.DataFrame({
    68	        "payment_txn_id": a["payment_txn_id"], "cardholder_account_id": a["cardholder_account_id"],
    69	        "cardholder_profile_id": a["cardholder_profile_id"], "pan_record_id": a["pan_record_id"],
    70	        "merchant_id": a["merchant_id"], "device_id": a["device_id"],
    71	        "channel_type": a["payment_channel"].map(PAYMENT_CHANNEL_TYPE), "mcc": a["merchant_category_code"],
    72	        "is_cross_border": a["is_cross_border"], "transaction_amount": a["amount_requested"],
    73	        "original_currency_code": a["currency_code"], "transaction_timestamp": a["ts"],
    74	        "payment_txn_status": pd.Series(rec).map(TXN_STATUS), "decline_reason": [r[1] for r in resp],
    75	        "tokenization_flag": True, "network": a["network"]})
    76	    out["authorization_ext"] = pd.DataFrame({"authorization_id": a["authorization_id"], "response_code": [r[0] for r in resp],
    77	                                             "decline_reason": [r[1] for r in resp]})
    78	    out["auth_ground_truth"] = labels.ground_truth(a)
    79	    se = scores.score_events(p, a, sc, rec)
    80	    out["score_event_ext"] = se[["score_event_id", "score_source"]].copy()
     1	"""AC-11 then AC-12: T4 offline fails on the swap_scores plant, then passes on the champion.
     2	Run the plant test first (pytest runs this file top to bottom)."""
     3	import json
     4	
     5	import pytest
     6	
     7	from tests.gates.conftest import git_sha, run_bundle_job
     8	
     9	pytestmark = pytest.mark.timeout(2400)
    10	
    11	
    12	def latest_run(sql, catalog, plant):
    13	    rows = sql(f"""SELECT run_id, git_sha, passed, metrics, config FROM `{catalog}`.`ops`.`gate_run`
    14	                   WHERE gate_id = 'T4' AND plant = '{plant}' ORDER BY run_ts DESC LIMIT 1""")
    15	    assert rows, f"no T4 gate_run row for plant {plant}"
    16	    r = rows[0]
    17	    return r, json.loads(r["metrics"]), json.loads(r["config"])
    18	
    19	
    20	def test_t4_fails_on_planted_score_swap(sql, catalog):
    21	    run_bundle_job("gate_t4", plant="swap_scores")
    22	    r, m, _ = latest_run(sql, catalog, "swap_scores")
    23	    print(m)
    24	    assert r["git_sha"] == git_sha()
    25	    assert r["passed"] == "false"
    26	    # No material reduction. With the 2 SE catch margin (Spencer 2026-10-20) the baseline's own score
    27	    # must catch more than the baseline does, so it declines more goods and the reduction goes negative.
    28	    assert m["relative_reduction"] < 0.05, m["relative_reduction"]
    29	    assert m["catch_margin_z"] == 2.0 and m["target_catch"] > m["validation_catch_baseline"]
    30	    assert m["failed_clause"] in ("fdr", "both"), m["failed_clause"]
    31	
    32	
    33	def test_t4_fails_on_planted_shuffle(sql, catalog):
    34	    run_bundle_job("gate_t4", plant="inhouse_shuffled")
    35	    r, m, _ = latest_run(sql, catalog, "inhouse_shuffled")
    36	    print(m)
    37	    assert r["git_sha"] == git_sha()
    38	    assert r["passed"] == "false"
    39	    assert m["failed_clause"] in ("fdr", "both"), m["failed_clause"]  # signal gone: the FDR clause must fail
    40	
    41	
    42	def test_t4_hero_fdr_30pct_lower_at_equal_catch(sql, catalog):
    43	    run_bundle_job("gate_t4", plant="none")
    44	    r, m, cfg = latest_run(sql, catalog, "none")
    45	    print(m)
    46	    assert r["git_sha"] == git_sha()
    47	    assert cfg["t_star_from"] == "validation" and cfg["score_source"] == "issuer_inhouse"
    48	    assert cfg["catch_margin_z"] == 2.0 and m["validation_catch_inhouse"] >= m["target_catch"]
    49	    assert cfg["holdout"]["status"] == "fresh_seed" and cfg["seed"] == 20261020
    50	    for k in ("n_val_hero_fraud", "n_test_hero_fraud", "catch_diff_ci_low", "hero_fraud_rate", "portfolio_fraud_rate"):
    51	        assert m[k] is not None, k
    52	    assert m["missing_scores"] == 0
    53	    assert m["fdr_inhouse"] <= 0.70 * m["fdr_baseline"]
    54	    assert m["catch_inhouse"] >= m["catch_baseline"]
    55	    assert m["ci_low"] is not None and m["ci_high"] is not None
    56	    hero = sql(f"""SELECT count(*) AS n FROM `{catalog}`.`ops`.`t4_offline_result`
    57	                   WHERE run_id = '{r['run_id']}' AND scope = 'hero' AND split = 'test' AND ci_low IS NOT NULL""")
    58	    assert int(hero[0]["n"]) == 1
    59	    assert r["passed"] == "true"
     1	"""T4 method (Design, T4 method): t* from validation at equal catch, FDR and catch on test, and
     2	the swap plant reproducing the baseline cannot pass."""
     3	import numpy as np
     4	import pandas as pd
     5	
     6	from src.gates import t4_offline_eval as T4
     7	
     8	
     9	def frame(rng, n, n_fraud, separation):
    10	    is_fraud = np.zeros(n, bool)
    11	    is_fraud[:n_fraud] = True
    12	    base = np.where(is_fraud, rng.normal(780, 60, n), rng.normal(600, 90, n))
    13	    inhouse = np.where(is_fraud, rng.normal(500 + separation, 80, n), rng.normal(300, 80, n))
    14	    return pd.DataFrame({"is_fraud": is_fraud, "baseline_declined": base >= 700, "score": inhouse, "network": base})
    15	
    16	
    17	def test_t_star_is_highest_threshold_at_target_catch():
    18	    scores = np.array([900, 800, 700, 600, 100, 50])
    19	    fraud = np.array([True, True, True, True, False, False])
    20	    assert T4.choose_t_star(scores, fraud, 0.75) == 700  # 3 of 4 fraud caught
    21	    assert T4.choose_t_star(scores, fraud, 0.76) == 600
    22	    assert T4.choose_t_star(scores, fraud, 1.0) == 600
    23	
    24	
    25	def test_separating_model_passes_and_swap_fails():
    26	    rng = np.random.default_rng(1)
    27	    val, test = frame(rng, 20000, 200, 450), frame(rng, 30000, 300, 450)
    28	    good = T4.evaluate(val, test)
    29	    assert good["passed"] and good["relative_reduction"] > 0.3
    30	    swap = T4.evaluate(val.assign(score=val.network), test.assign(score=test.network))
    31	    assert not swap["passed"]
    32	    # The baseline's own score at the margin's higher catch pays for it in false declines.
    33	    assert swap["relative_reduction"] < 0
    34	    swap0 = T4.evaluate(val.assign(score=val.network), test.assign(score=test.network), z=0.0)
    35	    assert not swap0["passed"] and abs(swap0["relative_reduction"]) < 0.1
    36	
    37	
    38	def test_bootstrap_interval_brackets_point_estimate():
    39	    rng = np.random.default_rng(2)
    40	    test = frame(rng, 30000, 300, 450)
    41	    declined_in = test.score >= 600
    42	    rr = T4.relative_reduction(T4.rates(declined_in, test.is_fraud)["fdr"], T4.rates(test.baseline_declined, test.is_fraud)["fdr"])
    43	    lo, hi = T4.bootstrap_interval(test.baseline_declined, declined_in, test.is_fraud, n=200)
    44	    assert lo <= rr <= hi
    45	
    46	
    47	def test_catch_margin_adds_two_standard_errors():
    48	    # 94.0% baseline catch on 248 validation fraud: SE = sqrt(.94 * .06 / 248) = 0.01508.
    49	    assert abs(T4.target_catch(0.94, 248) - (0.94 + 2 * 0.0150806)) < 1e-6
    50	    assert T4.target_catch(0.99, 10) == 1.0  # capped
    51	    assert T4.target_catch(0.5, 0) == 0.5
    52	
    53	
    54	def test_catch_margin_lowers_t_star_and_z0_is_the_old_rule():
    55	    rng = np.random.default_rng(3)
    56	    val, test = frame(rng, 20000, 250, 300), frame(rng, 30000, 300, 300)
    57	    old, new = T4.evaluate(val, test, z=0.0), T4.evaluate(val, test)
    58	    base = T4.rates(val.baseline_declined, val.is_fraud)["catch"]
    59	    assert old["target_catch"] == base
    60	    assert old["t_star"] == T4.choose_t_star(val.score, val.is_fraud, base)  # plant: z=0 reproduces the pre-margin rule
    61	    assert new["target_catch"] > base and new["t_star"] < old["t_star"]
    62	    assert new["validation"]["inhouse"]["catch"] >= new["target_catch"]
    63	
    64	
    65	def test_shuffled_scores_fail_and_name_the_clause():
    66	    rng = np.random.default_rng(4)
    67	    val, test = frame(rng, 20000, 250, 450), frame(rng, 30000, 300, 450)
    68	    good = T4.evaluate(val, test)
    69	    assert good["passed"] and good["failed_clause"] is None
    70	    shuf = T4.evaluate(val.assign(score=rng.permutation(val.score.to_numpy())),
    71	                       test.assign(score=rng.permutation(test.score.to_numpy())))
    72	    assert not shuf["passed"] and shuf["failed_clause"] in ("fdr", "both")
    73	
    74	
    75	def test_paired_catch_interval_brackets_the_difference():
    76	    rng = np.random.default_rng(5)
    77	    test = frame(rng, 30000, 300, 450)
    78	    declined_in = test.score >= 600
    79	    d = T4.rates(declined_in, test.is_fraud)["catch"] - T4.rates(test.baseline_declined, test.is_fraud)["catch"]
    80	    lo, hi = T4.paired_catch_interval(test.baseline_declined, declined_in, test.is_fraud, n=300)
    81	    assert lo <= d <= hi
     1	"""T4 knob (Spencer 2026-10-20): fraud.hero_fraud_mult adds cross-border cash-out incidents on
     2	5y+ premium cards, uniform over all days, while overall prevalence stays inside AC-4."""
     3	import copy
     4	from pathlib import Path
     5	
     6	import numpy as np
     7	import yaml
     8	
     9	from src.data.generator import authorizations, cardholders
    10	from src.data.generator import chunk as C
    11	
    12	CONFIG = Path(__file__).resolve().parents[2] / "src" / "data" / "config" / "generator.yml"
    13	CHUNKS = range(8)
    14	
    15	
    16	def fraud_counts(cfg):
    17	    hero = total = 0
    18	    days = []
    19	    for k in CHUNKS:
    20	        hidden, _, _, _ = cardholders.generate(cfg, k, C.rng_for(cfg, k, "cardholders"))
    21	        f = authorizations.fraud(cfg, hidden, k, np.random.default_rng([cfg["seed"], k, 99]))
    22	        prem = hidden["is_t3_premium"].to_numpy()[f["ch"].to_numpy()]
    23	        hero += int((prem & (f["fraud_type"] == "cross_border_cashout").to_numpy()).sum())
    24	        total += len(f)
    25	        days.append(((f["ts"].to_numpy() - np.datetime64(cfg["start_date"], "s")) // np.timedelta64(1, "D")))
    26	    return hero, total, np.concatenate(days)
    27	
    28	
    29	def test_knob_raises_hero_fraud_and_keeps_prevalence_in_band():
    30	    cfg = yaml.safe_load(CONFIG.read_text())
    31	    assert cfg["fraud"]["hero_fraud_mult"] == 2.7
    32	    off = copy.deepcopy(cfg)
    33	    off["fraud"]["hero_fraud_mult"] = 1.0  # plant: knob off must not move hero fraud
    34	    hero_on, total_on, days_on = fraud_counts(cfg)
    35	    hero_off, _, _ = fraud_counts(off)
    36	    # Expected 2.7x; over 8 chunks incident sizes move it about +/-0.5 (2.4 on seed 20261019, 3.2 on 20261020).
    37	    assert 2.2 <= hero_on / hero_off <= 3.3, (hero_on, hero_off)
    38	    genuine = cfg["target_authorizations"] / cfg["n_chunks"] * len(CHUNKS)
    39	    prevalence = total_on / (genuine + total_on)
    40	    assert 0.0012 <= prevalence <= 0.0018, prevalence
    41	    # Spread over all days: the last 30 days hold close to a third of the fraud.
    42	    late = (days_on >= cfg["days"] - 30).mean()
    43	    assert 0.25 <= late <= 0.42, late

Genie
The key integrity issue is now clear: the holdout rows are fresh, but the synthetic population was deliberately reshaped toward the exact hero definition after an earlier test result. I’m finishing edge-case and control-strength checks before summarizing severity.
exec
/bin/zsh -lc "git log --oneline --decorate c98339f..HEAD; git diff --check c98339f..HEAD; nl -ba src/gates/t4_offline_eval.py | sed -n '31,106p'; nl -ba src/gates/t4_offline_eval.py | sed -n '127,205p'; nl -ba src/common/segments.py | sed -n '20,55p'; nl -ba src/data/generator/authorizations.py | sed -n '120,170p'; nl -ba src/data/config/generator.yml | sed -n '1,7p;54,77p'" in ~/fraud-false-decline-demo-t4
 succeeded in 46ms:
    31	def rates(declined, is_fraud):
    32	    declined, is_fraud = np.asarray(declined, bool), np.asarray(is_fraud, bool)
    33	    n_fraud, n_good = int(is_fraud.sum()), int((~is_fraud).sum())
    34	    return {"n_good": n_good, "n_fraud": n_fraud,
    35	            "fdr": float((declined & ~is_fraud).sum() / n_good) if n_good else float("nan"),
    36	            "catch": float((declined & is_fraud).sum() / n_fraud) if n_fraud else float("nan")}
    37	
    38	
    39	def choose_t_star(scores, is_fraud, target_catch):
    40	    """Highest threshold t with share(fraud score >= t) >= target_catch: the k-th highest
    41	    fraud score, k = ceil(target_catch * n_fraud)."""
    42	    fraud_scores = np.sort(np.asarray(scores, float)[np.asarray(is_fraud, bool)])[::-1]
    43	    k = max(1, math.ceil(round(target_catch * len(fraud_scores), 9)))
    44	    return float(fraud_scores[min(k, len(fraud_scores)) - 1])
    45	
    46	
    47	def relative_reduction(fdr_inhouse, fdr_baseline):
    48	    return 1.0 - fdr_inhouse / fdr_baseline if fdr_baseline > 0 else float("nan")
    49	
    50	
    51	def bootstrap_interval(base_declined, in_declined, is_fraud, n=N_BOOT, seed=BOOT_SEED):
    52	    """95% percentile interval of the relative reduction over n resamples of the test rows."""
    53	    rng = np.random.default_rng(seed)
    54	    good = ~np.asarray(is_fraud, bool)
    55	    b = (np.asarray(base_declined, bool) & good).astype(np.int64)
    56	    i = (np.asarray(in_declined, bool) & good).astype(np.int64)
    57	    m = len(b)
    58	    out = np.empty(n)
    59	    for r in range(n):
    60	        idx = rng.integers(0, m, m)
    61	        nb = b[idx].sum()
    62	        out[r] = 1.0 - i[idx].sum() / nb if nb else np.nan
    63	    lo, hi = np.nanpercentile(out, [2.5, 97.5])
    64	    return float(lo), float(hi)
    65	
    66	
    67	def paired_catch_interval(base_declined, in_declined, is_fraud, n=N_BOOT, seed=BOOT_SEED):
    68	    """95% interval of catch_inhouse - catch_baseline, resampling the same fraud cases for both."""
    69	    rng = np.random.default_rng(seed)
    70	    fraud = np.asarray(is_fraud, bool)
    71	    b = np.asarray(base_declined, bool)[fraud].astype(float)
    72	    i = np.asarray(in_declined, bool)[fraud].astype(float)
    73	    if not len(b):
    74	        return float("nan"), float("nan")
    75	    d = np.empty(n)
    76	    for r in range(n):
    77	        idx = rng.integers(0, len(b), len(b))
    78	        d[r] = i[idx].mean() - b[idx].mean()
    79	    lo, hi = np.percentile(d, [2.5, 97.5])
    80	    return float(lo), float(hi)
    81	
    82	
    83	def target_catch(base_catch, n_fraud, z=CATCH_MARGIN_Z):
    84	    """Baseline validation catch plus z binomial standard errors, capped at 1."""
    85	    if not n_fraud:
    86	        return base_catch
    87	    return min(1.0, base_catch + z * math.sqrt(max(base_catch * (1.0 - base_catch), 0.0) / n_fraud))
    88	
    89	
    90	def evaluate(val, test, threshold=None, z=CATCH_MARGIN_Z):
    91	    """val/test: frames with is_fraud, baseline_declined, score (hero cohort rows only)."""
    92	    base_val = rates(val["baseline_declined"], val["is_fraud"])
    93	    target = target_catch(base_val["catch"], base_val["n_fraud"], z)
    94	    t_star = choose_t_star(val["score"], val["is_fraud"], target) if threshold is None else threshold
    95	    in_val = rates(val["score"] >= t_star, val["is_fraud"])
    96	    base_test = rates(test["baseline_declined"], test["is_fraud"])
    97	    in_test = rates(test["score"] >= t_star, test["is_fraud"])
    98	    rr = relative_reduction(in_test["fdr"], base_test["fdr"])
    99	    fdr_ok = bool(in_test["fdr"] <= MAX_RATIO * base_test["fdr"])
   100	    catch_ok = bool(in_test["catch"] >= base_test["catch"])
   101	    passed = fdr_ok and catch_ok
   102	    failed = None if passed else ("both" if not (fdr_ok or catch_ok) else ("fdr" if not fdr_ok else "catch"))
   103	    return {"t_star": t_star, "target_catch": target, "catch_margin_z": z, "failed_clause": failed,
   104	            "validation": {"baseline": base_val, "inhouse": in_val},
   105	            "test": {"baseline": base_test, "inhouse": in_test}, "relative_reduction": rr, "passed": passed}
   106	
   127	    if plant == "swap_scores":
   128	        score = spark.table(t("transaction", "authorization")).select("authorization_id", F.col("fraud_score").cast("double").alias("score"))
   129	        score_source = "network_di_after_rules (plant swap_scores)"
   130	    else:
   131	        inhouse = ids.SCORE_SOURCES.index("issuer_inhouse")
   132	        score = (spark.table(t("fraud", "score_event")).where(f"pmod(score_event_id, 4) = {inhouse}")
   133	                 .select("authorization_id", F.col("fraud_score").cast("double").alias("score")))
   134	        score_source = "issuer_inhouse"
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
   176	        fb, fi = div(r.fp_base, r.n_good), div(r.fp_in, r.n_good)
   177	        out.append((r.segment_code, "test", r.n_good, r.n_fraud, fb, fi, div(r.tp_base, r.n_fraud), div(r.tp_in, r.n_fraud),
   178	                    t_star, relative_reduction(fi, fb) if fb else None, None, None, None))
   179	    cols = [f.name for f in schema if f.name not in ("run_id", "run_ts", "plant")]
   180	    body = T.StructType([schema[c] for c in cols])
   181	    df = spark.createDataFrame([tuple(None if isinstance(v, float) and math.isnan(v) else v for v in o) for o in out], body)
   182	    (df.select(F.lit(rid).alias("run_id"), run_ts.alias("run_ts"), F.lit(plant).alias("plant"), *cols)
   183	     .select(*[f.name for f in schema]).write.insertInto(t("ops", "t4_offline_result")))
   184	
   185	    bt, it = res["test"]["baseline"], res["test"]["inhouse"]
   186	    metrics = {"t_star": t_star, "relative_reduction": res["relative_reduction"], "ci_low": ci[0], "ci_high": ci[1],
   187	               "fdr_baseline": bt["fdr"], "fdr_inhouse": it["fdr"], "catch_baseline": bt["catch"], "catch_inhouse": it["catch"],
   188	               "n_good": bt["n_good"], "n_fraud": bt["n_fraud"], "missing_scores": missing,
   189	               "validation_catch_baseline": res["validation"]["baseline"]["catch"],
   190	               "validation_catch_inhouse": res["validation"]["inhouse"]["catch"],
   191	               "target_catch": res["target_catch"], "catch_margin_z": res["catch_margin_z"],
   192	               "failed_clause": res["failed_clause"],
   193	               "n_val_hero_fraud": res["validation"]["baseline"]["n_fraud"], "n_test_hero_fraud": bt["n_fraud"],
   194	               "catch_diff_ci_low": catch_ci[0], "catch_diff_ci_high": catch_ci[1],
   195	               "hero_fraud_rate": bt["n_fraud"] / (bt["n_fraud"] + bt["n_good"]) if (bt["n_fraud"] + bt["n_good"]) else None,
   196	               "portfolio_fraud_rate": portfolio}
   197	    run_cfg = {"catalog": catalog, "splits": cfg["splits"], "start_date": cfg["start_date"], "t_star_from": "validation",
   198	               "seed": cfg["seed"], "holdout": cfg.get("holdout", {"status": "reused"}),
   199	               "catch_margin_z": CATCH_MARGIN_Z,
   200	               "max_ratio": MAX_RATIO, "score_source": score_source, "bootstrap": {"n": N_BOOT, "seed": BOOT_SEED}}
   201	    gate_record.write(spark, catalog, args, rid, passed, metrics, run_cfg)
   202	    if not passed:
   203	        raise SystemExit(f"T4 failed (plant={plant}): relative reduction {res['relative_reduction']:.4f}")
   204	
   205	
    20	    "TRV": [(3000, 3299), (3501, 3999), (4411, 4411), (4511, 4511), (4722, 4722), (7011, 7011)],
    21	    "GRO": [(5411, 5411), (5422, 5422), (5441, 5441), (5451, 5451)],
    22	    "DIG": [(5815, 5818)],
    23	}
    24	
    25	HERO_SEGMENTS = ("T3PXTRV", "T3OXTRV", "T3MXTRV")
    26	HERO_TIERS = ("platinum", "enterprise")
    27	FALLBACK_CODE = "FALLBACK"
    28	CRITERIA_VERSION = "v1"
    29	
    30	
    31	def tenure_band(tenure_days):
    32	    for code, _, lo, hi in TENURE_BANDS:
    33	        if tenure_days >= lo and (hi is None or tenure_days < hi):
    34	            return code
    35	    raise ValueError(f"negative tenure: {tenure_days}")
    36	
    37	
    38	def mcc_group(mcc):
    39	    m = int(mcc)
    40	    for group, ranges in MCC_RANGES.items():
    41	        if any(lo <= m <= hi for lo, hi in ranges):
    42	            return group
    43	    return "RET"
    44	
    45	
    46	def segment_code(tenure_days, payment_channel, is_cross_border, mcc):
    47	    return f"{tenure_band(tenure_days)}{CHANNELS[payment_channel]}{CROSS_BORDER[bool(is_cross_border)]}{mcc_group(mcc)}"
    48	
    49	
    50	def is_hero(segment, account_tier):
    51	    return segment in HERO_SEGMENTS and account_tier in HERO_TIERS
    52	
    53	
    54	def all_segments():
    55	    """The 72 segment codes in a stable order (tenure, channel, cross-border, MCC group)."""
   120	    for kind in ("card_testing", "account_takeover", "cross_border_cashout"):
   121	        f = fc[kind]
   122	        victims, sizes = _incidents(rng, f, n_ch, pool if kind == "cross_border_cashout" else None,
   123	                                    f.get("victim_t3_premium_share", 0.0))
   124	        mult = fc.get("hero_fraud_mult", 1.0)
   125	        if kind == "cross_border_cashout" and mult > 1.0 and len(pool):
   126	            # T4 knob (iteration 1, Spencer 2026-10-20): more cash-out incidents on 5y+ premium cards, spread
   127	            # uniformly over all days like the rest, so validation and test keep the same fraud mix.
   128	            k = rng.poisson(f["rate"] * n_ch * f.get("victim_t3_premium_share", 0.0) * (mult - 1.0))
   129	            victims = np.r_[victims, pool[rng.integers(len(pool), size=k)]]
   130	            sizes = np.r_[sizes, f["min_auths"] + rng.poisson(f["extra_auths"], size=k)]
   131	        if not len(victims):
   132	            continue
   133	        ch = np.repeat(victims, sizes)
   134	        inc = np.repeat(np.arange(len(victims)) + inc_no, sizes)
   135	        inc_no += len(victims)
   136	        first = np.repeat(rng.integers(0, window_s, size=len(victims)), sizes)
   137	        gaps = rng.integers(f["gap_s"][0], f["gap_s"][1] + 1, size=len(ch))
   138	        starts = np.r_[0, np.cumsum(sizes)[:-1]]
   139	        csum = np.cumsum(gaps)
   140	        offset = csum - np.repeat(csum[starts], sizes)
   141	        ts = start + (first + offset).astype("timedelta64[s]")
   142	        m = len(ch)
   143	        if kind == "card_testing":
   144	            channel = np.full(m, "online", dtype=object)
   145	            groups = np.where(rng.random(m) < 0.5, "DIG", "RET").astype(object)
   146	            amount = np.round(rng.uniform(*f["amount"], size=m), 2)
   147	            xb = np.repeat(rng.random(len(victims)) < f["cross_border"], sizes)
   148	        elif kind == "account_takeover":
   149	            channel = np.where(rng.random(m) < 0.5, "online", "mobile").astype(object)
   150	            groups = np.where(rng.random(m) < f["digital"], "DIG", "RET").astype(object)
   151	            amount = np.round(f["median"] * np.exp(f["sigma"] * rng.standard_normal(m)), 2)
   152	            xb = np.zeros(m, dtype=bool)
   153	        else:
   154	            mix = f["channel_mix"]
   155	            channel = np.asarray(list(mix), dtype=object)[rng.choice(len(mix), size=m, p=np.asarray(list(mix.values())))]
   156	            groups = np.where(rng.random(m) < f["travel_mcc"], "TRV", "RET").astype(object)
   157	            amount = np.round(f["median"] * np.exp(f["sigma"] * rng.standard_normal(m)), 2)
   158	            xb = np.ones(m, dtype=bool)
   159	        fraud_device = ids.BASE["device"] + chunk * ids.CHUNK_STRIDE + FRAUD_DEVICE_OFFSET + inc
   160	        own_phone = hidden["device_base"].to_numpy()[ch]
   161	        device = np.where(rng.random(m) < fc["new_device_cnp"], fraud_device, own_phone)
   162	        device = pd.array(device, dtype="Int64")
   163	        device[channel == "pos"] = pd.NA
   164	        frames.append(pd.DataFrame({
   165	            "ch": ch, "ts": ts, "payment_channel": channel, "mcc_group": groups,
   166	            "merchant_category_code": _codes(rng, cfg, groups), "amount_requested": np.maximum(amount, 0.5),
   167	            "is_cross_border": xb, "currency_code": np.where(xb, _foreign(rng, home[ch], cfg), home[ch]),
   168	            "merchant_id": _merchants(rng, groups), "device_id": device, "is_fraud": True, "fraud_type": kind}))
   169	    out = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)
   170	    return out[out["ts"] < start + np.timedelta64(window_s, "s")]
     1	# Generator config (FR-4). Fixed seed. Every knob change for T4 is logged in the state file
     2	# Discoveries (R4); tuning reads the validation window only, never the test window.
     3	# Fresh holdout (Genie A10, Spencer 2026-10-20): the knob and the T4 margin were set after a test-window
     4	# result on seed 20261019, so the rerun uses a seed whose test window nobody has seen.
     5	seed: 20261020
     6	holdout: {status: fresh_seed, previous_seed: 20261019, decided: "2026-10-20"}
     7	start_date: "2026-07-15"     # day 1; 90 days, last day 2026-10-12
    54	fraud:
    55	  # incidents per cardholder over the window; auths per incident = min + Poisson(extra)
    56	  card_testing: {rate: 0.00196, min_auths: 4, extra_auths: 4.0, amount: [0.5, 4.99], gap_s: [10, 90], cross_border: 0.5}
    57	  account_takeover: {rate: 0.0063, min_auths: 1, extra_auths: 1.5, median: 600.0, sigma: 0.6, gap_s: [60, 900], digital: 0.7}
    58	  cross_border_cashout: {rate: 0.0150, min_auths: 2, extra_auths: 2.0, median: 1100.0, sigma: 0.5, gap_s: [120, 1800],
    59	                         travel_mcc: 0.8, victim_t3_premium_share: 0.7, channel_mix: {online: 0.5, pos: 0.4, mobile: 0.1}}
    60	  # T4 knob iteration 1 (Spencer 2026-10-20): 2.7x hero-cohort cash-out over all days; card testing and account
    61	  # takeover rates scaled 0.35x (from 0.0056 and 0.0180) so overall prevalence stays inside AC-4 (0.12%-0.18%).
    62	  hero_fraud_mult: 2.7
    63	  hour_uniform: true
    64	  new_device_cnp: 0.9                                # fraud CNP auths on a device the card never used
    65	
    66	routing_v1:
    67	  deciding_source: network_di_rules
    68	  decline_threshold: 700
    69	  review_threshold: 650
    70	  static_rules:
    71	    - {name: cnp_high_amount, when: {is_card_present: false, amount_gte: 1500}, points: 60}
    72	    - {name: digital_goods_cnp, when: {is_card_present: false, mcc_group_in: [DIG], amount_gte: 200}, points: 40}
    73	
    74	vendor_sim:                  # SIMULATED, not vendor output
    75	  network_di: {base: 170.0, amount_coef: 28.0, cnp_points: 35.0, noise_sd: 70.0, fraud_points: 330.0, signal_min: 0.25,
    76	               xb_travel_penalty: 250.0, risk_reason_points: 120.0}
    77	  plaid: {base: 180.0, link_fresh_points: 320.0, link_tau_days: 21.0, signal_points: 360.0, cnp_points: 25.0,

  ✓ Inspect diff and repository guidance
  ✓ Trace gate statistics and leakage
  ✓ Assess generator and negative controls
  ✓ Verify tests and report findings
Genie
**Findings**
- **High — benchmark overfitting:** `hero_fraud_mult` was introduced after observing an earlier test result (`src/data/config/generator.yml:3`). It injects 2.7× cash-out fraud into premium T3 cards and suppresses other fraud types (`src/data/config/generator.yml:56`, `src/data/config/generator.yml:60`). Cash-outs are forced cross-border and usually travel MCC (`src/data/generator/authorizations.py:153`), exactly matching the hero definition (`src/common/segments.py:25`). A fresh RNG seed prevents row leakage, but not data-generating-process/test feedback. Thus T4 can pass because the benchmark was reshaped toward its target cohort and an easier fraud mix.
- **Medium — knob test overclaims:** the test counts every premium cash-out as “hero” (`tests/unit/test_hero_fraud_knob.py:22`), ignoring that hero membership also requires cross-border travel MCC. Since only 80% receive `TRV` (`src/data/config/generator.yml:59`), it does not actually verify hero-cohort fraud growth.
- **Medium — uncertainty is informational only:** pass/fail uses raw test point estimates (`src/gates/t4_offline_eval.py:99`); the paired catch CI is merely recorded (`src/gates/t4_offline_eval.py:194`). Consequently a statistically uncertain 30% FDR reduction or nonnegative catch difference can still pass.
- **Low — shuffled plant reporting bug:** hero evaluation uses shuffled Pandas scores (`src/gates/t4_offline_eval.py:142`), but per-segment output is computed from the original Spark scores (`src/gates/t4_offline_eval.py:156`). Plant segment diagnostics therefore do not represent the plant.
- **Low — empty validation fraud crashes:** `choose_t_star` indexes an empty array when validation has zero fraud (`src/gates/t4_offline_eval.py:42`), rather than producing a controlled gate failure.

**Answers**
1. The 2-SE calculation itself is validation-only (`src/gates/t4_offline_eval.py:92`) and has no direct test-window leakage. Its selection was influenced by the previous seed’s test result, explicitly acknowledged at `src/data/config/generator.yml:3`.
2. Yes—the hero knob makes the synthetic benchmark favorable for the exact evaluated cohort, so the pass is not clean independent evidence.
3. `swap_scores` proves the baseline cannot satisfy the improvement gate, not that a signal-free model fails (`src/gates/t4_offline_eval.py:127`). `inhouse_shuffled` is the valid no-signal control and does exercise the real pass logic (`src/gates/t4_offline_eval.py:142`), though only for one deterministic permutation.
4. No obvious unconditional false-pass bug; the principal integrity risks are benchmark tuning and point-estimate-only acceptance. Review was read-only; tests were not executed.
tokens used
59,773
**Findings**
- **High — benchmark overfitting:** `hero_fraud_mult` was introduced after observing an earlier test result (`src/data/config/generator.yml:3`). It injects 2.7× cash-out fraud into premium T3 cards and suppresses other fraud types (`src/data/config/generator.yml:56`, `src/data/config/generator.yml:60`). Cash-outs are forced cross-border and usually travel MCC (`src/data/generator/authorizations.py:153`), exactly matching the hero definition (`src/common/segments.py:25`). A fresh RNG seed prevents row leakage, but not data-generating-process/test feedback. Thus T4 can pass because the benchmark was reshaped toward its target cohort and an easier fraud mix.
- **Medium — knob test overclaims:** the test counts every premium cash-out as “hero” (`tests/unit/test_hero_fraud_knob.py:22`), ignoring that hero membership also requires cross-border travel MCC. Since only 80% receive `TRV` (`src/data/config/generator.yml:59`), it does not actually verify hero-cohort fraud growth.
- **Medium — uncertainty is informational only:** pass/fail uses raw test point estimates (`src/gates/t4_offline_eval.py:99`); the paired catch CI is merely recorded (`src/gates/t4_offline_eval.py:194`). Consequently a statistically uncertain 30% FDR reduction or nonnegative catch difference can still pass.
- **Low — shuffled plant reporting bug:** hero evaluation uses shuffled Pandas scores (`src/gates/t4_offline_eval.py:142`), but per-segment output is computed from the original Spark scores (`src/gates/t4_offline_eval.py:156`). Plant segment diagnostics therefore do not represent the plant.
- **Low — empty validation fraud crashes:** `choose_t_star` indexes an empty array when validation has zero fraud (`src/gates/t4_offline_eval.py:42`), rather than producing a controlled gate failure.

**Answers**
1. The 2-SE calculation itself is validation-only (`src/gates/t4_offline_eval.py:92`) and has no direct test-window leakage. Its selection was influenced by the previous seed’s test result, explicitly acknowledged at `src/data/config/generator.yml:3`.
2. Yes—the hero knob makes the synthetic benchmark favorable for the exact evaluated cohort, so the pass is not clean independent evidence.
3. `swap_scores` proves the baseline cannot satisfy the improvement gate, not that a signal-free model fails (`src/gates/t4_offline_eval.py:127`). `inhouse_shuffled` is the valid no-signal control and does exercise the real pass logic (`src/gates/t4_offline_eval.py:142`), though only for one deterministic permutation.
4. No obvious unconditional false-pass bug; the principal integrity risks are benchmark tuning and point-estimate-only acceptance. Review was read-only; tests were not executed.
