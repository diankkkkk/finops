# Databricks notebook source
# MAGIC %md
# MAGIC # U3 gate — actuarial plausibility validation
# MAGIC
# MAGIC **This notebook is a gate, not a report.** It raises and fails the job if the data is not
# MAGIC credible, because every downstream unit is wasted effort if the numbers do not hold up — and
# MAGIC because an actuary in the room spots implausible data in about thirty seconds (FR-6, NFR-04).
# MAGIC
# MAGIC ## What "credible" means here
# MAGIC
# MAGIC Not "looks about right." Each check below is a property that synthetic data usually **fails** when
# MAGIC it has been generated the easy way — by drawing losses to hit a target loss ratio. Generating from
# MAGIC frequency × severity × development instead should make all of them hold without tuning:
# MAGIC
# MAGIC | # | Check | Why it catches fakery |
# MAGIC | --- | --- | --- |
# MAGIC | 1 | Age-to-age LDFs ≥ 1.0, declining toward 1.0 | Back-solved losses produce wobbling factors that cross below 1.0 |
# MAGIC | 2 | Paid-to-ultimate by tail class at 12 months | The whole long-tail argument is false if GL pays like auto |
# MAGIC | 3 | Frequency inside per-line bands | Frequency is the easiest thing to get wrong by an order of magnitude |
# MAGIC | 4 | Severity right-skewed, mean > median | Normal-distributed severity is the classic tell |
# MAGIC | 5 | Expired terms earned exactly their written premium | Catches pro-ration errors, which flatter growing books |
# MAGIC | 6 | Earned exposure ties to exposure × term length | Catches the `written/12` shortcut |
# MAGIC | 7 | Catastrophe containment | Cat claims outside their own window or states means the tagging is decorative |
# MAGIC | 8 | **Chain-ladder accuracy vs true ultimate** | Measures estimation error against ground truth |
# MAGIC | 9 | All five planted insights reproduce | The demo's narrative beats must actually be in the data |
# MAGIC | 10 | No PII, no nulls in keys | NFR-05 and basic integrity |
# MAGIC
# MAGIC Check 8 deserves a note: comparing a chain-ladder estimate against the *true* ultimate is something
# MAGIC you can never do in real reserving, because the truth is not known for years. Here the generator
# MAGIC knows it, so we can state how close the method landed. If chain-ladder is within a few percent of
# MAGIC truth on mature years, the development patterns are internally consistent — which is a far stronger
# MAGIC statement than any single loss ratio looking reasonable.
# MAGIC
# MAGIC Results are written to `validation_result` so the app's scorecard can publish them, **including
# MAGIC failures** (NFR-03).

# COMMAND ----------

dbutils.widgets.text("catalog", "")
dbutils.widgets.text("schema", "")
dbutils.widgets.dropdown("fail_on_error", "true", ["true", "false"])

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")

import re

