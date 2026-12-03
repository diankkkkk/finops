# Databricks notebook source
# MAGIC %md
# MAGIC # U3 — Silver and gold layers
# MAGIC
# MAGIC **Acme Mutual P&C Genie Ontology demo** · ontology components **O1** (comments) and **O2** (PK/FK)
# MAGIC
# MAGIC ## Two design decisions that carry the demo
# MAGIC
# MAGIC ### 1. Earned exposure is pro-rated, not approximated
# MAGIC
# MAGIC `slv_exposure_earned` is built at **policy-term × month** grain. Every month of every term gets its
# MAGIC own row with premium and exposure apportioned by *actual days of overlap*. This is the single most
# MAGIC important table in the build: it is what makes earned premium, earned car years, earned house years,
# MAGIC and earned payroll correct rather than plausible-looking. A `written_premium / 12` shortcut would
# MAGIC break the loss ratio for every partial term, mid-term cancellation, and 6-month auto policy —
# MAGIC quietly, and in the direction that flatters a growing book.
# MAGIC
# MAGIC ### 2. Ultimate loss is ESTIMATED by chain-ladder, not read from the generator
# MAGIC
# MAGIC The generator knows each claim's true ultimate loss, so exposing it directly would be easy — and
# MAGIC wrong. Real ultimate loss is an *estimate* carrying estimation error, and a demo whose "ultimate
# MAGIC loss ratio" has no estimation error is a demo an actuary stops believing.
# MAGIC
# MAGIC So the gold layer:
# MAGIC 1. builds its own loss triangles from transaction history,
# MAGIC 2. derives volume-weighted age-to-age factors, chains them to age-to-ultimate (**chain-ladder**),
# MAGIC 3. applies them to case-incurred losses to estimate ultimate and back out **IBNR**.
# MAGIC
# MAGIC The generated true ultimate is carried in `gld_fact_underwriting_result_monthly` as
# MAGIC `_true_ultimate_loss` — **never exposed in a metric view** — purely so notebook 03 can report how
# MAGIC close chain-ladder landed. That comparison is not usually available in real life, and it is a
# MAGIC genuinely strong validation claim.
# MAGIC
# MAGIC ## The combined fact, and why it exists
# MAGIC
# MAGIC A loss ratio is a ratio across two different things — premium (earned over time) and losses
# MAGIC (occurring on an accident date, paid on a transaction date). Genie answers far more reliably from a
# MAGIC single fact source than from a join it has to infer, so `gld_fact_underwriting_result_monthly`
# MAGIC **pre-aligns both** on one grain and carries accident-basis and calendar-basis loss columns side by
# MAGIC side. That is what allows `mv_loss_ratio` to expose accident-year and calendar-year measures from
# MAGIC one governed object.
# MAGIC
# MAGIC > Synthetic, illustrative data. Not actuarial work product; the reserve figures carry no opinion.

# COMMAND ----------

dbutils.widgets.text("catalog", "")
dbutils.widgets.text("schema", "")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")

import re

