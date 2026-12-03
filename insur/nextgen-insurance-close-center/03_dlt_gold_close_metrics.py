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
# MAGIC   <div style="background:#FF3621;color:#fff;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:0.08em;padding:4px 12px;border-radius:4px">03 · DLT Gold Close Metrics</div>
# MAGIC </div>

# MAGIC %md
# MAGIC ## DLT Pipeline — Gold Layer: Close KPIs
# MAGIC
# MAGIC Aggregated metrics consumed by the **Genie room** and **SQL dashboard**.
# MAGIC All gold tables are append-only snapshots timestamped per pipeline run.
# MAGIC
# MAGIC | Gold Table | Purpose |
# MAGIC |---|---|
# MAGIC | `gold_close_summary` | Top-level close KPIs: day count, break counts, projected close |
# MAGIC | `gold_recon_breaks_by_type` | Break distribution by domain + auto-resolution rate |
# MAGIC | `gold_workstream_health` | Workstream status with RAG indicators |
# MAGIC | `gold_csm_waterfall` | CSM roll-forward aggregated by product for dashboard waterfall |
# MAGIC | `gold_reinsurance_variance_by_treaty` | Treaty-level ceded vs. settled variance |

# COMMAND ----------

import dlt
from pyspark.sql import functions as F

CURRENT_DAY    = 6          # Demo narrative: we are on Day 6 (was Day 15 before Databricks)
TARGET_DAYS    = 7          # New target with Databricks
LEGACY_DAYS    = 15         # Old target without Databricks
PERIOD         = "2026-03"

# COMMAND ----------
# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Gold — Close Summary KPIs</div>

# COMMAND ----------

@dlt.table(
    name    = "gold_close_summary",
    comment = "Top-level financial close KPIs for CFO dashboard and Genie room",
    table_properties = {"quality": "gold", "domain": "close"},
)
def gold_close_summary():
    breaks = dlt.read("silver_recon_breaks")
    return breaks.agg(
        F.count("break_id").alias("total_break_count"),
        F.sum(F.when(F.col("auto_resolvable"), 1).otherwise(0)).alias("auto_resolved_count"),
        F.sum(F.when(~F.col("auto_resolvable"), 1).otherwise(0)).alias("human_review_count"),
        F.sum("amount").alias("total_break_amount"),
        F.sum(F.when(F.col("domain") == "REINSURANCE", F.col("amount"))).alias("reinsurance_break_amount"),
        F.sum(F.when(F.col("domain") == "INVESTMENT",  F.col("amount"))).alias("investment_break_amount"),
        F.sum(F.when(F.col("domain") == "GL_ACTUARIAL",F.col("amount"))).alias("gl_actuarial_break_amount"),
    ).withColumn("current_close_day",      F.lit(CURRENT_DAY)
    ).withColumn("target_close_days",      F.lit(TARGET_DAYS)
    ).withColumn("legacy_close_days",      F.lit(LEGACY_DAYS)
    ).withColumn("days_saved",             F.lit(LEGACY_DAYS - CURRENT_DAY)
    ).withColumn("projected_close_day",
        F.when(F.col("human_review_count") == 0, F.lit(CURRENT_DAY + 1))
         .otherwise(F.lit(CURRENT_DAY + 1))  # conservative: +1 day for remaining reviews
    ).withColumn("on_track",
        F.col("projected_close_day") <= F.lit(TARGET_DAYS)
    ).withColumn("period",                 F.lit(PERIOD)
    ).withColumn("as_of_ts",               F.current_timestamp()
    ).withColumn("ai_resolution_rate_pct",
        (F.col("auto_resolved_count").cast("double") /
         F.col("total_break_count").cast("double") * 100).cast("int")
    )


@dlt.table(
    name    = "gold_recon_breaks_by_type",
    comment = "Recon break count and dollar exposure by type and domain",
    table_properties = {"quality": "gold"},
)
def gold_recon_breaks_by_type():
    return (
        dlt.read("silver_recon_breaks")
           .groupBy("domain","break_type")
           .agg(
               F.count("break_id").alias("break_count"),
               F.sum("amount").alias("total_amount"),
               F.sum(F.when(F.col("auto_resolvable"), F.col("amount")).otherwise(0)).alias("auto_resolved_amount"),
               F.sum(F.when(~F.col("auto_resolvable"), F.col("amount")).otherwise(0)).alias("human_review_amount"),
           )
           .withColumn("resolution_rate_pct",
               (F.col("auto_resolved_amount") / F.col("total_amount") * 100).cast("int")
           )
           .withColumn("period",   F.lit(PERIOD))
           .withColumn("as_of_ts", F.current_timestamp())
    )


# COMMAND ----------
# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Gold — Workstream Health</div>

# COMMAND ----------

