#!/usr/bin/env python3
"""Ad-hoc verification queries — print actual result rows."""
import os
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

W = WorkspaceClient(profile=os.environ.get("DATABRICKS_CONFIG_PROFILE", "fe-vm-naeem-serverless-demo"))
WID = os.environ.get("WAREHOUSE_ID", "19878da49c41243d")
CATALOG = os.environ.get("TD_CATALOG", "tokenized_deposits_demo")


def q(sql):
    r = W.statement_execution.execute_statement(warehouse_id=WID, statement=sql,
                                                 catalog=CATALOG, wait_timeout="50s")
    import time
    while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(1); r = W.statement_execution.get_statement(r.statement_id)
    if r.status.state != StatementState.SUCCEEDED:
        return [["ERROR", r.status.error.message if r.status.error else "?"]]
    return r.result.data_array or []


checks = {
  "counts": """
    SELECT 'silver.payment_events_unified' t, count(*) n FROM silver.payment_events_unified
    UNION ALL SELECT 'silver.token_transactions_enriched', count(*) FROM silver.token_transactions_enriched
    UNION ALL SELECT 'gold.transaction_360', count(*) FROM gold.transaction_360
    UNION ALL SELECT 'gold.customer_risk_360', count(*) FROM gold.customer_risk_360
    UNION ALL SELECT 'gold.liquidity_positions', count(*) FROM gold.liquidity_positions
    UNION ALL SELECT 'gold.aml_alerts', count(*) FROM gold.aml_alerts
    UNION ALL SELECT 'gold.reconciliation_status', count(*) FROM gold.reconciliation_status
    UNION ALL SELECT 'gold.cross_rail_activity', count(*) FROM gold.cross_rail_activity
    UNION ALL SELECT 'gold.executive_metrics', count(*) FROM gold.executive_metrics
    ORDER BY t""",
  "tx360_by_rail": "SELECT rail, count(*) n, round(sum(amount)/1e6,1) vol_m FROM gold.transaction_360 GROUP BY rail ORDER BY rail",
  "recon_dist": "SELECT reconciliation_status, count(*) n FROM gold.reconciliation_status GROUP BY reconciliation_status ORDER BY n DESC",
  "aml_bands": "SELECT risk_band, count(*) n FROM gold.aml_alerts GROUP BY risk_band ORDER BY n DESC",
  "exec": "SELECT metric_date, tokenized_volume, traditional_volume, active_wallets, aml_alerts, critical_aml_alerts, recon_exceptions, reconciliation_rate FROM gold.executive_metrics ORDER BY metric_date DESC LIMIT 3",
}

for name, sql in checks.items():
    print(f"\n=== {name} ===")
    for row in q(sql):
        print("  " + " | ".join(str(c) for c in row))
