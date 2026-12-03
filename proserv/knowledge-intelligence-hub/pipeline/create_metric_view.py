from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
WH = "d9cffc17706c30bc"
FQ = "proserv.knowledge_intelligence_hub.mv_knowledge_health"

yaml = """version: 1.1
source: proserv.knowledge_intelligence_hub.gold_knowledge_health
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
    r = w.statement_execution.execute_statement(warehouse_id=WH, statement=sql, wait_timeout="50s")
    if r.status and r.status.state.value != "SUCCEEDED":
        raise RuntimeError(r.status.error.message if r.status.error else r.status.state)
    return r


run(ddl)
print("metric view created")
r = run(f"SELECT practice, MEASURE(pct_stale) ps FROM {FQ} WHERE confidentiality_tier=2 GROUP BY practice ORDER BY ps DESC")
for row in r.result.data_array:
    print(row)