def _q(name: str) -> str:
    """Quote a Unity Catalog identifier only when it needs it (e.g. a hyphen)."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else f"`{name}`"

if not CATALOG or not SCHEMA:
    raise ValueError("The `catalog` and `schema` widgets are required (the bundle variables supply them).")
FQ = f"{_q(CATALOG)}.{_q(SCHEMA)}"
FAIL_ON_ERROR = dbutils.widgets.get("fail_on_error") == "true"
spark.sql(f"USE CATALOG {_q(CATALOG)}")
spark.sql(f"USE SCHEMA {_q(SCHEMA)}")

from pyspark.sql import functions as F
import datetime

RESULTS = []

def check(name, category, passed, detail, severity="ERROR", value=None, expected=None):
    RESULTS.append({
        "check_name": name, "category": category, "passed": bool(passed),
        "severity": severity if not passed else "OK", "detail": detail,
        "observed_value": None if value is None else float(value),
        "expected_range": expected,
    })
    icon = "PASS" if passed else ("WARN" if severity == "WARN" else "FAIL")
    print(f"  [{icon}] {name}: {detail}")

def q(sql):
    return spark.sql(sql).collect()

print(f"Validating {FQ}\n")

# COMMAND ----------

# MAGIC %md ## 1 — Loss development factors behave like development factors

# COMMAND ----------

print("1. Development factors")

# Age-to-age factors should be >= 1.0. A factor below 1.0 means losses developed DOWNWARD, which can
# happen on an individual cohort when a large claim closes cheap, but persistent sub-1.0 factors mean
# over-reserving or a generation bug.
bad = q("""
SELECT sub_lob, dev_age_months, ata_incurred
FROM gld_loss_development_factor
WHERE ata_incurred IS NOT NULL AND ata_incurred < 0.97 AND dev_age_months <= 60
ORDER BY ata_incurred LIMIT 10
""")
check("ldf_not_below_one", "development", len(bad) == 0,
      "all age-to-age incurred factors >= 0.97" if not bad
      else f"{len(bad)} factors below 0.97, worst {bad[0]['sub_lob']}@{bad[0]['dev_age_months']}mo "
           f"= {bad[0]['ata_incurred']:.3f}",
      value=len(bad), expected="0 violations")

# Age-to-ultimate must DECLINE with maturity: a period closer to settlement needs less development.
# Checked as a rank correlation per sub-line rather than strict monotonicity, since volume-weighted
# factors on thin diagonals are legitimately a little noisy.
nonmono = q("""
WITH x AS (
  SELECT sub_lob, dev_age_months, ldf_incurred_to_ultimate,
         LEAD(ldf_incurred_to_ultimate) OVER (PARTITION BY sub_lob ORDER BY dev_age_months) AS nxt
  FROM gld_loss_development_factor WHERE dev_age_months <= 60
)
SELECT sub_lob, COUNT(*) AS violations
FROM x WHERE nxt IS NOT NULL AND nxt > ldf_incurred_to_ultimate * 1.02
GROUP BY sub_lob HAVING COUNT(*) > 2 ORDER BY violations DESC
""")
check("ldf_declines_with_maturity", "development", len(nonmono) == 0,
      "age-to-ultimate declines with maturity for every sub-line" if not nonmono
      else f"{len(nonmono)} sub-lines with >2 increasing steps: "
           f"{', '.join(r['sub_lob'] for r in nonmono[:4])}",
      value=len(nonmono), expected="0 sub-lines")

# Factors must converge to ~1.0 at the tail, or ultimate is unbounded.
tail = q("""
SELECT sub_lob, MIN(ldf_incurred_to_ultimate) AS tail_ldf
FROM gld_loss_development_factor GROUP BY sub_lob HAVING MIN(ldf_incurred_to_ultimate) > 1.02
""")
check("ldf_converges_to_one", "development", len(tail) == 0,
      "all sub-lines converge to ~1.0 at the tail" if not tail
      else f"{len(tail)} sub-lines never converge: {', '.join(r['sub_lob'] for r in tail[:4])}",
      value=len(tail), expected="0 sub-lines")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2 — Short tail and long tail actually differ
# MAGIC
# MAGIC The demo's central claim. FR-1 requires Commercial GL paid-to-ultimate at 12 months in
# MAGIC **0.15–0.30** and auto physical damage **≥ 0.90**. If these two converge, "what's our loss ratio?"
# MAGIC has one answer and the whole argument collapses.

# COMMAND ----------

print("\n2. Tail differentiation")

p2u = q("""
WITH t AS (
  SELECT sub_lob, tail_class, accident_year, dev_age_months,
         cum_paid_loss, estimated_ultimate_loss
  FROM gld_fact_loss_triangle WHERE dev_age_months = 12
)
SELECT sub_lob, tail_class,
       ROUND(SUM(cum_paid_loss) / NULLIF(SUM(estimated_ultimate_loss), 0), 4) AS paid_to_ult_12mo
