# Databricks notebook source
"""Idempotently reconcile Lakebase CDF inserts into the monitoring disposition contract table."""

dbutils.widgets.text("catalog", "afc_demo", "Target catalog")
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

# The reverse CDF names its Delta table from the Postgres table with no logical prefix, so in single
# mode it lands unprefixed in the demo schema (setup_monitoring_lakebase points the CDF at demo_schema).
source = (f"{catalog}.{_demo_schema}.lb_monitoring_alert_dispositions_history" if _single
          else f"{_fq('gold', 'lb_monitoring_alert_dispositions_history')}")
target = f"{_fq('gold', 'monitoring_alert_dispositions')}"

if not spark.catalog.tableExists(source):
    raise RuntimeError(f"Lakebase CDF source is not available: {source}")

changes = spark.sql(f"""
SELECT monitoring_disposition_id, alert_id, disposition_decision, disposition_rationale,
       policy_id, decided_by, CAST(decided_at AS TIMESTAMP) AS decided_at
FROM {source}
WHERE _pg_change_type = 'insert'
""")
changes.createOrReplaceTempView("monitoring_disposition_cdf_inserts")

invalid = spark.sql("""
SELECT monitoring_disposition_id
FROM monitoring_disposition_cdf_inserts
WHERE monitoring_disposition_id IS NULL OR alert_id IS NULL
   OR disposition_decision NOT IN ('false_positive', 'escalate')
   OR disposition_rationale IS NULL OR policy_id IS NULL OR decided_by IS NULL OR decided_at IS NULL
LIMIT 1
""").collect()
if invalid:
    raise RuntimeError(f"Invalid Lakebase monitoring disposition: {invalid[0].monitoring_disposition_id}")

conflicts = spark.sql(f"""
SELECT s.monitoring_disposition_id
FROM monitoring_disposition_cdf_inserts s
JOIN {target} t ON t.monitoring_disposition_id = s.monitoring_disposition_id
WHERE NOT (t.alert_id <=> s.alert_id
       AND t.disposition_decision <=> s.disposition_decision
       AND t.disposition_rationale <=> s.disposition_rationale
       AND t.policy_id <=> s.policy_id
       AND t.decided_by <=> s.decided_by
       AND t.decided_at <=> s.decided_at)
LIMIT 1
""").collect()
if conflicts:
    raise RuntimeError(f"Conflicting immutable disposition: {conflicts[0].monitoring_disposition_id}")

before = spark.table(target).count()
spark.sql(f"""
MERGE INTO {target} t
USING monitoring_disposition_cdf_inserts s
ON t.monitoring_disposition_id = s.monitoring_disposition_id
WHEN NOT MATCHED THEN INSERT (
  monitoring_disposition_id, alert_id, disposition_decision, disposition_rationale,
  policy_id, decided_by, decided_at
) VALUES (
  s.monitoring_disposition_id, s.alert_id, s.disposition_decision, s.disposition_rationale,
  s.policy_id, s.decided_by, s.decided_at
)
""")
after = spark.table(target).count()
print({"cdf_inserts": changes.count(), "inserted": after - before, "target_rows": after})