@dlt.table(
    name    = "gold_workstream_health",
    comment = "Workstream close status with RAG traffic-light indicators",
    table_properties = {"quality": "gold", "domain": "close_ops"},
)
def gold_workstream_health():
    from pyspark.sql import SparkSession
    spark2 = SparkSession.builder.getOrCreate()
    cs = spark2.read.table("`the-premiums_catalog`.close_demo.close_status")
    return (
        cs.withColumn("rag_status",
            F.when(F.col("status") == "COMPLETE",     F.lit("GREEN"))
             .when(F.col("status") == "IN_PROGRESS",  F.lit("AMBER"))
             .when(F.col("status") == "AT_RISK",       F.lit("RED"))
             .when(F.col("status") == "NOT_STARTED",   F.lit("GRAY"))
             .otherwise(F.lit("UNKNOWN"))
          )
          .withColumn("days_variance", F.col("day_actual") - F.col("day_target"))
          .withColumn("on_track", F.col("days_variance") <= F.lit(0))
          .withColumn("period",   F.lit(PERIOD))
          .withColumn("as_of_ts", F.current_timestamp())
    )


# COMMAND ----------
# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Gold — CSM Waterfall + Reinsurance Variance</div>

# COMMAND ----------

@dlt.table(
    name    = "gold_csm_waterfall",
    comment = "CSM roll-forward aggregated by product type for waterfall chart",
    table_properties = {"quality": "gold", "domain": "ldti"},
)
def gold_csm_waterfall():
    from pyspark.sql import SparkSession
    spark2 = SparkSession.builder.getOrCreate()
    csm = spark2.read.table("`the-premiums_catalog`.close_demo.csm_rollforward")
    return (
        csm.groupBy("product_type","period")
           .agg(
               F.sum("opening_csm").alias("opening_csm"),
               F.sum("new_business").alias("new_business"),
               F.sum("csm_release").alias("csm_release"),
               F.sum("experience_adj").alias("experience_adj"),
               F.sum("assumption_changes").alias("assumption_changes"),
               F.sum("fx_oci").alias("fx_oci"),
               F.sum("closing_csm").alias("closing_csm"),
               F.sum("oci_adjustment").alias("oci_adjustment"),
               F.count("cohort_id").alias("cohort_count"),
           )
           .withColumn("pl_movement",
               F.col("csm_release") + F.col("experience_adj") + F.col("assumption_changes")
           )
           .withColumn("oci_movement", F.col("oci_adjustment") + F.col("fx_oci"))
           .withColumn("as_of_ts", F.current_timestamp())
    )


@dlt.table(
    name    = "gold_reinsurance_variance_by_treaty",
    comment = "Treaty-level reinsurance ceded vs. settled variance for CFO view",
    table_properties = {"quality": "gold", "domain": "reinsurance"},
)
def gold_reinsurance_variance_by_treaty():
    return (
        dlt.read("silver_reinsurance_recon")
           .groupBy("ceded_treaty_id","entity","ceded_period")
           .agg(
               F.count("claim_id").alias("claim_count"),
               F.sum("ceded_amount").alias("total_ceded"),
               F.sum(F.coalesce(F.col("settled_amount"), F.lit(0))).alias("total_settled"),
               F.sum(F.col("variance")).alias("net_variance"),
               F.sum(F.when(F.col("break_flag") != "CLEAN", 1).otherwise(0)).alias("break_count"),
               F.sum(F.when(F.col("break_flag") == "TREATY_MISMATCH", F.abs(F.col("variance"))).otherwise(0)).alias("treaty_mismatch_amt"),
               F.sum(F.when(F.col("break_flag") == "TIMING_DIFFERENCE", F.abs(F.col("variance"))).otherwise(0)).alias("timing_diff_amt"),
           )
           .withColumn("variance_pct",
               (F.abs(F.col("net_variance")) / F.col("total_ceded") * 100).cast("decimal(8,2)")
           )
           .withColumn("period",   F.lit(PERIOD))
           .withColumn("as_of_ts", F.current_timestamp())
    )

# COMMAND ----------
# MAGIC %md
# MAGIC ### Pipeline DAG (Gold)
# MAGIC ```
# MAGIC silver_recon_breaks ─────────────────────────────────► gold_close_summary
# MAGIC                      ────────────────────────────────► gold_recon_breaks_by_type
# MAGIC silver_reinsurance_recon ────────────────────────────► gold_reinsurance_variance_by_treaty
# MAGIC close_status (static) ───────────────────────────────► gold_workstream_health
# MAGIC csm_rollforward (static) ────────────────────────────► gold_csm_waterfall
# MAGIC ```
# MAGIC **All gold tables are now available as trusted assets in the Genie room.**
# MAGIC **Next step → `04_exception_agent` — diagnose BRK-0047 with Mosaic AI.**