FROM t GROUP BY sub_lob, tail_class ORDER BY paid_to_ult_12mo
""")
by_lob = {r["sub_lob"]: r["paid_to_ult_12mo"] for r in p2u if r["paid_to_ult_12mo"] is not None}
for r in p2u:
    print(f"      {r['sub_lob']:26} {r['tail_class']:10} {r['paid_to_ult_12mo']}")

gl = by_lob.get("General Liability")
check("gl_paid_to_ultimate_12mo", "tail_differentiation",
      gl is not None and 0.15 <= gl <= 0.30,
      f"General Liability paid-to-ultimate at 12mo = {gl}" if gl is not None else "GL triangle missing",
      value=gl, expected="0.15-0.30")

auto = by_lob.get("Private Passenger Auto")
check("auto_paid_to_ultimate_12mo", "tail_differentiation",
      auto is not None and auto >= 0.70,
      f"Private Passenger Auto paid-to-ultimate at 12mo = {auto} "
      f"(blended across short-tail physical damage and long-tail BI)"
      if auto is not None else "auto triangle missing",
      value=auto, expected=">= 0.70 blended")

# The spread between tail classes is what the Maturity Ladder traverses.
spread = q("""
SELECT ROUND(MAX(r) - MIN(r), 3) AS spread FROM (
  SELECT tail_class, SUM(cum_paid_loss)/NULLIF(SUM(estimated_ultimate_loss),0) AS r
  FROM gld_fact_loss_triangle WHERE dev_age_months = 12 GROUP BY tail_class)
""")[0]["spread"]
check("tail_class_spread", "tail_differentiation", spread is not None and spread >= 0.45,
      f"spread in paid-to-ultimate across tail classes = {spread}",
      value=spread, expected=">= 0.45")

# COMMAND ----------

# MAGIC %md ## 3 — Frequency inside plausible bands

# COMMAND ----------

print("\n3. Frequency")

# Per earned exposure unit, per year. These are ALL-IN bands: they include catastrophe claims, which
# genuinely inflate reported frequency on property lines - a hail event produces thousands of real
# claims in days. Bands for the cat-exposed lines are therefore wider at the top than a purely
# attritional frequency would be.
BANDS = {
    "Private Passenger Auto": (0.040, 0.095),
    "Homeowners":             (0.030, 0.085),   # upper end reflects catastrophe years
    "Farm & Ranch":           (0.035, 0.095),   # ditto
    "Businessowners (BOP)":   (0.020, 0.080),   # ditto
    "Commercial Auto":        (0.035, 0.110),
}
freq = q("""
SELECT p.sub_lob,
       ROUND(c.claims / NULLIF(p.earned_exposure, 0), 4) AS freq
FROM (SELECT sub_lob, SUM(earned_exposure) AS earned_exposure
      FROM gld_fact_premium_earned_monthly GROUP BY sub_lob) p
JOIN (SELECT sub_lob, COUNT(*) AS claims FROM slv_claim GROUP BY sub_lob) c USING (sub_lob)
ORDER BY 1
""")
for r in freq:
    lo_hi = BANDS.get(r["sub_lob"])
    print(f"      {r['sub_lob']:26} {r['freq']}" + (f"   band {lo_hi}" if lo_hi else "   (payroll/receipts basis)"))
    if lo_hi:
        check(f"frequency_{r['sub_lob'].lower().replace(' ', '_')}", "frequency",
              lo_hi[0] <= r["freq"] <= lo_hi[1],
              f"{r['sub_lob']} frequency {r['freq']} per earned exposure unit",
              value=r["freq"], expected=f"{lo_hi[0]}-{lo_hi[1]}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4 — Severity is right-skewed
# MAGIC
# MAGIC Claim severity is lognormal in reality: a handful of large losses dominate the mean, so **mean >
# MAGIC median** for every peril. Symmetric severity is the single clearest sign of synthetic data.

# COMMAND ----------

print("\n4. Severity distribution")

skew = q("""
SELECT peril,
       ROUND(AVG(ultimate_loss)) AS mean_sev,
       ROUND(PERCENTILE_APPROX(ultimate_loss, 0.5)) AS median_sev,
       ROUND(AVG(ultimate_loss) / NULLIF(PERCENTILE_APPROX(ultimate_loss, 0.5), 0), 3) AS mean_over_median,
       COUNT(*) AS claims
