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
# MAGIC   <div style="background:#FF3621;color:#fff;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:0.08em;padding:4px 12px;border-radius:4px">05 · LDTI CSM Roll-Forward</div>
# MAGIC </div>
# MAGIC
# MAGIC %md
# MAGIC ## LDTI / ASC 944 — CSM Roll-Forward Calculation
# MAGIC
# MAGIC This notebook implements the **Contractual Service Margin (CSM) roll-forward** under
# MAGIC LDTI (ASC 944-40). The calculation runs in parallel across cohorts on Databricks,
# MAGIC delivering preliminary results in **4 hours** vs. the legacy 3-day sequential actuarial run.
# MAGIC
# MAGIC ### CSM Movement Components
# MAGIC | Movement | P&L / OCI | Direction |
# MAGIC |---|---|---|
# MAGIC | Opening CSM | — | Carry-forward |
# MAGIC | New business | P&L | + |
# MAGIC | CSM release (unwinding) | P&L | − |
# MAGIC | Experience adjustments | P&L | ± |
# MAGIC | Assumption changes | P&L | ± |
# MAGIC | FX / OCI adjustments | OCI | ± |
# MAGIC | Closing CSM | — | Result |
# MAGIC
# MAGIC ### Discount Rate Treatment
# MAGIC - **Locked-in rate** → drives P&L CSM unwinding
# MAGIC - **Current rate** → drives OCI adjustments (rate-driven changes bypass P&L)

# COMMAND ----------

# DBTITLE 1,Configuration
from pyspark.sql import functions as F, Window
from pyspark.sql.types import *
import pyspark.sql.functions as F

dbutils.widgets.text("catalog", "", "Target catalog")
dbutils.widgets.text("schema",  "", "Target schema")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA  = dbutils.widgets.get("schema")
assert CATALOG, "'catalog' parameter is required"
assert SCHEMA,  "'schema' parameter is required"
FULL_SCHEMA = f"`{CATALOG}`.{SCHEMA}"
PERIOD  = "2026-03"

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Step 1 — Load Cohort Data from Silver Layer</div>

# COMMAND ----------

# Read LDTI cohorts enriched by DLT silver pipeline
cohorts = spark.table(f"{FULL_SCHEMA}.csm_rollforward").filter(
    F.col("period") == PERIOD
)

print(f"Cohorts loaded: {cohorts.count():,}")
display(cohorts.limit(5))

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Step 2 — CSM Roll-Forward Calculation (Parallel across cohorts)</div>

# COMMAND ----------

def compute_csm_rollforward(df):
    """
    Apply ASC 944-40 CSM roll-forward logic.
    All arithmetic is cohort-level; Spark parallelises across partitions.
    """
    return (
        df
        # ── P&L movements (at locked-in discount rate) ──────────────────
        .withColumn("pl_csm_release",
            # Release = opening CSM × coverage units delivered this period
            # Simplified: use 1/remaining_coverage_periods proxy
            F.col("csm_release")  # pre-computed in synthetic data
        )
        .withColumn("pl_experience_adj",       F.col("experience_adj"))
        .withColumn("pl_assumption_changes",   F.col("assumption_changes"))
        .withColumn("pl_total_movement",
            F.col("pl_csm_release") +
            F.col("pl_experience_adj") +
            F.col("pl_assumption_changes")
        )
        # ── OCI movements (at current discount rate, net of locked-in) ──
        .withColumn("oci_rate_change",
            # OCI = (current_rate - locked_rate) × duration proxy
            (F.col("current_rate") - F.col("locked_in_rate")) *
            F.col("opening_csm") * F.lit(10)  # simplified duration = 10
        )
        .withColumn("oci_fx_other",        F.col("fx_oci"))
        .withColumn("oci_total_movement",
            F.col("oci_rate_change") + F.col("oci_fx_other")
        )
        # ── Closing CSM ──────────────────────────────────────────────────
        .withColumn("closing_csm_calc",
            F.col("opening_csm") +
            F.col("new_business") +
            F.col("pl_total_movement") +
            F.col("oci_total_movement")
        )
        .withColumn("closing_csm_variance",
            F.col("closing_csm_calc") - F.col("closing_csm")
        )
        # ── Effective yield classification ───────────────────────────────
        .withColumn("effective_yield_group",
            F.when(F.col("locked_in_rate") >= 0.05,  F.lit("HIGH_YIELD"))
             .when(F.col("locked_in_rate") >= 0.035, F.lit("MID_YIELD"))
             .otherwise(F.lit("LOW_YIELD"))
        )
    )