def _q(name: str) -> str:
    """Quote a Unity Catalog identifier only when it needs it (e.g. a hyphen)."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else f"`{name}`"

if not CATALOG or not SCHEMA:
    raise ValueError("The `catalog` and `schema` widgets are required (the bundle variables supply them).")
FQ = f"{_q(CATALOG)}.{_q(SCHEMA)}"
DATA_AS_OF = "2026-08-31"

spark.sql(f"USE CATALOG {_q(CATALOG)}")
spark.sql(f"USE SCHEMA {_q(SCHEMA)}")

from pyspark.sql import functions as F, Window as W
print(f"{FQ} · as-of {DATA_AS_OF}")

# COMMAND ----------

# MAGIC %md ## Silver — policy terms

# COMMAND ----------

# `brz_policy_term.state` is the RISK location; `brz_agency.state` is where the agency sits. They are
# different facts and both are useful, so the agency one is renamed rather than dropped - joining them
# unrenamed raises AMBIGUOUS_REFERENCE on `state`.
agency_for_join = (spark.table("brz_agency")
                   .withColumnRenamed("state", "agency_state")
                   .select("agency_id", "agency_name", "distribution_channel",
                           "agency_tier", "agency_state"))

slv_policy_term = (
    spark.table("brz_policy_term").alias("t")
    .join(agency_for_join, "agency_id", "left")
    .withColumn("term_days", F.datediff("term_expiration_date", "term_effective_date"))
    .withColumn("policy_year", F.year("term_effective_date"))
    .withColumn("is_expired", F.col("term_expiration_date") <= F.to_date(F.lit(DATA_AS_OF)))
    .select(
        "policy_term_id", "policy_id", "lob", "sub_lob",
        F.col("t.state").alias("state"), "agency_id", "agency_name", "agency_state",
        "distribution_channel", "agency_tier", "underwriting_tier", "new_or_renewal",
        "term_effective_date", "term_expiration_date", "term_months", "term_days", "policy_year",
        "exposure_units", "exposure_unit", "coverage_a_limit", "deductible",
        "written_premium", "rate_level_index", "is_expired")
)
slv_policy_term.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("slv_policy_term")
print(f"slv_policy_term {spark.table('slv_policy_term').count():,}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Silver — earned exposure at policy-term × month
# MAGIC
# MAGIC The pro-ration. For each month the term touches, the overlap in days is
# MAGIC `min(month_end, term_end) - max(month_start, term_start)`, and premium and exposure are
# MAGIC apportioned by `overlap_days / term_days`.
# MAGIC
# MAGIC Earned exposure is expressed in **years** of the line's unit, so a 2-vehicle 12-month auto policy
# MAGIC earns 2.0 car years over its term, and a 6-month one earns 1.0.

# COMMAND ----------

slv_exposure_earned = (
    spark.table("slv_policy_term")
    .withColumn("month_start", F.explode(F.sequence(
        F.trunc("term_effective_date", "month"),
        F.trunc(F.date_sub("term_expiration_date", 1), "month"),
        F.expr("INTERVAL 1 MONTH"))))
    .withColumn("month_end", F.add_months("month_start", 1))
    # Half-open interval [start, end) so a term boundary is never double-counted.
    .withColumn("overlap_start", F.greatest("month_start", "term_effective_date"))
    .withColumn("overlap_end", F.least("month_end", "term_expiration_date"))
    .withColumn("overlap_days", F.greatest(F.datediff("overlap_end", "overlap_start"), F.lit(0)))
    .filter(F.col("overlap_days") > 0)
    # Only recognise exposure that has actually elapsed as of the valuation date.
    .withColumn("earned_through", F.least(F.col("overlap_end"), F.to_date(F.lit(DATA_AS_OF))))
    .withColumn("elapsed_days", F.greatest(F.datediff("earned_through", "overlap_start"), F.lit(0)))
    .filter(F.col("elapsed_days") > 0)
    .withColumn("earn_fraction", F.col("elapsed_days") / F.col("term_days"))
    .withColumn("earned_premium", F.round(F.col("written_premium") * F.col("earn_fraction"), 4))
    .withColumn("earned_exposure",
                F.round(F.col("exposure_units") * (F.col("elapsed_days") / F.lit(365.25)), 6))
    .withColumn("earn_year", F.year("month_start"))
    .withColumn("earn_quarter", F.quarter("month_start"))
    .withColumn("earn_month", F.trunc("month_start", "month"))
    .select("policy_term_id", "policy_id", "lob", "sub_lob", "state", "agency_id",
            "distribution_channel", "underwriting_tier", "new_or_renewal", "exposure_unit",
            "earn_month", "earn_quarter", "earn_year", "policy_year",
            "overlap_days", "elapsed_days", "term_days", "earn_fraction",
            "written_premium", "earned_premium", "earned_exposure", "rate_level_index")
)
(slv_exposure_earned.write.mode("overwrite").option("overwriteSchema", "true")
    .partitionBy("earn_year").saveAsTable("slv_exposure_earned"))
print(f"slv_exposure_earned {spark.table('slv_exposure_earned').count():,}")

# Reconciliation: fully expired terms must have earned exactly their written premium (FR-1 criterion).
recon = spark.sql("""
SELECT ROUND(SUM(e.earned_premium), 2) AS earned, ROUND(SUM(DISTINCT_wp), 2) AS written
FROM (SELECT policy_term_id, FIRST(written_premium) AS DISTINCT_wp
      FROM slv_policy_term WHERE is_expired GROUP BY policy_term_id) p