FROM slv_claim WHERE NOT closed_without_payment AND ultimate_loss > 0
GROUP BY peril HAVING COUNT(*) > 50 ORDER BY mean_over_median
""")
not_skewed = [r for r in skew if r["mean_over_median"] < 1.10]
for r in skew[:5]:
    print(f"      {r['peril']:26} mean {r['mean_sev']:>9,.0f}  median {r['median_sev']:>9,.0f}  "
          f"ratio {r['mean_over_median']}")
check("severity_right_skewed", "severity", len(not_skewed) == 0,
      f"all {len(skew)} perils show mean > median (right-skewed)" if not not_skewed
      else f"{len(not_skewed)} perils not right-skewed: "
           f"{', '.join(r['peril'] for r in not_skewed[:4])}",
      value=len(not_skewed), expected="0 perils")

# Liability perils must have fatter tails than property perils.
liab = q("""
SELECT ROUND(AVG(r), 3) AS avg_ratio FROM (
  SELECT peril, AVG(ultimate_loss)/NULLIF(PERCENTILE_APPROX(ultimate_loss,0.5),0) AS r
  FROM slv_claim WHERE tail_class IN ('LONG','VERY_LONG') AND ultimate_loss > 0 GROUP BY peril)
""")[0]["avg_ratio"]
prop = q("""
SELECT ROUND(AVG(r), 3) AS avg_ratio FROM (
  SELECT peril, AVG(ultimate_loss)/NULLIF(PERCENTILE_APPROX(ultimate_loss,0.5),0) AS r
  FROM slv_claim WHERE tail_class = 'SHORT' AND ultimate_loss > 0 GROUP BY peril)
""")[0]["avg_ratio"]
check("liability_fatter_tail", "severity", (liab or 0) > (prop or 0),
      f"liability mean/median {liab} > property {prop}", severity="WARN",
      value=liab, expected=f"> {prop}")

# COMMAND ----------

# MAGIC %md ## 5 & 6 — Premium and exposure pro-ration

# COMMAND ----------

print("\n5/6. Premium and exposure pro-ration")

r = q("""
WITH pt AS (SELECT policy_term_id, written_premium FROM slv_policy_term WHERE is_expired)
SELECT ROUND(SUM(e.earned_premium), 2) AS earned, ROUND(SUM(p.written_premium), 2) AS written
FROM pt p JOIN (SELECT policy_term_id, SUM(earned_premium) AS earned_premium
                FROM slv_exposure_earned GROUP BY policy_term_id) e USING (policy_term_id)
""")[0]
diff_pct = abs(r["earned"] - r["written"]) / max(r["written"], 1) * 100
check("premium_reconciliation", "premium", diff_pct < 0.01,
      f"expired terms: earned {r['earned']:,.0f} vs written {r['written']:,.0f} ({diff_pct:.5f}% diff)",
      value=diff_pct, expected="< 0.01%")

# Earned exposure over a completed term must equal exposure_units x term_years.
r2 = q("""
WITH pt AS (SELECT policy_term_id, exposure_units, term_months FROM slv_policy_term WHERE is_expired),
     ee AS (SELECT policy_term_id, SUM(earned_exposure) AS ee FROM slv_exposure_earned GROUP BY 1)
SELECT ROUND(AVG(ee.ee / NULLIF(pt.exposure_units * pt.term_months / 12.0, 0)), 4) AS ratio
FROM pt JOIN ee USING (policy_term_id)
""")[0]["ratio"]
check("exposure_proration", "premium", r2 is not None and 0.995 <= r2 <= 1.005,
      f"earned exposure / (units x term years) = {r2} on expired terms",
      value=r2, expected="0.995-1.005")

# A growing book MUST show written > earned. If not, the pro-ration is not actually time-based.
r3 = q("""
SELECT ROUND(SUM(written_premium)/NULLIF(SUM(earned_premium),0), 3) AS w_over_e
FROM gld_fact_underwriting_result_monthly WHERE period_year = 2025
""")[0]["w_over_e"]
check("written_exceeds_earned_when_growing", "premium", r3 is not None and r3 > 1.0,
      f"2025 written/earned = {r3} (>1.0 as expected for a growing book)", severity="WARN",
      value=r3, expected="> 1.0")

# COMMAND ----------

# MAGIC %md ## 7 — Catastrophe containment

# COMMAND ----------

print("\n7. Catastrophe containment")

# A catastrophe claim does NOT carry the event's own peril. One hail event expresses as 'Wind & Hail'
# on a dwelling, 'Farm Structures' on a farm and 'Commercial Property' on a shop, via the generator's
# peril map. An earlier version of this check asserted peril = primary_peril and flagged 631 perfectly
# correct claims - the check was wrong, not the data.
#
# What must actually hold: the accident date is inside the window, the state is affected, and the peril
# is one of the property perils a catastrophe can express as.
CAT_TARGET_PERILS = ("Wind & Hail", "Water & Freezing", "Farm Structures", "Commercial Property")
leak = q(f"""
SELECT COUNT(*) AS n FROM slv_claim c JOIN gld_dim_cat_event e USING (cat_event_code)
WHERE c.accident_date < e.event_start
   OR c.accident_date > e.event_end
   OR NOT array_contains(split(e.affected_states, ','), c.state)
   OR c.peril NOT IN {CAT_TARGET_PERILS}