csm_detailed = compute_csm_rollforward(cohorts)
csm_detailed.write.format("delta").mode("overwrite") \
    .saveAsTable(f"{FULL_SCHEMA}.csm_rollforward_detailed")

print(f"✓ CSM roll-forward complete: {csm_detailed.count():,} cohorts processed")

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Step 3 — Aggregated Waterfall by Product</div>

# COMMAND ----------

waterfall = (
    csm_detailed
    .groupBy("product_type", "period")
    .agg(
        F.sum("opening_csm").alias("opening_csm"),
        F.sum("new_business").alias("new_business"),
        F.sum("pl_csm_release").alias("csm_release_pl"),
        F.sum("pl_experience_adj").alias("experience_adj_pl"),
        F.sum("pl_assumption_changes").alias("assumption_changes_pl"),
        F.sum("pl_total_movement").alias("total_pl_movement"),
        F.sum("oci_rate_change").alias("oci_rate_change"),
        F.sum("oci_fx_other").alias("oci_fx"),
        F.sum("oci_total_movement").alias("total_oci_movement"),
        F.sum("closing_csm_calc").alias("closing_csm"),
        F.count("cohort_id").alias("cohort_count"),
    )
    .withColumn("net_change",
        F.col("closing_csm") - F.col("opening_csm")
    )
    .withColumn("net_change_pct",
        (F.col("net_change") / F.col("opening_csm") * 100).cast("decimal(8,2)")
    )
    .orderBy("product_type")
)

print("\n=== CSM Roll-Forward Waterfall by Product (Q1 2026) ===\n")
display(waterfall)

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Step 4 — OCI vs. P&L Split Summary</div>

# COMMAND ----------

totals = waterfall.agg(
    F.sum("opening_csm").alias("total_opening"),
    F.sum("new_business").alias("total_new_business"),
    F.sum("total_pl_movement").alias("total_pl"),
    F.sum("total_oci_movement").alias("total_oci"),
    F.sum("closing_csm").alias("total_closing"),
    F.sum("cohort_count").alias("total_cohorts"),
).collect()[0]

print("=" * 60)
print("  NEXTGEN LIFE — CSM ROLL-FORWARD SUMMARY  Q1 2026")
print("=" * 60)
print(f"  Opening CSM:         ${totals['total_opening']:>16,.0f}")
print(f"  + New Business:      ${totals['total_new_business']:>16,.0f}")
print(f"  +/- P&L Movements:   ${totals['total_pl']:>16,.0f}")
print(f"  +/- OCI Movements:   ${totals['total_oci']:>16,.0f}")
print(f"  ─────────────────────────────────────────")
print(f"  Closing CSM:         ${totals['total_closing']:>16,.0f}")
print(f"  Net Change:          ${totals['total_closing']-totals['total_opening']:>16,.0f}")
print(f"  Cohorts processed:   {totals['total_cohorts']:>16,}")
print("=" * 60)
print()
print("  TIMING COMPARISON:")
print(f"  Legacy (sequential AXIS): ~72 hours (3 business days)")
print(f"  Databricks (parallel):    ~4 hours")
print(f"  Time saved per quarter:   ~68 hours")

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Step 5 — Cohorts with Material Assumption Changes (CFO Flag)</div>

# COMMAND ----------

flagged = (
    csm_detailed
    .filter(F.abs(F.col("assumption_changes")) > F.lit(500_000))
    .select(
        "cohort_id","product_type",
        "opening_csm","assumption_changes","closing_csm_calc",
        "locked_in_rate","current_rate","effective_yield_group"
    )
    .orderBy(F.abs(F.col("assumption_changes")).desc())
)

print(f"\nCohorts with material assumption changes (>$500K): {flagged.count()}")
display(flagged.limit(15))