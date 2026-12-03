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
# MAGIC   <div style="background:#FF3621;color:#fff;font-size:11px;font-weight:600;text-transform:uppercase;letter-spacing:0.08em;padding:4px 12px;border-radius:4px">06 · Close Orchestrator</div>
# MAGIC </div>
# MAGIC
# MAGIC %md
# MAGIC ## Close Workstream Orchestrator
# MAGIC
# MAGIC Real-time tracker for the Q1 2026 financial close. Surfaces SLA breaches,
# MAGIC blockers, and projected close date for CFO visibility.
# MAGIC
# MAGIC **Demo narrative:** Day 6 of a 7-day target close — all workstreams either complete
# MAGIC or on track. Compare to legacy: Day 6 of a 15-day close with 3 open breaks and
# MAGIC no automated visibility.

# COMMAND ----------

# DBTITLE 1,Configuration
from pyspark.sql import functions as F
from pyspark.sql.types import *
from datetime import date, timedelta
import json

dbutils.widgets.text("catalog", "", "Target catalog")
dbutils.widgets.text("schema",  "", "Target schema")
CATALOG     = dbutils.widgets.get("catalog")
SCHEMA      = dbutils.widgets.get("schema")
assert CATALOG, "'catalog' parameter is required"
assert SCHEMA,  "'schema' parameter is required"
FULL_SCHEMA = f"`{CATALOG}`.{SCHEMA}"
CURRENT_DAY  = 6
TARGET_DAYS  = 7
LEGACY_DAYS  = 15
PERIOD       = "2026-03"

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Close Status Dashboard</div>

# COMMAND ----------

close_status = spark.table(f"{FULL_SCHEMA}.close_status")
recon_breaks = spark.table(f"{FULL_SCHEMA}.recon_breaks")

# Enrich with RAG indicator
status_enriched = (
    close_status
    .withColumn("rag",
        F.when(F.col("status") == "COMPLETE",    F.lit("🟢 GREEN"))
         .when(F.col("status") == "IN_PROGRESS", F.lit("🟡 AMBER"))
         .when(F.col("status") == "AT_RISK",      F.lit("🔴 RED"))
         .when(F.col("status") == "NOT_STARTED",  F.lit("⚫ GRAY"))
    )
    .withColumn("sla_variance", F.col("day_actual") - F.col("day_target"))
    .withColumn("sla_flag",
        F.when(F.col("day_actual") > F.col("day_target"), F.lit("⚠️ BEHIND"))
         .when(F.col("status") == "AT_RISK",               F.lit("⚠️ AT RISK"))
         .otherwise(F.lit("✓ ON TRACK"))
    )
)

print("=" * 80)
print(f"  NEXTGEN LIFE — FINANCIAL CLOSE TRACKER  |  Q1 2026  |  Day {CURRENT_DAY} of {TARGET_DAYS}")
print("=" * 80)

rows = status_enriched.orderBy("day_target").collect()
for r in rows:
    blocker_txt = f"\n    ⚡ BLOCKER: {r['blocker']}" if r['blocker'] else ""
    print(f"\n  {r['rag']}  {r['workstream']}")
    print(f"    Status: {r['status']}  |  Day target: {r['day_target']}  |  Day actual: {r['day_actual']}  |  {r['sla_flag']}{blocker_txt}")

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Open Breaks Summary</div>

# COMMAND ----------

open_breaks = recon_breaks.filter(F.col("status") == "OPEN").collect()
auto_resolved = recon_breaks.filter(F.col("status") == "AUTO_RESOLVED").collect()

total_open_amt  = sum(r["amount"] for r in open_breaks)
total_auto_amt  = sum(r["amount"] for r in auto_resolved)