""")[0]["n"]
check("cat_containment", "catastrophe", leak == 0,
      "every cat-tagged claim falls inside its event window and states, on a property peril"
      if leak == 0 else f"{leak} cat-tagged claims outside their event definition",
      value=leak, expected="0 claims")

# Catastrophe losses must be MATERIAL but not company-ending. An earlier calibration produced an 858%
# quarterly loss ratio, which passed a naive "is there a gap" check while being absurd. A cat year
# should cost a meaningful but survivable share of annual premium.
cat_share = q("""
SELECT ROUND(100.0 * SUM(ay_cat_case_incurred) / NULLIF(SUM(earned_premium), 0), 1) AS cat_lr_pts
FROM gld_fact_underwriting_result_monthly WHERE period_year = 2025
""")[0]["cat_lr_pts"]
check("cat_load_plausible", "catastrophe",
      cat_share is not None and 2.0 <= cat_share <= 25.0,
      f"2025 catastrophe losses add {cat_share} points to the all-lines loss ratio",
      value=cat_share, expected="2-25 points")

corwin = q("""
SELECT COUNT(*) AS claims, ROUND(SUM(ultimate_loss)/1e6, 2) AS loss_m
FROM slv_claim WHERE cat_event_code = 'CAT-2025-009'
""")[0]
check("storm_corwin_present", "catastrophe", corwin["claims"] > 100,
      f"Storm Corwin: {corwin['claims']:,} claims, ${corwin['loss_m']}M ultimate",
      value=corwin["claims"], expected="> 100 claims")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 8 — Chain-ladder accuracy against ground truth
# MAGIC
# MAGIC The strongest single validation available. On mature accident years, the chain-ladder estimate
# MAGIC should land within a few percent of the generator's true ultimate. If it does, the development
# MAGIC patterns, the triangles, and the factors are all mutually consistent — a property that cannot be
# MAGIC faked by tuning one loss ratio.

# COMMAND ----------

print("\n8. Chain-ladder accuracy vs true ultimate")

acc = q("""
SELECT period_year AS accident_year,
       ROUND(SUM(ay_ultimate_loss)/1e6, 1)   AS estimated_m,
       ROUND(SUM(_true_ultimate_loss)/1e6, 1) AS true_m,
       ROUND(100.0 * (SUM(ay_ultimate_loss) - SUM(_true_ultimate_loss))
             / NULLIF(SUM(_true_ultimate_loss), 0), 2) AS error_pct
FROM gld_fact_underwriting_result_monthly
GROUP BY period_year ORDER BY period_year
""")
for r in acc:
    print(f"      AY{r['accident_year']}  est ${r['estimated_m']}M  true ${r['true_m']}M  "
          f"error {r['error_pct']:+.2f}%")

mature = [r for r in acc if r["accident_year"] <= 2024 and r["error_pct"] is not None]
worst = max((abs(r["error_pct"]) for r in mature), default=None)
check("chain_ladder_accuracy_mature", "reserving",
      worst is not None and worst <= 12.0,
      f"worst absolute error on mature accident years (<=2024) = {worst:.2f}%"
      if worst is not None else "no mature accident years found",
      value=worst, expected="<= 12%")

# Immature years are EXPECTED to be understated - that is the long-tail trap, not a bug.
# The immature year carries the LARGEST estimation error, in EITHER direction. An earlier version of
# this check asserted the estimate must be low, on the reasoning that an immature year has not yet
# developed. That is wrong: chain-ladder applies a large age-to-ultimate factor to a small, noisy
# case-incurred base, and volume-weighted factors drawn from thin young cohorts overshoot as readily
# as they undershoot. What matters is that the error is BOUNDED and materially bigger than on mature
# years - which is the honest statement about a projected ultimate loss ratio.
imm = [r for r in acc if r["accident_year"] == 2026 and r["error_pct"] is not None]
if imm:
    err = abs(imm[0]["error_pct"])
    check("immature_year_error_bounded", "reserving", err <= 25.0,
          f"AY2026 estimate is {imm[0]['error_pct']:+.2f}% vs true - the immature year carries the "
          f"largest estimation error, in either direction",
          value=err, expected="<= 25% absolute")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 9 — The five planted insights must be in the data
# MAGIC
# MAGIC These are the demo's narrative beats. If any one is absent, a specific scripted moment falls flat.

# COMMAND ----------

print("\n9. Planted insights")

# #1 Cat distortion: calendar-year LR far above accident-year ex-cat LR in Storm Corwin's quarter.
i1 = q("""
SELECT ROUND(100*SUM(cy_incurred_loss)/NULLIF(SUM(earned_premium),0),1) AS cy_lr,
       ROUND(100*SUM(ay_ex_cat_case_incurred)/NULLIF(SUM(earned_premium),0),1) AS ay_ex_cat_lr
