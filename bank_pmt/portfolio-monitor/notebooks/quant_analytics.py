# Databricks notebook source
# MAGIC %md
# MAGIC # Portfolio Risk Analytics & Stress Testing
# MAGIC
# MAGIC Parameterized quarterly analysis for Ironshore Capital Partners' quant team.
# MAGIC Runs as a scheduled Lakeflow Job after each quarterly data load.
# MAGIC
# MAGIC **Cells:**
# MAGIC 1. Parameters & Setup
# MAGIC 2. Risk Score Overview
# MAGIC 3. Performance Attribution (Pandas on Spark)
# MAGIC 4. Stress Testing — EBITDA Shock Scenario
# MAGIC 5. Risk Concentration Analysis (Plotly)
# MAGIC 6. Quarter-over-Quarter Comparison
# MAGIC 7. Executive Summary — Write Results Table

# COMMAND ----------

# DBTITLE 1,Parameters & Setup
dbutils.widgets.text("quarter", "Q1 2026", "Analysis Quarter")
quarter = dbutils.widgets.get("quarter")

CATALOG = "ironshore_capital_catalog"
PREDICTIONS_TABLE = f"{CATALOG}.ml.credit_risk_predictions"
KPIS_TABLE = f"{CATALOG}.gold.portfolio_kpis_quarterly"
COVENANT_TABLE = f"{CATALOG}.gold.covenant_compliance"
FUND_TABLE = f"{CATALOG}.gold.fund_performance"
COMPANIES_TABLE = f"{CATALOG}.gold.portfolio_companies"
SUMMARY_TABLE = f"{CATALOG}.ml.quant_analytics_summary"

print(f"Analysis quarter: {quarter}")

# COMMAND ----------

# DBTITLE 1,Risk Score Overview
import pyspark.sql.functions as F

predictions_df = spark.table(PREDICTIONS_TABLE).filter(F.col("quarter") == quarter)
display(
    predictions_df
    .select("risk_rank", "company_name", "sector", "current_status",
            "risk_score", "risk_band")
    .orderBy("risk_rank")
)

# COMMAND ----------

# MAGIC %md
# MAGIC ### Performance Attribution
# MAGIC Decomposes portfolio returns into **sector allocation**, **company selection**, and **interaction** effects using a Brinson-Fachler framework adapted for PE.

# COMMAND ----------

# DBTITLE 1,Performance Attribution (Pandas on Spark)
import pyspark.pandas as ps

# Load KPIs as pandas-on-Spark DataFrame
kpis = ps.read_table(KPIS_TABLE)
kpis = kpis[kpis["quarter"] == quarter]

# Cast Spark decimals to float64 for arithmetic
for col in ["ebitda_ltm", "revenue_ltm", "ebitda_margin", "leverage", "revenue_growth_yoy"]:
    kpis[col] = kpis[col].astype("float64")

# Portfolio-level benchmarks
total_ebitda = kpis["ebitda_ltm"].sum()
portfolio_avg_margin = float((kpis["ebitda_ltm"].sum() / kpis["revenue_ltm"].sum()) * 100)

# Sector-level attribution
sector_attr = (
    kpis.groupby("sector")
    .agg(
        sector_revenue=("revenue_ltm", "sum"),
        sector_ebitda=("ebitda_ltm", "sum"),
        company_count=("company_id", "count"),
        avg_leverage=("leverage", "mean"),
        avg_margin=("ebitda_margin", "mean"),
        avg_revenue_growth=("revenue_growth_yoy", "mean"),
    )
)
sector_attr["revenue_weight"] = sector_attr["sector_revenue"] / sector_attr["sector_revenue"].sum()
sector_attr["ebitda_weight"] = sector_attr["sector_ebitda"] / total_ebitda

# Allocation effect: overweight in high-margin sectors helps
sector_attr["allocation_effect"] = (
    (sector_attr["revenue_weight"] - (1.0 / len(sector_attr)))
    * sector_attr["avg_margin"]
)
# Selection effect: picking better companies within a sector
sector_attr["selection_effect"] = (
    sector_attr["revenue_weight"]
    * (sector_attr["avg_margin"] - portfolio_avg_margin)
)
# Interaction
sector_attr["interaction_effect"] = (
    (sector_attr["revenue_weight"] - (1.0 / len(sector_attr)))
    * (sector_attr["avg_margin"] - portfolio_avg_margin)
)

display(sector_attr.reset_index().to_spark())

