# Databricks notebook source
# MAGIC %md
# MAGIC <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;600;700&display=swap" rel="stylesheet">
# MAGIC <div style="display:flex;align-items:center;justify-content:space-between;background:#1B2133;padding:16px 28px;border-bottom:3px solid #FF3621;border-radius:6px 6px 0 0;font-family:'DM Sans',sans-serif">
# MAGIC   <div style="display:flex;align-items:center;gap:18px">
# MAGIC     <img src="https://www.databricks.com/wp-content/uploads/2021/10/DB_logo_white.png" height="28"/>
# MAGIC     <div style="width:1px;height:28px;background:rgba(255,255,255,0.25)"></div>
# MAGIC     <div>
# MAGIC       <div style="color:#fff;font-size:18px;font-weight:600">NextGen Life Insurance Co.</div>
# MAGIC       <div style="color:#C4C4C4;font-size:13px;font-style:italic">Protecting futures, powered by data</div>
# MAGIC     </div>
# MAGIC   </div>
# MAGIC   <div style="background:#FF3621;color:#fff;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:0.08em;padding:4px 12px;border-radius:4px">02 · DLT Silver Reconciliation</div>
# MAGIC </div>

# MAGIC %md
# MAGIC ## DLT Pipeline — Silver Layer: Reconciliation & Break Detection
# MAGIC
# MAGIC This notebook implements **declarative reconciliation logic** as Delta Live Tables.
# MAGIC Breaks are surfaced automatically — not discovered by an analyst scrolling Excel on Day 9.
# MAGIC
# MAGIC | Silver Table | Logic |
# MAGIC |---|---|
# MAGIC | `silver_reinsurance_recon` | Join ceded claims ↔ bordereaux; flag mismatches |
# MAGIC | `silver_investment_recon` | Compare internal accruals ↔ custodian amounts |
# MAGIC | `silver_gl_actuarial_recon` | GL reserve balance ↔ actuarial BEL+RA+CSM |
# MAGIC | `silver_recon_breaks` | Union all break types with severity + auto-resolve flag |
# MAGIC | `silver_ldti_cohorts` | LDTI cohort classification for CSM roll-forward |

# COMMAND ----------

import dlt
from pyspark.sql import functions as F
from pyspark.sql.types import *

ROUNDING_TOLERANCE = 500.0    # Auto-resolve if break < $500
TIMING_WINDOW_DAYS = 30       # Flag as timing diff if settlement within 30 days

# COMMAND ----------
# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Reinsurance Reconciliation — Ceded Claims vs. Bordereaux</div>

# COMMAND ----------

@dlt.table(
    name    = "silver_reinsurance_recon",
    comment = "Reinsurance ceded claims reconciled against reinsurer bordereaux",
    table_properties = {"quality": "silver", "domain": "reinsurance"},
)
@dlt.expect("consistent_treaty",
            "ceded_treaty_id = brd_treaty_id OR brd_treaty_id IS NULL")
def silver_reinsurance_recon():
    ceded = dlt.read("bronze_reinsurance_ceded_claims").alias("c")
    brd   = dlt.read("bronze_reinsurer_bordereaux").alias("b")

    return (
        ceded.join(brd, F.col("c.claim_id") == F.col("b.claim_id"), "left")
             .select(
                 F.col("c.claim_id"),
                 F.col("c.treaty_id").alias("ceded_treaty_id"),
                 F.col("b.treaty_id").alias("brd_treaty_id"),
                 F.col("c.ceded_amount"),
                 F.col("b.settled_amount"),
                 (F.col("c.ceded_amount") - F.coalesce(F.col("b.settled_amount"), F.lit(0))).alias("variance"),
                 F.col("c.period").alias("ceded_period"),
                 F.col("b.period").alias("brd_period"),
                 F.col("c.loss_date"),
                 F.col("b.settlement_date"),
                 F.col("c.entity"),
             )
             .withColumn("break_flag",
                F.when(F.col("settled_amount").isNull(), F.lit("MISSING_BORDEREAUX"))
                 .when(F.col("ceded_treaty_id") != F.col("brd_treaty_id"), F.lit("TREATY_MISMATCH"))
                 .when(F.col("ceded_period") != F.col("brd_period"), F.lit("TIMING_DIFFERENCE"))
                 .when(F.abs(F.col("variance")) > F.lit(ROUNDING_TOLERANCE), F.lit("AMOUNT_MISMATCH"))
                 .when(F.abs(F.col("variance")) > F.lit(0), F.lit("ROUNDING_DIFFERENCE"))
                 .otherwise(F.lit("CLEAN"))
             )
             .withColumn("auto_resolvable",
                F.when(
                    (F.col("break_flag") == "ROUNDING_DIFFERENCE") &
                    (F.abs(F.col("variance")) < F.lit(ROUNDING_TOLERANCE)),
                    F.lit(True)
                ).otherwise(F.lit(False))
             )
    )