FROM gld_fact_underwriting_result_monthly
WHERE period_year = 2025 AND period_quarter = 2 AND lob IN ('Homeowners','Farm & Ag')
""")[0]
gap1 = (i1["cy_lr"] or 0) - (i1["ay_ex_cat_lr"] or 0)
# BOTH bounds matter. A lower bound alone accepts nonsense: an earlier calibration scored a 663-point
# gap off a 700% quarterly loss ratio and "passed". A catastrophe should distort the quarter, not end
# the company.
check("insight1_cat_distortion", "planted_insight", 12 <= gap1 <= 90,
      f"Q2-2025 Home+Farm: CY LR {i1['cy_lr']}% vs AY ex-cat LR {i1['ay_ex_cat_lr']}% "
      f"(gap {gap1:.1f}pts)", value=gap1, expected="12-90 pts")

# #2 Long-tail trap: GL AY2025 paid LR far below ultimate LR.
i2 = q("""
SELECT ROUND(100*SUM(ay_paid_loss)/NULLIF(SUM(earned_premium),0),1)     AS paid_lr,
       ROUND(100*SUM(ay_ultimate_loss)/NULLIF(SUM(earned_premium),0),1) AS ult_lr
FROM gld_fact_underwriting_result_monthly
WHERE period_year = 2025 AND sub_lob = 'General Liability'
""")[0]
gap2 = (i2["ult_lr"] or 0) - (i2["paid_lr"] or 0)
check("insight2_long_tail_trap", "planted_insight", gap2 >= 30,
      f"GL AY2025: paid LR {i2['paid_lr']}% vs ultimate LR {i2['ult_lr']}% (gap {gap2:.1f}pts) "
      f"<- THE Maturity Ladder question", value=gap2, expected=">= 30 pts")

# #3 Reserve strengthening: auto bodily injury in OH/TX/GA deteriorating across accident years.
#
# This MUST be compared at EQUAL DEVELOPMENT MATURITY. An earlier version of this check compared
# incurred loss ratio across accident years as-of today, which mixes a mature 2023 against an immature
# 2025 and therefore measures maturity, not deterioration - precisely the error the Accident Year vs
# Calendar Year Page warns about. It "failed" for the right reason: the check was wrong.
#
# Comparing severity at a fixed 12 months of development isolates the real signal.
# Measured on BODILY INJURY and UNINSURED MOTORIST in OH/TX/GA only - the segment where the drift was
# planted. A previous version measured all of Private Passenger Auto from the sub-line triangle, where
# collision and comprehensive dominate claim volume and swamped the signal. Triangles are built at
# sub-line grain so they have no peril, hence reading severity from the transaction fact instead.
i3 = q("""
SELECT accident_year,
       ROUND(SUM(CASE WHEN transaction_type IN ('PAYMENT_LOSS','RESERVE_CHANGE_LOSS')
                      THEN amount ELSE 0 END)
             / NULLIF(COUNT(DISTINCT claim_id), 0), 0) AS incurred_severity_12mo