# COMMAND ----------

# MAGIC %md
# MAGIC ### Stress Testing
# MAGIC Scenario: **EBITDA drops 10% across the portfolio.** Re-derive leverage and coverage ratios, then check which companies would breach covenant thresholds.

# COMMAND ----------

# DBTITLE 1,Stress Testing — EBITDA Shock Scenario
import pandas as pd

# Current KPIs
kpis_pd = (
    spark.table(KPIS_TABLE)
    .filter(F.col("quarter") == quarter)
    .select("company_id", "company_name", "sector",
            "ebitda_ltm", "total_debt", "interest_expense_ltm",
            "total_debt_service", "leverage", "interest_coverage", "dscr")
    .toPandas()
)

# Cast Spark decimals to native floats
for col in ["ebitda_ltm", "total_debt", "interest_expense_ltm", "total_debt_service",
            "leverage", "interest_coverage", "dscr"]:
    kpis_pd[col] = pd.to_numeric(kpis_pd[col], errors="coerce").fillna(0)

# Apply 10% EBITDA shock
SHOCK_PCT = 0.10
kpis_pd["stressed_ebitda"] = kpis_pd["ebitda_ltm"] * (1 - SHOCK_PCT)
kpis_pd["stressed_leverage"] = kpis_pd["total_debt"] / kpis_pd["stressed_ebitda"].replace(0, float("nan"))
kpis_pd["stressed_coverage"] = kpis_pd["stressed_ebitda"] / kpis_pd["interest_expense_ltm"].replace(0, float("nan"))
kpis_pd["stressed_dscr"] = kpis_pd["stressed_ebitda"] / kpis_pd["total_debt_service"].replace(0, float("nan"))

# Get covenant thresholds
covenants_pd = (
    spark.table(COVENANT_TABLE)
    .filter(F.col("quarter") == quarter)
    .select("company_id", "covenant_name", "covenant_type",
            "covenant_direction", "threshold", "tested_value", "compliance_status")
    .toPandas()
)

# Cast covenant numerics
for col in ["threshold", "tested_value"]:
    covenants_pd[col] = pd.to_numeric(covenants_pd[col], errors="coerce")

# Map covenant types to stressed metrics
metric_map = {
    "Total Debt / EBITDA": "stressed_leverage",
    "Net Debt / EBITDA": "stressed_leverage",
    "Interest Coverage": "stressed_coverage",
    "DSCR": "stressed_dscr",
    "Debt Service Coverage": "stressed_dscr",
}

stressed_covenants = covenants_pd.merge(
    kpis_pd[["company_id", "company_name", "stressed_leverage", "stressed_coverage", "stressed_dscr"]],
    on="company_id", how="left"
)

def check_stressed_breach(row):
    metric_col = metric_map.get(row["covenant_type"])
    if metric_col is None or pd.isna(row.get(metric_col)):
        return row["compliance_status"]  # no stressed metric, keep original
    stressed_val = row[metric_col]
    threshold = row["threshold"]
    if row["covenant_direction"] == "max" and stressed_val > threshold:
        return "Breach"
    if row["covenant_direction"] == "min" and stressed_val < threshold:
        return "Breach"
    return "Compliant"

stressed_covenants["stressed_status"] = stressed_covenants.apply(check_stressed_breach, axis=1)
stressed_covenants["status_change"] = (
    (stressed_covenants["compliance_status"] != "Breach")
    & (stressed_covenants["stressed_status"] == "Breach")
)

# New breaches under stress
new_breaches = stressed_covenants[stressed_covenants["status_change"]]
print(f"=== Stress Test: EBITDA -{SHOCK_PCT*100:.0f}% ===")
print(f"Existing breaches: {(covenants_pd['compliance_status'] == 'Breach').sum()}")
print(f"New breaches under stress: {len(new_breaches)}")
print(f"Total breaches after stress: {(stressed_covenants['stressed_status'] == 'Breach').sum()}")

# Company-level stress summary
stress_summary = (
    kpis_pd[["company_id", "company_name", "sector",
             "leverage", "stressed_leverage",
             "interest_coverage", "stressed_coverage",
             "dscr", "stressed_dscr"]]
    .copy()
)
stress_summary["leverage_delta"] = stress_summary["stressed_leverage"] - stress_summary["leverage"]
stress_summary = stress_summary.sort_values("stressed_leverage", ascending=False)

display(spark.createDataFrame(stress_summary))