# COMMAND ----------
# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Investment Accrual Reconciliation</div>

# COMMAND ----------

@dlt.table(
    name    = "silver_investment_recon",
    comment = "Internal accrued income vs. custodian-reported amounts",
    table_properties = {"quality": "silver", "domain": "investment"},
)
def silver_investment_recon():
    inv = dlt.read("bronze_investment_accruals")
    return (
        inv.withColumn("variance",
               F.col("accrued_income") - F.col("custodian_amount"))
           .withColumn("break_flag",
               F.when(F.abs(F.col("variance")) > F.lit(ROUNDING_TOLERANCE), F.lit("ACCRUAL_GAP"))
                .when(F.abs(F.col("variance")) > F.lit(0), F.lit("ROUNDING_DIFFERENCE"))
                .otherwise(F.lit("CLEAN"))
           )
           .withColumn("auto_resolvable",
               F.when(
                   (F.col("break_flag") == "ROUNDING_DIFFERENCE") &
                   (F.abs(F.col("variance")) < F.lit(ROUNDING_TOLERANCE)),
                   F.lit(True)
               ).otherwise(F.lit(False))
           )
    )


# COMMAND ----------
# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">GL vs. Actuarial Reserve Reconciliation</div>

# COMMAND ----------

@dlt.table(
    name    = "silver_gl_actuarial_recon",
    comment = "GL reserve balance (account 21000) vs. actuarial total reserve by cohort",
    table_properties = {"quality": "silver", "domain": "actuarial"},
)
def silver_gl_actuarial_recon():
    gl = (
        dlt.read("bronze_gl_entries")
           .filter(F.col("account_code") == "21000")
           .groupBy("period", "entity")
           .agg(F.sum("amount").alias("gl_reserve_balance"))
    )
    act = (
        dlt.read("bronze_actuarial_reserves")
           .groupBy("period", "entity")
           .agg(
               F.sum("total_reserve").alias("actuarial_total_reserve"),
               F.sum("bel").alias("total_bel"),
               F.sum("risk_adj").alias("total_risk_adj"),
               F.sum("csm").alias("total_csm"),
               F.countDistinct("cohort_id").alias("cohort_count"),
           )
    )
    return (
        gl.join(act, ["period","entity"], "full")
          .withColumn("variance",
              F.coalesce(F.abs(F.col("gl_reserve_balance")), F.lit(0)) -
              F.coalesce(F.col("actuarial_total_reserve"), F.lit(0))
          )
          .withColumn("break_flag",
              F.when(F.col("gl_reserve_balance").isNull(), F.lit("MISSING_GL"))
               .when(F.col("actuarial_total_reserve").isNull(), F.lit("MISSING_ACTUARIAL"))
               .when(F.abs(F.col("variance")) > F.lit(ROUNDING_TOLERANCE), F.lit("RESERVE_MISMATCH"))
               .otherwise(F.lit("CLEAN"))
          )
    )


# COMMAND ----------
# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Unified Recon Breaks Table</div>

# COMMAND ----------