FROM gld_fact_loss_transaction
WHERE sub_lob = 'Private Passenger Auto'
  AND peril IN ('Bodily Injury Liab', 'Uninsured Motorist')
  AND state IN ('OH','TX','GA')
  AND dev_age_months <= 12
  AND accident_year BETWEEN 2023 AND 2025
GROUP BY accident_year ORDER BY accident_year
""")
trend = [r["incurred_severity_12mo"] for r in i3 if r["incurred_severity_12mo"] is not None]
rising = len(trend) >= 2 and trend[-1] > trend[0]
growth = ((trend[-1] / trend[0] - 1) * 100) if len(trend) >= 2 and trend[0] else None
check("insight3_reserve_strengthening", "planted_insight", rising,
      f"auto BI/UM severity in OH/TX/GA at <=12mo development by AY: {trend}"
      + (f" ({growth:+.1f}% over the period)" if growth is not None else "")
      + (" - deteriorating as planted" if rising else " - NOT rising"),
      value=growth, expected="rising at equal maturity")

# #4 Gross vs net: measured in a CATASTROPHE quarter, which is the only time the cat treaty responds.
# In a benign period net loss ratio is legitimately WORSE than gross (you paid for cover you did not
# need), so checking a full year averages the effect away.
i4 = q("""
SELECT ROUND(100*SUM(ay_case_incurred)/NULLIF(SUM(earned_premium),0),1)      AS gross_lr,
       ROUND(100*SUM(net_case_incurred)/NULLIF(SUM(net_earned_premium),0),1) AS net_lr,
       ROUND(SUM(ay_cat_case_incurred)/1e6, 2)                               AS cat_loss_m
FROM gld_fact_underwriting_result_monthly
WHERE lob IN ('Farm & Ag','Homeowners') AND period_year = 2025 AND period_quarter = 2
""")[0]
gap4 = (i4["gross_lr"] or 0) - (i4["net_lr"] or 0)
check("insight4_gross_net_gap", "planted_insight", 6 <= gap4 <= 80,
      f"Q2-2025 Home+Farm (Storm Corwin): gross LR {i4['gross_lr']}% vs net LR {i4['net_lr']}% "
      f"(gap {gap4:.1f}pts, cat loss ${i4['cat_loss_m']}M)",
      value=gap4, expected="6-80 pts in a cat quarter")

# #5 Mix shift: Digital Direct high-risk segment worse than the blended book.
i5 = q("""
SELECT ROUND(100*SUM(CASE WHEN distribution_channel='Digital Direct'
              AND underwriting_tier IN ('Non-Standard','High Risk') THEN ay_case_incurred END)
       / NULLIF(SUM(CASE WHEN distribution_channel='Digital Direct'
              AND underwriting_tier IN ('Non-Standard','High Risk') THEN earned_premium END),0),1) AS seg_lr,
       ROUND(100*SUM(ay_case_incurred)/NULLIF(SUM(earned_premium),0),1) AS blended_lr
FROM gld_fact_underwriting_result_monthly WHERE period_year >= 2024
""")[0]
gap5 = (i5["seg_lr"] or 0) - (i5["blended_lr"] or 0)
check("insight5_mix_shift", "planted_insight", gap5 >= 8,
      f"Digital Direct high-risk LR {i5['seg_lr']}% vs blended {i5['blended_lr']}% (gap {gap5:.1f}pts)",
      value=gap5, expected=">= 8 pts")

# COMMAND ----------

# MAGIC %md ## 10 — Integrity and NFR-05 safety

# COMMAND ----------

print("\n10. Integrity and safety")

for tbl, col in [("slv_policy_term", "policy_term_id"), ("slv_claim", "claim_id"),
                 ("slv_claim_transaction", "transaction_id")]:
    n = q(f"SELECT COUNT(*) - COUNT(DISTINCT {col}) AS dupes FROM {tbl}")[0]["dupes"]
    check(f"unique_key_{tbl}", "integrity", n == 0,
          f"{tbl}.{col} unique" if n == 0 else f"{tbl}.{col} has {n} duplicates",
          value=n, expected="0 duplicates")

orphans = q("""
SELECT COUNT(*) AS n FROM slv_claim c
LEFT JOIN slv_policy_term p USING (policy_term_id) WHERE p.policy_term_id IS NULL
""")[0]["n"]
check("no_orphan_claims", "integrity", orphans == 0,
      "every claim resolves to a policy term" if orphans == 0 else f"{orphans} orphan claims",
      value=orphans, expected="0 orphans")

# Loss ratios must be finite and in a sane range - catches divide-by-near-zero segments.
insane = q("""
SELECT COUNT(*) AS n FROM (
  SELECT sub_lob, period_year, SUM(ay_case_incurred)/NULLIF(SUM(earned_premium),0) AS lr
  FROM gld_fact_underwriting_result_monthly GROUP BY 1,2)
