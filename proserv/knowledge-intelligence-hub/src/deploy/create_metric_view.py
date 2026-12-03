# Databricks notebook source
# MAGIC %md
# MAGIC # Create the knowledge-health metric view
# MAGIC Defines `mv_knowledge_health` over `gold_knowledge_health` — the canonical KPI
# MAGIC layer the leadership dashboard and the Genie space both read. Idempotent
# MAGIC (`CREATE OR REPLACE`). Runs after the pipeline has built the gold tables.

# COMMAND ----------

dbutils.widgets.text("catalog", "proserv", "Catalog")
dbutils.widgets.text("schema", "knowledge_intelligence_hub", "Schema")
dbutils.widgets.text("warehouse_id", "", "Warehouse ID")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
warehouse_id = dbutils.widgets.get("warehouse_id")

# COMMAND ----------

from databricks.sdk import WorkspaceClient

w = WorkspaceClient()

if not warehouse_id:
    for wh in w.warehouses.list():
        warehouse_id = wh.id
        break

FQ = f"{catalog}.{schema}.mv_knowledge_health"
SRC = f"{catalog}.{schema}.gold_knowledge_health"

yaml = f"""version: 1.1
source: {SRC}
comment: "Meridian Firm Knowledge leadership KPI layer (MEASURE module)"
dimensions:
  - name: snapshot_date
    expr: snapshot_date
  - name: practice
    expr: practice
  - name: confidentiality_tier
    expr: confidentiality_tier
measures:
  - name: total_assets
    expr: SUM(total_assets)
  - name: cleared_assets
    expr: SUM(cleared_assets)
  - name: stale_assets
    expr: SUM(stale_assets)
  - name: tier_2_3_assets
    expr: SUM(tier_2_3_assets)
  - name: sanitized_count
    expr: SUM(sanitized_count)
  - name: total_reuse
    expr: SUM(total_reuse)
  - name: search_events
    expr: SUM(search_events)
  - name: search_success
    expr: SUM(search_success)
  - name: entitlement_blocks
    expr: SUM(entitlement_blocks)
  - name: pct_stale
    expr: SUM(stale_assets) / NULLIF(SUM(total_assets), 0)
  - name: reuse_rate
    expr: SUM(total_reuse) / NULLIF(SUM(total_assets), 0)
  - name: search_success_rate
    expr: SUM(search_success) / NULLIF(SUM(search_events), 0)
  - name: entitlement_block_rate
    expr: SUM(entitlement_blocks) / NULLIF(SUM(search_events), 0)
"""

ddl = f"CREATE OR REPLACE VIEW {FQ}\nWITH METRICS\nLANGUAGE YAML\nAS $$\n{yaml}$$"


def run(sql):
    r = w.statement_execution.execute_statement(warehouse_id=warehouse_id, statement=sql, wait_timeout="50s")
    if r.status and r.status.state.value != "SUCCEEDED":
        raise RuntimeError(r.status.error.message if r.status.error else r.status.state)
    return r


run(ddl)
print(f"Metric view created: {FQ}")