JOIN slv_exposure_earned e USING (policy_term_id)
""").collect()[0]
print(f"expired-term reconciliation — earned {recon['earned']:,.0f} vs written {recon['written']:,.0f} "
      f"(diff {abs(recon['earned'] - recon['written']) / max(recon['written'], 1) * 100:.4f}%)")

# COMMAND ----------

# MAGIC %md ## Silver — claims and transactions

# COMMAND ----------

slv_claim = (
    spark.table("brz_claim")
    .withColumn("accident_year", F.year("accident_date"))
    .withColumn("accident_quarter", F.quarter("accident_date"))
    .withColumn("accident_month", F.trunc("accident_date", "month"))
    .withColumn("report_year", F.year("report_date"))
    .join(spark.table("ref_line_of_business").select("sub_lob", "large_loss_threshold"), "sub_lob", "left")
    .withColumn("is_large_loss", F.col("ultimate_loss") >= F.col("large_loss_threshold"))
    # Claims inherit new-vs-renewal from their policy term. Needed because the combined underwriting
    # fact is segmented on it, and premium and losses must share the same segment grain or the ratio
    # is computed across mismatched populations.
    .join(spark.table("slv_policy_term").select("policy_term_id", "new_or_renewal"),
          "policy_term_id", "left")
    .drop("claim_key")
)
slv_claim.write.mode("overwrite").option("overwriteSchema", "true").partitionBy("lob").saveAsTable("slv_claim")

slv_claim_transaction = (
    spark.table("brz_claim_transaction")
    .withColumn("accident_year", F.year("accident_date"))
    .withColumn("accident_quarter", F.quarter("accident_date"))
    .withColumn("transaction_year", F.year("transaction_date"))
    .withColumn("transaction_quarter", F.quarter("transaction_date"))
    .withColumn("transaction_month", F.trunc("transaction_date", "month"))
    .withColumn("is_paid_loss", F.col("transaction_type") == "PAYMENT_LOSS")
    .withColumn("is_paid_alae", F.col("transaction_type") == "PAYMENT_ALAE")
    .withColumn("is_reserve_change", F.col("transaction_type") == "RESERVE_CHANGE_LOSS")
    .withColumn("is_recovery", F.col("transaction_type").startswith("RECOVERY_"))
    .drop("claim_key")
)
(slv_claim_transaction.write.mode("overwrite").option("overwriteSchema", "true")
    .partitionBy("lob").saveAsTable("slv_claim_transaction"))

print(f"slv_claim {spark.table('slv_claim').count():,} · "
      f"slv_claim_transaction {spark.table('slv_claim_transaction').count():,}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Gold — loss triangles
# MAGIC
# MAGIC Cumulative paid and case-incurred by `sub_lob × accident_year × accident_quarter × development age`.
# MAGIC
# MAGIC Triangles are built at sub-line level rather than sub-line × state: splitting by state makes the
# MAGIC older diagonals too thin to produce stable development factors, which is a real constraint in
# MAGIC reserving and not a shortcut here.

# COMMAND ----------

DEV_AGES = list(range(0, 121, 3))

tx = spark.table("slv_claim_transaction")
acc_cohorts = (tx.select("sub_lob", "tail_class", "accident_year", "accident_quarter").distinct()
                 .withColumn("accident_period_start",
                             F.expr("make_date(accident_year, (accident_quarter-1)*3 + 1, 1)")))

ages = spark.createDataFrame([(a,) for a in DEV_AGES], "dev_age_months int")

# For each cohort and age, sum transactions whose valuation is at or before that age.
tri = (acc_cohorts.crossJoin(F.broadcast(ages))
    .withColumn("valuation_cutoff", F.add_months("accident_period_start", F.col("dev_age_months") + 3))
    # Only triangle cells that have actually matured as of the valuation date.
    .filter(F.col("valuation_cutoff") <= F.date_add(F.to_date(F.lit(DATA_AS_OF)), 1)))

tri_vals = (tri.alias("t")
    .join(tx.alias("x"),
          (F.col("t.sub_lob") == F.col("x.sub_lob"))
          & (F.col("t.accident_year") == F.col("x.accident_year"))
          & (F.col("t.accident_quarter") == F.col("x.accident_quarter"))
          & (F.col("x.transaction_date") < F.col("t.valuation_cutoff")), "left")
    .groupBy("t.sub_lob", "t.tail_class", "t.accident_year", "t.accident_quarter",
             "t.accident_period_start", "t.dev_age_months")
    .agg(
        F.round(F.sum(F.when(F.col("x.transaction_type") == "PAYMENT_LOSS", F.col("x.amount"))
                      .otherwise(0.0)), 2).alias("cum_paid_loss"),
        F.round(F.sum(F.when(F.col("x.transaction_type") == "PAYMENT_ALAE", F.col("x.amount"))
                      .otherwise(0.0)), 2).alias("cum_paid_alae"),
        F.round(F.sum(F.when(F.col("x.transaction_type").isin("PAYMENT_LOSS", "RESERVE_CHANGE_LOSS"),
                             F.col("x.amount")).otherwise(0.0)), 2).alias("cum_case_incurred"),
        F.round(F.sum(F.when(F.col("x.is_recovery"), F.col("x.amount")).otherwise(0.0)), 2)
            .alias("cum_recoveries"))
    .withColumn("cum_case_reserve",
                F.round(F.col("cum_case_incurred") - F.col("cum_paid_loss"), 2))
)
# Materialised to a staging table rather than .cache(): serverless compute rejects PERSIST TABLE, and
# this frame is consumed twice - once to derive development factors, once to apply them.
(tri_vals.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("_stg_loss_triangle"))
tri_vals = spark.table("_stg_loss_triangle")
print(f"triangle cells {tri_vals.count():,}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Gold — chain-ladder development factors
# MAGIC
# MAGIC **Volume-weighted** age-to-age factors: `sum(losses at age n+1) / sum(losses at age n)`, taken
# MAGIC across every cohort mature enough to have both ages. Volume weighting is the standard choice — a
# MAGIC simple average of cohort ratios lets a single small, noisy cohort distort the factor.
# MAGIC
# MAGIC Age-to-ultimate is the running product of the remaining age-to-age factors. Notebook 03 checks
# MAGIC these are ≥ 1.0 and decline monotonically toward 1.0, which is the property that tells an actuary
# MAGIC the development is real.

# COMMAND ----------

w_next = W.partitionBy("sub_lob", "accident_year", "accident_quarter").orderBy("dev_age_months")

pairs = (tri_vals
    .withColumn("next_paid", F.lead("cum_paid_loss").over(w_next))
    .withColumn("next_incurred", F.lead("cum_case_incurred").over(w_next))
    .filter(F.col("next_paid").isNotNull()))

ata = (pairs.groupBy("sub_lob", "tail_class", "dev_age_months")
    .agg(F.sum("cum_paid_loss").alias("p0"), F.sum("next_paid").alias("p1"),
         F.sum("cum_case_incurred").alias("i0"), F.sum("next_incurred").alias("i1"),
         F.count("*").alias("cohorts"))
    # Guard against a near-zero denominator on the youngest ages of a thin line.
    .withColumn("ata_paid", F.when(F.col("p0") > 100, F.col("p1") / F.col("p0")).otherwise(F.lit(None)))
    .withColumn("ata_incurred", F.when(F.col("i0") > 100, F.col("i1") / F.col("i0")).otherwise(F.lit(None)))
)

# Age-to-ultimate = product of all later age-to-age factors. Spark has no product aggregate, so use
# exp(sum(log(.))) over a window running from the current age to the tail.
w_tail = (W.partitionBy("sub_lob").orderBy("dev_age_months")
            .rowsBetween(W.currentRow, W.unboundedFollowing))

ldf = (ata
    .withColumn("_lp", F.log(F.coalesce(F.col("ata_paid"), F.lit(1.0))))
    .withColumn("_li", F.log(F.coalesce(F.col("ata_incurred"), F.lit(1.0))))
    .withColumn("ldf_paid_to_ultimate", F.round(F.exp(F.sum("_lp").over(w_tail)), 5))
    .withColumn("ldf_incurred_to_ultimate", F.round(F.exp(F.sum("_li").over(w_tail)), 5))
    .withColumn("ata_paid", F.round("ata_paid", 5))
    .withColumn("ata_incurred", F.round("ata_incurred", 5))
    .select("sub_lob", "tail_class", "dev_age_months", "cohorts",
            "ata_paid", "ata_incurred", "ldf_paid_to_ultimate", "ldf_incurred_to_ultimate")
)
ldf.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("gld_loss_development_factor")
print(f"gld_loss_development_factor {spark.table('gld_loss_development_factor').count():,}")
display(spark.sql("""
SELECT sub_lob, dev_age_months, ata_incurred, ldf_incurred_to_ultimate
FROM gld_loss_development_factor
WHERE sub_lob IN ('General Liability','Private Passenger Auto') AND dev_age_months <= 36
ORDER BY sub_lob, dev_age_months
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Gold — the loss triangle fact, with estimated ultimate and IBNR
# MAGIC
# MAGIC `ultimate = case_incurred × ldf_incurred_to_ultimate`, then `IBNR = ultimate − case_incurred`.
# MAGIC This is the chain-ladder estimate — the same arithmetic a reserving actuary would do, and it
# MAGIC carries estimation error, as it should.