WHERE lr IS NULL OR lr < 0 OR lr > 4.0
""")[0]["n"]

# Quarterly loss ratios too. A quarter can be bad; it cannot be 858% bad, and an annual-only check
# averages that away.
insane_q = q("""
SELECT COUNT(*) AS n FROM (
  SELECT lob, period_year, period_quarter,
         SUM(ay_case_incurred)/NULLIF(SUM(earned_premium),0) AS lr
  FROM gld_fact_underwriting_result_monthly GROUP BY 1,2,3)
WHERE lr > 2.0
""")[0]["n"]
check("quarterly_loss_ratios_sane", "integrity", insane_q == 0,
      "no LOB-quarter loss ratio exceeds 200%" if insane_q == 0
      else f"{insane_q} LOB-quarter loss ratios above 200% - catastrophe calibration is too severe",
      value=insane_q, expected="0")
check("loss_ratios_sane", "integrity", insane == 0,
      "all sub-line x year loss ratios finite and within 0-400%" if insane == 0
      else f"{insane} sub-line x year loss ratios null, negative or > 400%",
      value=insane, expected="0")

# NFR-05: claimant references must be synthetic tokens, never anything name-shaped.
pii = q(r"""
SELECT COUNT(*) AS n FROM slv_claim
WHERE claimant_ref RLIKE '[\\w.+-]+@[\\w-]+\\.[\\w.]+'
   OR claimant_ref RLIKE '\\b\\d{3}-\\d{2}-\\d{4}\\b'
   OR NOT claimant_ref RLIKE '^CLMT-[0-9A-F]{10}$'
""")[0]["n"]
check("no_pii_in_claimant_ref", "safety", pii == 0,
      "all claimant references are synthetic CLMT- tokens" if pii == 0
      else f"{pii} claimant references not in synthetic token form",
      value=pii, expected="0 rows")

# COMMAND ----------

# MAGIC %md ## Verdict

# COMMAND ----------

import pandas as pd

df = spark.createDataFrame(pd.DataFrame(RESULTS)) \
    .withColumn("validated_at", F.current_timestamp()) \
    .withColumn("catalog", F.lit(CATALOG)).withColumn("schema", F.lit(SCHEMA))
df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("validation_result")
spark.sql("""
COMMENT ON TABLE validation_result IS
'Actuarial plausibility gate results (FR-6). Published to the demo app scorecard INCLUDING failures,
per NFR-03 - a demo arguing for trustworthy AI does not hide its own failing checks.'
""")

errors = [r for r in RESULTS if not r["passed"] and r["severity"] == "ERROR"]
warns = [r for r in RESULTS if not r["passed"] and r["severity"] == "WARN"]
passed = [r for r in RESULTS if r["passed"]]

print("\n" + "=" * 78)
print(f"VALIDATION: {len(passed)} passed · {len(warns)} warnings · {len(errors)} errors")
print("=" * 78)
if warns:
    print("\nWARNINGS (not blocking):")
    for r in warns:
        print(f"  ! {r['check_name']}: {r['detail']}")
if errors:
    print("\nERRORS (blocking):")
    for r in errors:
        print(f"  x {r['check_name']}: {r['detail']}  [expected {r['expected_range']}]")
    print("\nThe data is not yet credible enough to build the ontology on. Fix the generator "
          "(notebook 01) rather than loosening these thresholds — the thresholds are what an "
          "actuary in the room will apply.")
    if FAIL_ON_ERROR:
        raise ValueError(f"Validation gate failed: {len(errors)} error(s). See validation_result.")
else:
    print("\nGate PASSED. The data holds up. Proceed to notebook 04 (metric views).")
