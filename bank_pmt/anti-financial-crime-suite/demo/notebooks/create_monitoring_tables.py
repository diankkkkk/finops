# Databricks notebook source
"""Idempotently provision monitoring-owned outputs and runtime grants."""
import re

from databricks.sdk import WorkspaceClient

dbutils.widgets.text("catalog", "afc_demo", "Target catalog")
dbutils.widgets.text("app_name", "afc-demo-onboarding", "App receiving monitoring runtime grants")
catalog = dbutils.widgets.get("catalog")
# --- single-schema physical layout adapter (mirrors agent_framework.schema) -------------------
dbutils.widgets.text("schema_mode", "multi", "multi | single")
dbutils.widgets.text("demo_schema", "", "single-mode physical schema")
_single = (dbutils.widgets.get("schema_mode").strip() or "multi") == "single"
_demo_schema = dbutils.widgets.get("demo_schema").strip()
import os as _os
_os.environ["SCHEMA_MODE"] = dbutils.widgets.get("schema_mode").strip() or "multi"
_os.environ["DEMO_SCHEMA"] = _demo_schema
if _single and not _demo_schema:
    raise ValueError("schema_mode=single requires demo_schema")
_PREFIX = {"silver": "silver_", "gold": "gold_", "reference": "reference_", "audit": "audit_",
           "reporting": "reporting_", "governance": "governance_", "agent_ledger": "agent_ledger_",
           "agent_ledger_pg": "pg_", "investigations_demo": "inv_", "reporting_demo": "rep_"}
def _fq(schema, table):
    """Single-mode-aware fully-qualified name (mirrors agent_framework.schema.fq)."""
    if _single:
        return f"{catalog}.{_demo_schema}.{_PREFIX[schema]}{table}"
    return f"{catalog}.{schema}.{table}"

app_name = dbutils.widgets.get("app_name")

transaction_columns = {r.col_name for r in spark.sql(f"DESCRIBE TABLE {_fq('silver', 'transactions')}").collect()}
if "counterparty_customer_id" not in transaction_columns:
    spark.sql(f"ALTER TABLE {_fq('silver', 'transactions')} ADD COLUMNS (counterparty_customer_id STRING)")

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {_fq('gold', 'monitoring_detections')} (
 monitoring_detection_id STRING NOT NULL,
 alert_id STRING NOT NULL,
 subject_customer_ids ARRAY<STRING> NOT NULL,
 observation_started_at TIMESTAMP NOT NULL,
 observation_ended_at TIMESTAMP NOT NULL,
 feature_snapshot_id STRING NOT NULL,
 model_version STRING NOT NULL,
 peer_group STRING NOT NULL,
 feature_values STRING NOT NULL,
 feature_attributions STRING NOT NULL,
 detected_at TIMESTAMP NOT NULL,
 CONSTRAINT monitoring_detections_pk PRIMARY KEY (monitoring_detection_id) NOT ENFORCED
) USING DELTA TBLPROPERTIES ('delta.columnMapping.mode'='name')
""")
spark.sql(f"""
CREATE TABLE IF NOT EXISTS {_fq('gold', 'monitoring_alert_dispositions')} (
 monitoring_disposition_id STRING NOT NULL,
 alert_id STRING NOT NULL,
 disposition_decision STRING NOT NULL,
 disposition_rationale STRING NOT NULL,
 policy_id STRING NOT NULL,
 decided_by STRING NOT NULL,
 decided_at TIMESTAMP NOT NULL,
 CONSTRAINT monitoring_alert_dispositions_pk PRIMARY KEY (monitoring_disposition_id) NOT ENFORCED
) USING DELTA TBLPROPERTIES ('delta.columnMapping.mode'='name')
""")
try:
    spark.sql(f"ALTER TABLE {_fq('gold', 'monitoring_alert_dispositions')} ADD CONSTRAINT "
              "monitoring_alert_dispositions_decision_check "
              "CHECK (disposition_decision IN ('false_positive','escalate'))")
except Exception as exc:
    error_class = exc.getErrorClass() if hasattr(exc, "getErrorClass") else ""
    if error_class != "DELTA_CONSTRAINT_ALREADY_EXISTS":
        raise
app_sp = (WorkspaceClient().apps.get(name=app_name).service_principal_client_id or "").strip()
if not re.fullmatch(r"[0-9a-f-]{36}", app_sp):
    raise RuntimeError(f"App {app_name} has no valid service principal client ID")
spark.sql(f"REVOKE MODIFY ON TABLE {_fq('gold', 'monitoring_alert_dispositions')} FROM `{app_sp}`")
spark.sql(f"GRANT MODIFY ON TABLE {_fq('gold', 'alerts')} TO `{app_sp}`")
spark.sql(f"GRANT MODIFY ON TABLE {_fq('gold', 'monitoring_detections')} TO `{app_sp}`")
print(f"Provisioned monitoring-owned tables and restored app grants for {app_name}")