# COMMAND ----------

gld_tri = (tri_vals.alias("t")
    .join(spark.table("gld_loss_development_factor").alias("f"),
          ["sub_lob", "tail_class", "dev_age_months"], "left")
    .withColumn("ldf_incurred_to_ultimate", F.coalesce(F.col("ldf_incurred_to_ultimate"), F.lit(1.0)))
    .withColumn("ldf_paid_to_ultimate", F.coalesce(F.col("ldf_paid_to_ultimate"), F.lit(1.0)))
    .withColumn("estimated_ultimate_loss",
                F.round(F.col("cum_case_incurred") * F.col("ldf_incurred_to_ultimate"), 2))
    .withColumn("ibnr", F.round(F.greatest(
                F.col("estimated_ultimate_loss") - F.col("cum_case_incurred"), F.lit(0.0)), 2))
    .select("sub_lob", "tail_class", "accident_year", "accident_quarter", "accident_period_start",
            "dev_age_months", "cum_paid_loss", "cum_paid_alae", "cum_case_incurred",
            "cum_case_reserve", "cum_recoveries", "ldf_paid_to_ultimate",
            "ldf_incurred_to_ultimate", "estimated_ultimate_loss", "ibnr")
)
gld_tri.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("gld_fact_loss_triangle")
print(f"gld_fact_loss_triangle {spark.table('gld_fact_loss_triangle').count():,}")

# COMMAND ----------

# MAGIC %md ## Gold — dimensions

# COMMAND ----------

(spark.table("ref_line_of_business")
    .withColumn("is_long_tail", F.col("sub_lob").isin("General Liability", "Workers Compensation"))
    .withColumn("default_loss_ratio_basis",
                F.when(F.col("is_long_tail"), F.lit("ultimate")).otherwise(F.lit("incurred")))
    .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("gld_dim_line_of_business"))

for src, dst in [("ref_state", "gld_dim_state"), ("ref_peril", "gld_dim_peril"),
                 ("ref_cat_event", "gld_dim_cat_event"),
                 ("ref_distribution_channel", "gld_dim_distribution_channel"),
                 ("ref_reinsurance_treaty", "gld_dim_reinsurance_treaty")]:
    (spark.table(src).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(dst))

(spark.table("brz_agency").write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable("gld_dim_agency"))
print("dimensions written")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Gold — premium earned monthly, and the loss transaction fact

# COMMAND ----------

gld_prem = (spark.table("slv_exposure_earned")
    .groupBy("lob", "sub_lob", "state", "distribution_channel", "underwriting_tier",
             "new_or_renewal", "exposure_unit", "earn_month", "earn_quarter", "earn_year", "policy_year")
    .agg(F.round(F.sum("earned_premium"), 2).alias("earned_premium"),
         F.round(F.sum("earned_exposure"), 4).alias("earned_exposure"),
         F.countDistinct("policy_term_id").alias("policy_term_count"),
         F.round(F.avg("rate_level_index"), 5).alias("avg_rate_level_index")))
(gld_prem.write.mode("overwrite").option("overwriteSchema", "true")
    .partitionBy("earn_year").saveAsTable("gld_fact_premium_earned_monthly"))