print("\n" + "=" * 80)
print("  RECONCILIATION BREAKS SUMMARY")
print("=" * 80)
print(f"\n  Open breaks:          {len(open_breaks):>3}  (${total_open_amt:>12,.0f})")
print(f"  Auto-resolved by AI:  {len(auto_resolved):>3}  (${total_auto_amt:>12,.0f})")
print()
for r in open_breaks:
    print(f"  ⚠️  {r['break_id']}  |  {r['break_type']:<30}  |  ${r['amount']:>12,.0f}")
    print(f"      {r['root_cause_draft'][:120]}...")
    print()

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Projected Close Date Calculator</div>

# COMMAND ----------

def compute_projected_close(workstreams, current_day, open_break_count):
    """
    Simple heuristic:
    - Base: max(day_actual) across in-progress workstreams
    - Add 1 day per open break requiring human review
    - Cap at TARGET_DAYS if all are green
    """
    max_actual = max(r["day_actual"] for r in workstreams)
    human_breaks = sum(1 for r in open_breaks if r["break_type"] not in ["REINSURANCE_ROUNDING"])
    projected = max_actual + max(0, human_breaks - 1)  # AI handles parallel review
    return min(projected, TARGET_DAYS + 2)

rows_list = close_status.collect()
projected = compute_projected_close(rows_list, CURRENT_DAY, len(open_breaks))

# Compute close date from period end
period_end     = date(2026, 3, 31)
business_days  = 0
close_date     = period_end
while business_days < projected:
    close_date += timedelta(days=1)
    if close_date.weekday() < 5:   # Mon–Fri
        business_days += 1

legacy_close   = period_end
legacy_bd      = 0
while legacy_bd < LEGACY_DAYS:
    legacy_close += timedelta(days=1)
    if legacy_close.weekday() < 5:
        legacy_bd += 1

print("\n" + "=" * 80)
print("  PROJECTED CLOSE DATE")
print("=" * 80)
print(f"\n  Current close day:    Day {CURRENT_DAY} of {TARGET_DAYS} (target)")
print(f"  Projected close day:  Day {projected}")
print(f"  Projected close date: {close_date.strftime('%B %d, %Y')} (business day {projected})")
print(f"\n  Legacy close date:    {legacy_close.strftime('%B %d, %Y')} (business day {LEGACY_DAYS})")
print(f"\n  ✅ Days saved vs. legacy: {LEGACY_DAYS - projected} business days")
print(f"     Equivalent to {(LEGACY_DAYS - projected) * 8} analyst-hours per quarter")
print()

on_track = projected <= TARGET_DAYS
print(f"  Close status: {'✅ ON TRACK TO CLOSE BY DAY ' + str(TARGET_DAYS) if on_track else '⚠️ AT RISK — EXCEEDS TARGET'}")

# COMMAND ----------

# MAGIC %md <div style="background:#1B2133;color:#fff;padding:10px 20px;border-left:4px solid #FF3621;margin:16px 0 8px;font-family:'DM Sans',sans-serif;font-size:15px;font-weight:600;border-radius:0 4px 4px 0">Write Orchestration State to Delta</div>

# COMMAND ----------

from datetime import datetime

orchestration_snapshot = spark.createDataFrame([{
    "period":               PERIOD,
    "snapshot_ts":          datetime.now().isoformat(),
    "current_day":          CURRENT_DAY,
    "target_days":          TARGET_DAYS,
    "legacy_days":          LEGACY_DAYS,
    "projected_close_day":  projected,
    "projected_close_date": str(close_date),
    "on_track":             on_track,
    "open_break_count":     len(open_breaks),
    "open_break_amount":    total_open_amt,
    "auto_resolved_count":  len(auto_resolved),
    "days_saved":           LEGACY_DAYS - projected,
}])

orchestration_snapshot.write.format("delta").mode("overwrite") \
    .saveAsTable(f"{FULL_SCHEMA}.orchestration_snapshot")

print(f"✓ Orchestration snapshot written to {CATALOG}.{SCHEMA}.orchestration_snapshot")
print("\nReady for CFO Genie room and SQL dashboard.")