if not new_breaches.empty:
    print("\n=== NEW Covenant Breaches Under Stress ===")
    display(spark.createDataFrame(
        new_breaches[["company_name_y", "covenant_name", "covenant_type",
                       "threshold", "tested_value", "stressed_status"]]
        .rename(columns={"company_name_y": "company_name"})
    ))

# COMMAND ----------

# MAGIC %md
# MAGIC ### Risk Concentration Analysis
# MAGIC Herfindahl index, EBITDA correlation matrix, and leverage distribution across the portfolio.

# COMMAND ----------

# DBTITLE 1,Risk Concentration Analysis (Plotly)
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import numpy as np

# --- Herfindahl Index (revenue concentration) ---
rev = kpis_pd[["company_name", "sector"]].copy()
rev["revenue"] = pd.to_numeric(kpis_pd["ebitda_ltm"], errors="coerce").fillna(0)
rev["share"] = rev["revenue"] / rev["revenue"].sum()
hhi = (rev["share"] ** 2).sum()
print(f"Portfolio Herfindahl Index (EBITDA): {hhi:.4f}  ({'Concentrated' if hhi > 0.15 else 'Diversified'})")

# Sector treemap
fig_treemap = px.treemap(
    rev, path=["sector", "company_name"], values="revenue",
    title=f"Portfolio EBITDA Concentration — {quarter}",
    color="sector",
)
fig_treemap.update_layout(height=500)
fig_treemap.show()

# --- Leverage distribution ---
fig_leverage = px.histogram(
    kpis_pd, x="leverage", nbins=12,
    title=f"Leverage Distribution (Total Debt / EBITDA) — {quarter}",
    labels={"leverage": "Total Debt / EBITDA"},
    color_discrete_sequence=["#1B3A5C"],
)
fig_leverage.add_vline(x=kpis_pd["leverage"].median(), line_dash="dash",
                       annotation_text=f"Median: {kpis_pd['leverage'].median():.1f}x")
fig_leverage.update_layout(height=400)
fig_leverage.show()

# --- EBITDA trend correlation matrix ---
# Pull trailing 8 quarters of EBITDA for each company
trailing_kpis = (
    spark.table(KPIS_TABLE)
    .select("company_id", "company_name", "quarter", "quarter_end_date", "ebitda_ltm")
    .orderBy("quarter_end_date")
    .toPandas()
)
pivot = trailing_kpis.pivot_table(
    index="quarter", columns="company_name", values="ebitda_ltm"
).apply(pd.to_numeric, errors="coerce")

corr = pivot.corr()
fig_corr = px.imshow(
    corr, text_auto=".2f",
    title=f"EBITDA Trend Correlation Matrix — Trailing Quarters",
    color_continuous_scale="RdBu_r", zmin=-1, zmax=1,
    aspect="auto",
)
fig_corr.update_layout(height=600, width=700)
fig_corr.show()

# COMMAND ----------

# MAGIC %md
# MAGIC ### Quarter-over-Quarter Comparison
# MAGIC Compare current quarter risk scores and KPIs against the prior quarter to highlight movers.

# COMMAND ----------

# DBTITLE 1,Quarter-over-Quarter Comparison

# Derive previous quarter label from current
quarter_parts = quarter.split(" ")
q_num = int(quarter_parts[0][1])
q_year = int(quarter_parts[1])
if q_num == 1:
    prev_quarter = f"Q4 {q_year - 1}"
else:
    prev_quarter = f"Q{q_num - 1} {q_year}"

print(f"Comparing {quarter} vs {prev_quarter}")

# Current and prior predictions
curr = (
    spark.table(PREDICTIONS_TABLE)
    .filter(F.col("quarter") == quarter)
    .select("company_id", "company_name",
            F.col("risk_score").alias("curr_risk_score"),
            F.col("risk_band").alias("curr_risk_band"))
)
prev = (
    spark.table(PREDICTIONS_TABLE)
    .filter(F.col("quarter") == prev_quarter)
    .select("company_id",
            F.col("risk_score").alias("prev_risk_score"),
            F.col("risk_band").alias("prev_risk_band"))
)

qoq = curr.join(prev, on="company_id", how="left")
qoq = qoq.withColumn("risk_score_delta", F.col("curr_risk_score") - F.col("prev_risk_score"))
qoq = qoq.withColumn("band_change",
    F.when(F.col("curr_risk_band") != F.col("prev_risk_band"),
           F.concat(F.col("prev_risk_band"), F.lit(" -> "), F.col("curr_risk_band")))
    .otherwise(F.lit("No change"))
)