@dlt.table(
    name    = "silver_recon_breaks",
    comment = "All reconciliation breaks across domains — auto-resolution flag included",
    table_properties = {"quality": "silver", "domain": "all", "pii": "false"},
)
def silver_recon_breaks():
    # Reinsurance breaks
    rein = (
        dlt.read("silver_reinsurance_recon")
           .filter(F.col("break_flag") != "CLEAN")
           .select(
               F.concat(F.lit("BRK-REIN-"), F.col("claim_id")).alias("break_id"),
               F.col("break_flag").alias("break_type"),
               F.lit("REINSURANCE").alias("domain"),
               F.col("ceded_treaty_id").alias("source_reference"),
               F.col("claim_id").alias("item_reference"),
               F.abs(F.col("variance")).alias("amount"),
               F.col("auto_resolvable"),
               F.col("entity"),
               F.current_timestamp().alias("detected_ts"),
           )
    )
    # Investment breaks
    inv = (
        dlt.read("silver_investment_recon")
           .filter(F.col("break_flag") != "CLEAN")
           .select(
               F.concat(F.lit("BRK-INV-"), F.col("asset_id")).alias("break_id"),
               F.col("break_flag").alias("break_type"),
               F.lit("INVESTMENT").alias("domain"),
               F.col("custodian").alias("source_reference"),
               F.col("asset_id").alias("item_reference"),
               F.abs(F.col("variance")).alias("amount"),
               F.col("auto_resolvable"),
               F.col("entity"),
               F.current_timestamp().alias("detected_ts"),
           )
    )
    # GL/Actuarial breaks
    gl_act = (
        dlt.read("silver_gl_actuarial_recon")
           .filter(F.col("break_flag") != "CLEAN")
           .select(
               F.concat(F.lit("BRK-GL-"), F.col("period")).alias("break_id"),
               F.col("break_flag").alias("break_type"),
               F.lit("GL_ACTUARIAL").alias("domain"),
               F.lit("21000").alias("source_reference"),
               F.col("period").alias("item_reference"),
               F.abs(F.col("variance")).alias("amount"),
               F.lit(False).alias("auto_resolvable"),
               F.col("entity"),
               F.current_timestamp().alias("detected_ts"),
           )
    )
    return rein.union(inv).union(gl_act)


# COMMAND ----------
# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">LDTI Cohort Classification</div>

# COMMAND ----------

@dlt.table(
    name    = "silver_ldti_cohorts",
    comment = "LDTI cohort attributes enriched with measurement model and CSM eligibility",
    table_properties = {"quality": "silver", "domain": "ldti"},
)
def silver_ldti_cohorts():
    reserves = dlt.read("bronze_actuarial_reserves")
    policies = (
        dlt.read("bronze_policy_transactions")
           .groupBy("cohort_id","product_type")
           .agg(
               F.count("policy_id").alias("policy_count"),
               F.sum("premium").alias("total_premium"),
               F.sum("face_amount").alias("total_face_amount"),
               F.min("effective_date").alias("cohort_inception_date"),
           )
    )
    return (
        reserves.join(policies, "cohort_id", "left")
                .withColumn("csm_eligible",
                    F.when(F.col("csm") > F.lit(0), F.lit(True)).otherwise(F.lit(False))
                )
                .withColumn("discount_rate_sensitivity",
                    F.when(F.col("measurement_model") == "VFA",  F.lit("HIGH"))
                     .when(F.col("measurement_model") == "GMM",  F.lit("MEDIUM"))
                     .otherwise(F.lit("LOW"))
                )
    )

# COMMAND ----------
# MAGIC %md
# MAGIC ### Pipeline DAG (Silver)
# MAGIC ```
# MAGIC bronze_reinsurance_ceded_claims ──┐
# MAGIC                                    ├──► silver_reinsurance_recon ──┐
# MAGIC bronze_reinsurer_bordereaux ───────┘                               │
# MAGIC                                                                     ├──► silver_recon_breaks
# MAGIC bronze_investment_accruals ────────────► silver_investment_recon ──┤
# MAGIC                                                                     │
# MAGIC bronze_gl_entries ─────────────────┐                               │
# MAGIC                                    ├──► silver_gl_actuarial_recon ─┘
# MAGIC bronze_actuarial_reserves ─────────┘
# MAGIC
# MAGIC bronze_actuarial_reserves ─────────┐
# MAGIC                                    ├──► silver_ldti_cohorts
# MAGIC bronze_policy_transactions ────────┘
# MAGIC ```
# MAGIC **Next step → `03_dlt_gold_close_metrics` aggregates KPIs for Genie + Dashboard.**