gld_loss_tx = (spark.table("slv_claim_transaction").alias("x")
    .join(spark.table("slv_claim").select(
        "claim_id", "distribution_channel", "underwriting_tier", "new_or_renewal", "agency_id",
        "claimant_ref", "litigation_flag", "reopened_flag", "is_large_loss", "report_date",
        "is_catastrophe")
        .alias("c"), "claim_id", "left")
    .select("transaction_id", "claim_id", "policy_term_id", "lob", "sub_lob", "state", "peril",
            "tail_class", "distribution_channel", "underwriting_tier", "new_or_renewal",
            "agency_id", "claimant_ref",
            "accident_date", "report_date", "transaction_date", "transaction_month",
            "accident_year", "accident_quarter", "transaction_year", "transaction_quarter",
            "dev_age_months", "cat_event_code", "is_catastrophe", "is_large_loss",
            "litigation_flag", "reopened_flag", "transaction_type", "amount",
            "is_paid_loss", "is_paid_alae", "is_reserve_change", "is_recovery"))
(gld_loss_tx.write.mode("overwrite").option("overwriteSchema", "true")
    .partitionBy("lob").saveAsTable("gld_fact_loss_transaction"))

print(f"gld_fact_premium_earned_monthly {spark.table('gld_fact_premium_earned_monthly').count():,} · "
      f"gld_fact_loss_transaction {spark.table('gld_fact_loss_transaction').count():,}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Gold — the combined underwriting result fact
# MAGIC
# MAGIC One row per segment × month, carrying **premium and losses pre-aligned**, with accident-basis and
# MAGIC calendar-basis loss columns side by side:
# MAGIC
# MAGIC - `ay_*` — losses for accidents occurring in the period, valued as of the valuation date
# MAGIC - `cy_*` — transactions booked in the period, whatever accident year they belong to
# MAGIC
# MAGIC That distinction is exactly what the *Accident Year vs Calendar Year* Page describes, and having
# MAGIC both in one fact is what lets `mv_loss_ratio` expose both bases without a join Genie has to guess.
# MAGIC
# MAGIC Peril is deliberately **absent**: peril is a claim attribute with no premium counterpart, so
# MAGIC including it would leave premium undefined and silently break every ratio. Peril analysis belongs
# MAGIC to `gld_fact_loss_transaction`.

# COMMAND ----------

SEG = ["lob", "sub_lob", "state", "distribution_channel", "underwriting_tier", "new_or_renewal"]

prem = (spark.table("gld_fact_premium_earned_monthly")
    .groupBy(*SEG, F.col("earn_month").alias("period_month"))
    .agg(F.sum("earned_premium").alias("earned_premium"),
         F.sum("earned_exposure").alias("earned_exposure"),
         F.sum("policy_term_count").alias("policy_term_count"),
         F.avg("avg_rate_level_index").alias("avg_rate_level_index")))

wp = (spark.table("slv_policy_term")
    .groupBy(*SEG, F.trunc("term_effective_date", "month").alias("period_month"))
    .agg(F.sum("written_premium").alias("written_premium"),
         F.countDistinct("policy_term_id").alias("policies_written")))

# Accident-basis losses: grouped by the accident month, valued as of now.
# slv_claim already carries large_loss_threshold (joined when it was built), so it must NOT be
# joined again here - a second copy makes the column ambiguous.
clm = spark.table("slv_claim")

paid_by_claim = (spark.table("slv_claim_transaction")
    .groupBy("claim_id")
    .agg(F.sum(F.when(F.col("is_paid_loss"), F.col("amount")).otherwise(0.0)).alias("paid_loss"),
         F.sum(F.when(F.col("is_paid_alae"), F.col("amount")).otherwise(0.0)).alias("paid_alae"),
         F.sum(F.when(F.col("is_paid_loss") | F.col("is_reserve_change"), F.col("amount"))
               .otherwise(0.0)).alias("case_incurred"),
         F.sum(F.when(F.col("is_recovery"), F.col("amount")).otherwise(0.0)).alias("recoveries")))

ay = (clm.join(paid_by_claim, "claim_id", "left")
    .withColumn("period_month", F.col("accident_month"))
    .groupBy(*SEG, "period_month")
    .agg(
        F.sum(F.coalesce("paid_loss", F.lit(0.0))).alias("ay_paid_loss"),
        F.sum(F.coalesce("paid_alae", F.lit(0.0))).alias("ay_paid_alae"),
        F.sum(F.coalesce("case_incurred", F.lit(0.0))).alias("ay_case_incurred"),
        F.sum(F.coalesce("recoveries", F.lit(0.0))).alias("ay_recoveries"),
        F.sum(F.when(F.col("is_catastrophe"), F.coalesce("case_incurred", F.lit(0.0)))
              .otherwise(0.0)).alias("ay_cat_case_incurred"),
        F.sum(F.when(F.col("is_large_loss"), F.coalesce("case_incurred", F.lit(0.0)))
              .otherwise(0.0)).alias("ay_large_case_incurred"),
        F.sum(F.least(F.coalesce("case_incurred", F.lit(0.0)),
                      F.col("large_loss_threshold").cast("double"))).alias("ay_capped_case_incurred"),
        F.count("*").alias("ay_claim_count"),
        F.sum(F.when(F.col("closed_without_payment"), 1).otherwise(0)).alias("ay_cwop_count"),
        F.sum(F.when(F.col("litigation_flag"), 1).otherwise(0)).alias("ay_litigated_count"),
        # True ultimate from the generator. NOT exposed in any metric view - notebook 03 only.
        F.sum("ultimate_loss").alias("_true_ultimate_loss")))

# Calendar-basis losses: grouped by the month the transaction was booked.
cy = (spark.table("gld_fact_loss_transaction")
    .groupBy(*SEG, F.col("transaction_month").alias("period_month"))
    .agg(F.sum(F.when(F.col("is_paid_loss"), F.col("amount")).otherwise(0.0)).alias("cy_paid_loss"),
         F.sum(F.when(F.col("is_paid_alae"), F.col("amount")).otherwise(0.0)).alias("cy_paid_alae"),
         F.sum(F.when(F.col("is_paid_loss") | F.col("is_reserve_change"), F.col("amount"))
               .otherwise(0.0)).alias("cy_incurred_loss"),
         F.sum(F.when(F.col("is_recovery"), F.col("amount")).otherwise(0.0)).alias("cy_recoveries"),
         F.sum(F.when(F.col("is_catastrophe") & (F.col("is_paid_loss") | F.col("is_reserve_change")),
                      F.col("amount")).otherwise(0.0)).alias("cy_cat_incurred_loss")))

# IBNR allocated from the triangle to segments in proportion to case-incurred, since the triangle is
# built at sub-line grain. Allocation, not measurement - stated plainly so nobody reads it as exact.
ibnr_ay = (spark.table("gld_fact_loss_triangle").alias("t")
    .withColumn("rn", F.row_number().over(W.partitionBy("sub_lob", "accident_year", "accident_quarter")
                                            .orderBy(F.col("dev_age_months").desc())))
    .filter(F.col("rn") == 1)
    .groupBy("sub_lob", "accident_year", "accident_quarter")
    .agg(F.sum("ibnr").alias("tri_ibnr"), F.sum("cum_case_incurred").alias("tri_case_incurred")))

result = (prem
    .join(wp, [*SEG, "period_month"], "full_outer")
    .join(ay, [*SEG, "period_month"], "full_outer")
    .join(cy, [*SEG, "period_month"], "full_outer")
    .withColumn("accident_year", F.year("period_month"))
    .withColumn("accident_quarter", F.quarter("period_month"))
    .join(ibnr_ay, ["sub_lob", "accident_year", "accident_quarter"], "left")
    .fillna(0.0)
)
result = (result
    .withColumn("ibnr_share", F.when(F.col("tri_case_incurred") > 0,
                F.col("ay_case_incurred") / F.col("tri_case_incurred")).otherwise(F.lit(0.0)))
    .withColumn("ay_ibnr", F.round(F.col("tri_ibnr") * F.col("ibnr_share"), 2))
    .withColumn("ay_ultimate_loss", F.round(F.col("ay_case_incurred") + F.col("ay_ibnr"), 2))
    .withColumn("ay_ex_cat_case_incurred",
                F.round(F.col("ay_case_incurred") - F.col("ay_cat_case_incurred"), 2))
    .withColumn("ay_excess_case_incurred",
                F.round(F.col("ay_case_incurred") - F.col("ay_capped_case_incurred"), 2))
    .withColumn("period_quarter", F.col("accident_quarter"))
    .withColumn("period_year", F.col("accident_year"))
    .drop("tri_ibnr", "tri_case_incurred", "ibnr_share")
)

# Ceded losses come from TWO programmes, which is what makes gross and net diverge where it matters:
#
#   1. Per-risk excess of loss - responds to a single large claim above the line's large-loss
#      threshold. Rarely triggered.
#   2. Catastrophe excess of loss - responds to accumulated event losses. This is the one that fires
#      in a cat quarter.
#
# Without (2), the model cedes premium every period and recovers almost nothing, so net loss ratio
# comes out consistently HIGHER than gross. That is not wrong - in a benign year you have paid for
# protection you did not need, and net should be worse. But it means the gross-versus-net contrast
# only becomes visible in a catastrophe period, which is exactly the point the
# "Gross vs Net of Reinsurance" Page makes.
#
# CAT_CESSION is the effective share of catastrophe losses recovered, net of the retention. Modelling
# a true per-event attachment needs event-level accumulation; at segment-month grain this is a stated
# simplification, not a reserving calculation.
CAT_CESSION = 0.62
CEDED_PREMIUM_RATE = 0.062   # cost of the combined reinsurance programme, as a share of earned premium

treaty = spark.table("gld_dim_reinsurance_treaty").filter(F.col("treaty_type") == "Per Risk XOL")
result = (result.alias("r")
    .join(treaty.select(F.col("lob_scope").alias("lob"), "cession_pct").alias("t"), "lob", "left")
    .withColumn("ceded_loss_per_risk", F.round(F.col("ay_excess_case_incurred")
                * F.coalesce(F.col("cession_pct"), F.lit(0.0)), 2))
    .withColumn("ceded_loss_catastrophe",
                F.round(F.col("ay_cat_case_incurred") * F.lit(CAT_CESSION), 2))
    .withColumn("ceded_loss",
                F.round(F.col("ceded_loss_per_risk") + F.col("ceded_loss_catastrophe"), 2))
    .withColumn("ceded_premium", F.round(F.col("earned_premium") * F.lit(CEDED_PREMIUM_RATE), 2))
    .withColumn("net_earned_premium", F.round(F.col("earned_premium") - F.col("ceded_premium"), 2))
    .withColumn("net_case_incurred", F.round(F.col("ay_case_incurred") - F.col("ceded_loss"), 2))
    .drop("cession_pct"))

(result.write.mode("overwrite").option("overwriteSchema", "true")
    .partitionBy("period_year").saveAsTable("gld_fact_underwriting_result_monthly"))
print(f"gld_fact_underwriting_result_monthly {spark.table('gld_fact_underwriting_result_monthly').count():,}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## O1 — business comments
# MAGIC
# MAGIC The first rung of the Maturity Ladder. Without these, Genie cannot distinguish `ay_paid_loss` from
# MAGIC `cy_paid_loss` and will pick one — a 50/50 coin flip on the demo's central question.
# MAGIC
# MAGIC Every comment on an ambiguous column states **which basis it is**, because that is the single piece
# MAGIC of context that makes the column safe to use.

# COMMAND ----------

TABLE_COMMENTS = {
 "slv_exposure_earned":
   "Policy-term x month earned exposure. THE pro-ration table: premium and exposure apportioned by "
   "actual days of overlap, so earned premium, car years, house years and payroll are correct rather "
   "than approximated. Only elapsed exposure is recognised. Synthetic demo data.",
 "gld_fact_underwriting_result_monthly":
   "Segment x month underwriting result with premium and losses PRE-ALIGNED. Carries accident-basis "
   "(ay_*) and calendar-basis (cy_*) loss columns side by side so loss ratio can be computed on either "
   "basis from a single fact. Source for mv_loss_ratio and mv_combined_ratio. Peril is intentionally "
   "absent - it has no premium counterpart. Synthetic demo data; not actuarial work product.",
 "gld_fact_loss_triangle":
   "Loss development triangle: cumulative paid and case-incurred by sub-line, accident quarter and "
   "development age, with chain-ladder LDFs, estimated ultimate loss and IBNR. Built at sub-line grain "
   "because sub-line x state diagonals are too thin for stable factors. Illustrative only - carries no "
   "reserve opinion.",
 "gld_loss_development_factor":
   "Volume-weighted chain-ladder development factors by sub-line and development age. ata_* are "
   "age-to-age; ldf_*_to_ultimate are the chained age-to-ultimate factors. Expect values >= 1.0 "
   "declining toward 1.0 with maturity.",
 "gld_fact_loss_transaction":
   "Claim x transaction grain loss fact. Carries BOTH accident_date (when the loss occurred) and "
   "transaction_date (when it was booked), which is what makes accident-year and calendar-year views "
   "both possible. Source for mv_claims_performance.",
 "gld_fact_premium_earned_monthly":
   "Segment x month earned premium and earned exposure, aggregated from slv_exposure_earned. Source "
   "for mv_underwriting_performance.",
 "slv_claim": "One row per claim, with accident and report dates, peril, catastrophe tagging and "
              "large-loss flag. claimant_ref is a synthetic reference, never a real person.",
 "slv_claim_transaction": "Claim financial transactions: loss and ALAE payments, case reserve "
              "movements, and subrogation/salvage recoveries (negative amounts).",
 "slv_policy_term": "One row per coverage term with written premium, exposure units and segment "
              "attributes. Grain is the policy TERM, not the policy.",
}

COLUMN_COMMENTS = {
 "gld_fact_underwriting_result_monthly": {
  "earned_premium": "Earned premium - the ONLY correct loss ratio denominator. Pro-rated as coverage elapses.",
  "written_premium": "Premium recognised in full at bind/renewal. A sales measure. NOT a loss ratio denominator.",
  "earned_exposure": "Earned exposure in the line's natural unit (car years, house years, payroll hundreds). Frequency and pure premium denominator - never policy count.",
  "ay_paid_loss": "ACCIDENT-basis paid loss: cash paid on accidents occurring in this period. Understates immature periods, severely for long-tail lines.",
  "ay_case_incurred": "ACCIDENT-basis case-incurred: paid + case reserves on accidents in this period. Excludes IBNR.",
  "ay_ibnr": "IBNR allocated to this segment from the sub-line triangle in proportion to case-incurred. An ALLOCATION, not a segment-level estimate.",
  "ay_ultimate_loss": "ACCIDENT-basis estimated ultimate: case-incurred + IBNR, via chain-ladder. The only fair basis for long-tail lines. An estimate, not a fact.",
  "ay_cat_case_incurred": "Case-incurred from designated catastrophe events only. Subtract for an ex-cat view.",
  "ay_ex_cat_case_incurred": "Case-incurred EXCLUDING catastrophe events.",
  "ay_capped_case_incurred": "Case-incurred with each claim capped at the line's large-loss threshold.",
  "ay_excess_case_incurred": "The portion of case-incurred above the large-loss threshold.",
  "cy_paid_loss": "CALENDAR-basis paid loss: cash paid in this period on ANY accident year. Do not mix with ay_* columns.",
  "cy_incurred_loss": "CALENDAR-basis incurred: all payments and reserve movements booked in this period, including prior-year development. What hits the P&L.",
  "ceded_loss": "Loss ceded to reinsurers under per-risk excess-of-loss treaties.",
  "net_earned_premium": "Earned premium net of ceded premium. Pair with net_case_incurred for a net loss ratio.",
  "net_case_incurred": "Case-incurred net of reinsurance recoveries.",
  "_true_ultimate_loss": "INTERNAL - the generator's true ultimate loss. Used ONLY by the validation notebook to measure chain-ladder accuracy. Never expose in a metric view or a Genie answer.",
 },
}

for tbl, cmt in TABLE_COMMENTS.items():
    spark.sql(f"COMMENT ON TABLE {tbl} IS '{cmt.replace(chr(39), chr(39)*2)}'")
for tbl, cols in COLUMN_COMMENTS.items():
    for col, cmt in cols.items():
        spark.sql(f"ALTER TABLE {tbl} ALTER COLUMN {col} COMMENT '{cmt.replace(chr(39), chr(39)*2)}'")
print(f"commented {len(TABLE_COMMENTS)} tables, "
      f"{sum(len(c) for c in COLUMN_COMMENTS.values())} columns")

# COMMAND ----------

# MAGIC %md
# MAGIC ## O2 — primary and foreign keys
# MAGIC
# MAGIC The second rung. Without these Genie infers joins, and the characteristic failure is fanning
# MAGIC claims out against policy terms — which **double-counts earned premium** and deflates every loss
# MAGIC ratio. Declared `RELY NOT ENFORCED`, the standard for Delta: the optimiser and Genie use them as
# MAGIC truth, and the pipeline guarantees it.

# COMMAND ----------

PK = {
 "slv_policy_term": "policy_term_id",
 "slv_claim": "claim_id",
 "slv_claim_transaction": "transaction_id",
 "gld_fact_loss_transaction": "transaction_id",
 "gld_dim_line_of_business": "sub_lob",
 "gld_dim_state": "state",
 "gld_dim_agency": "agency_id",
 "gld_dim_cat_event": "cat_event_code",
 "gld_dim_distribution_channel": "distribution_channel",
 "gld_dim_reinsurance_treaty": "treaty_id",
}
FK = [
 ("slv_claim", "policy_term_id", "slv_policy_term", "policy_term_id"),
 ("slv_claim_transaction", "claim_id", "slv_claim", "claim_id"),
 ("gld_fact_loss_transaction", "claim_id", "slv_claim", "claim_id"),
 ("gld_fact_loss_transaction", "sub_lob", "gld_dim_line_of_business", "sub_lob"),
 ("gld_fact_loss_transaction", "state", "gld_dim_state", "state"),
 ("gld_fact_loss_transaction", "agency_id", "gld_dim_agency", "agency_id"),
 ("gld_fact_underwriting_result_monthly", "sub_lob", "gld_dim_line_of_business", "sub_lob"),
 ("gld_fact_underwriting_result_monthly", "state", "gld_dim_state", "state"),
 ("gld_fact_premium_earned_monthly", "sub_lob", "gld_dim_line_of_business", "sub_lob"),
 ("gld_fact_premium_earned_monthly", "state", "gld_dim_state", "state"),
]

for tbl, col in PK.items():
    try:
        spark.sql(f"ALTER TABLE {tbl} ALTER COLUMN {col} SET NOT NULL")
        spark.sql(f"ALTER TABLE {tbl} ADD CONSTRAINT pk_{tbl} PRIMARY KEY ({col}) RELY")
        print(f"  PK {tbl}({col})")
    except Exception as e:
        print(f"  PK {tbl}({col}) skipped: {str(e)[:110]}")

for tbl, col, ptbl, pcol in FK:
    try:
        spark.sql(f"ALTER TABLE {tbl} ADD CONSTRAINT fk_{tbl}_{col} "
                  f"FOREIGN KEY ({col}) REFERENCES {ptbl}({pcol}) NOT ENFORCED RELY")
        print(f"  FK {tbl}({col}) -> {ptbl}({pcol})")
    except Exception as e:
        print(f"  FK {tbl}({col}) skipped: {str(e)[:110]}")

# COMMAND ----------

# MAGIC %md ## Headline check — the demo's central question

# COMMAND ----------

display(spark.sql("""
SELECT sub_lob,
       ROUND(SUM(earned_premium)/1e6, 1)                                  AS ep_m,
       ROUND(100*SUM(ay_paid_loss)     /NULLIF(SUM(earned_premium),0), 1) AS paid_lr,
       ROUND(100*SUM(ay_case_incurred) /NULLIF(SUM(earned_premium),0), 1) AS incurred_lr,
       ROUND(100*SUM(ay_ultimate_loss) /NULLIF(SUM(earned_premium),0), 1) AS ultimate_lr,
       ROUND(100*SUM(net_case_incurred)/NULLIF(SUM(net_earned_premium),0),1) AS net_lr,
       ROUND(100*SUM(ay_ex_cat_case_incurred)/NULLIF(SUM(earned_premium),0),1) AS ex_cat_lr
FROM gld_fact_underwriting_result_monthly
WHERE period_year = 2025
GROUP BY sub_lob ORDER BY sub_lob
"""))
print("General Liability paid_lr vs ultimate_lr is the spread the Maturity Ladder traverses.")
print("Next: notebook 03 — the blocking validation gate.")