display(qoq.orderBy(F.col("risk_score_delta").desc()))

# KPI movers — biggest leverage and margin shifts
curr_kpis = (
    spark.table(KPIS_TABLE).filter(F.col("quarter") == quarter)
    .select("company_id",
            F.col("leverage").alias("curr_leverage"),
            F.col("ebitda_margin").alias("curr_margin"))
)
prev_kpis = (
    spark.table(KPIS_TABLE).filter(F.col("quarter") == prev_quarter)
    .select("company_id",
            F.col("leverage").alias("prev_leverage"),
            F.col("ebitda_margin").alias("prev_margin"))
)

kpi_qoq = (
    curr_kpis.join(prev_kpis, on="company_id", how="left")
    .withColumn("leverage_delta", F.col("curr_leverage") - F.col("prev_leverage"))
    .withColumn("margin_delta_bps", (F.col("curr_margin") - F.col("prev_margin")) * 100)
    .join(curr.select("company_id", "company_name"), on="company_id")
    .orderBy(F.abs(F.col("leverage_delta")).desc())
)

display(kpi_qoq)

# COMMAND ----------

# MAGIC %md
# MAGIC ### Executive Summary
# MAGIC Writes a structured summary to `ml.quant_analytics_summary` for downstream consumption by the Portfolio Monitor Hub App and Lakeflow alerting.

# COMMAND ----------

# DBTITLE 1,Executive Summary — Write Results Table
from datetime import datetime

# Build summary metrics
predictions_pd = predictions_df.toPandas()
n_red = len(predictions_pd[predictions_pd["risk_band"] == "Red"])
n_yellow = len(predictions_pd[predictions_pd["risk_band"] == "Yellow"])
n_green = len(predictions_pd[predictions_pd["risk_band"] == "Green"])
avg_risk = predictions_pd["risk_score"].mean()
max_risk_company = predictions_pd.loc[predictions_pd["risk_score"].idxmax(), "company_name"]
max_risk_score = predictions_pd["risk_score"].max()

# Stress test results
new_breach_count = len(new_breaches) if not new_breaches.empty else 0
new_breach_companies = ", ".join(new_breaches["company_name_y"].tolist()) if not new_breaches.empty else "None"

summary_data = [{
    "quarter": quarter,
    "analysis_date": datetime.now().isoformat(),
    "total_companies": len(predictions_pd),
    "red_count": n_red,
    "yellow_count": n_yellow,
    "green_count": n_green,
    "avg_risk_score": round(float(avg_risk), 4),
    "highest_risk_company": max_risk_company,
    "highest_risk_score": round(float(max_risk_score), 4),
    "hhi_index": round(float(hhi), 4),
    "portfolio_median_leverage": round(float(kpis_pd["leverage"].median()), 2),
    "stress_scenario": f"EBITDA -{SHOCK_PCT*100:.0f}%",
    "stress_new_breaches": new_breach_count,
    "stress_breach_companies": new_breach_companies,
    "prev_quarter": prev_quarter,
    "qoq_band_changes": int(qoq.filter(F.col("band_change") != "No change").count()),
}]

summary_spark = spark.createDataFrame(summary_data)

# Idempotent write via MERGE
summary_spark.createOrReplaceTempView("new_summary")

spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {SUMMARY_TABLE} (
        quarter STRING,
        analysis_date STRING,
        total_companies INT,
        red_count INT,
        yellow_count INT,
        green_count INT,
        avg_risk_score DOUBLE,
        highest_risk_company STRING,
        highest_risk_score DOUBLE,
        hhi_index DOUBLE,
        portfolio_median_leverage DOUBLE,
        stress_scenario STRING,
        stress_new_breaches INT,
        stress_breach_companies STRING,
        prev_quarter STRING,
        qoq_band_changes INT
    )
    COMMENT 'Quant analytics executive summary per quarter'
""")

spark.sql(f"""
    MERGE INTO {SUMMARY_TABLE} AS target
    USING new_summary AS source
    ON target.quarter = source.quarter
    WHEN MATCHED THEN UPDATE SET *
    WHEN NOT MATCHED THEN INSERT *
""")

print(f"Executive summary written to {SUMMARY_TABLE}")
display(spark.table(SUMMARY_TABLE).filter(F.col("quarter") == quarter))
