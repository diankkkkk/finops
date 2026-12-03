# Databricks notebook source
"""Create continuous Delta-to-Lakebase projections used by the monitoring UI."""
import re
import time
import uuid

import psycopg
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from databricks.sdk.service.database import SyncedDatabaseTable, SyncedTableSchedulingPolicy, SyncedTableSpec
from databricks.sdk.service.postgres import CdfConfig

dbutils.widgets.text("catalog", "afc_demo", "Source catalog")
dbutils.widgets.text("app_name", "afc-demo-onboarding", "Reader app")
dbutils.widgets.text("lakebase_instance_name", "afc-demo-agent-ledger-db", "Lakebase instance")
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
instance_name = dbutils.widgets.get("lakebase_instance_name")
# The Postgres schema the app reads (monitoring_pg.monitoring_detections / monitoring_pg.alerts).
_SYNCED_SCHEMA = "monitoring_pg"
w = WorkspaceClient()
app_sp = (w.apps.get(name=app_name).service_principal_client_id or "").strip()
if not re.fullmatch(r"[0-9a-f-]{36}", app_sp):
    raise RuntimeError(f"App {app_name} has no valid service principal")


def _synced_uc_name(name):
    """UC name of the synced table. A synced table's Postgres destination mirrors its UC name, so in
    multi mode it is its own UC schema (catalog.monitoring_pg.<name>) and lands at monitoring_pg.<name>;
    in single mode it folds into the one demo schema (catalog.<demo_schema>.pg_<name>) and lands at
    <demo_schema>.pg_<name>, bridged back to monitoring_pg.<name> by the views below."""
    return f"{catalog}.{_demo_schema}.pg_{name}" if _single else f"{catalog}.{_SYNCED_SCHEMA}.{name}"


_single or spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{_SYNCED_SCHEMA}")
tables = [
    ("monitoring_detections", f"{_fq('gold', 'monitoring_detections')}", ["monitoring_detection_id"]),
    ("alerts", f"{_fq('gold', 'alerts')}", ["alert_id"]),
]
pipeline_ids = []
for name, source, primary_keys in tables:
    spark.sql(f"ALTER TABLE {source} SET TBLPROPERTIES ('delta.enableChangeDataFeed'='true')")
    target = _synced_uc_name(name)
    try:
        existing = w.database.get_synced_database_table(name=target)
        pipeline_ids.append(existing.data_synchronization_status.pipeline_id)
        continue
    except NotFound:
        pass
    synced = w.database.create_synced_database_table(SyncedDatabaseTable(
        name=target, database_instance_name=instance_name,
        logical_database_name="databricks_postgres",
        spec=SyncedTableSpec(source_table_full_name=source, primary_key_columns=primary_keys,
                             scheduling_policy=SyncedTableSchedulingPolicy.CONTINUOUS,
                             create_database_objects_if_missing=True),
    ))
    pipeline_ids.append(synced.data_synchronization_status.pipeline_id)

deadline = time.time() + 300
while time.time() < deadline:
    if all((w.pipelines.get(pid).latest_updates and
            w.pipelines.get(pid).latest_updates[0].state.value in ("COMPLETED", "IDLE", "RUNNING"))
           for pid in pipeline_ids):
        break
    time.sleep(10)
else:
    raise RuntimeError("Monitoring Lakebase sync did not become ready")

instance = w.database.get_database_instance(name=instance_name)
cred = w.database.generate_database_credential(request_id=str(uuid.uuid4()), instance_names=[instance_name])
user = w.current_user.me().user_name
with psycopg.connect(host=instance.read_write_dns, dbname="databricks_postgres", user=user,
                     password=cred.token, sslmode="require", autocommit=True) as conn:
    conn.execute("CREATE EXTENSION IF NOT EXISTS databricks_auth")
    if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (app_sp,)).fetchone():
        conn.execute("SELECT databricks_create_role(%s, 'SERVICE_PRINCIPAL')", (app_sp,))
    # The app reads monitoring_pg.monitoring_detections / monitoring_pg.alerts. In single mode the
    # synced tables land at <demo_schema>.pg_<name>, so bridge them back with a schema of auto-updatable
    # security_invoker views — no app query changes. In multi mode the synced tables already ARE
    # monitoring_pg.<name>, so the schema exists and there is nothing to bridge.
    conn.execute(f'CREATE SCHEMA IF NOT EXISTS {_SYNCED_SCHEMA}')
    _phys_schemas = {_SYNCED_SCHEMA}
    for name, _source, _pk in tables:
        _uc = _synced_uc_name(name)
        _phys_schema, _phys_table = _uc.split(".")[-2], _uc.split(".")[-1]
        _phys_schemas.add(_phys_schema)
        if (_phys_schema, _phys_table) != (_SYNCED_SCHEMA, name):
            conn.execute(f'CREATE OR REPLACE VIEW {_SYNCED_SCHEMA}.{name} '
                         f'WITH (security_invoker = true) AS SELECT * FROM {_phys_schema}.{_phys_table}')
    # Read-only for the app: USAGE + SELECT on the view schema and on the physical synced-table schema
    # (they differ only in single mode). Dispositions flow through monitoring_events below, not here.
    for _pg_schema in _phys_schemas:
        conn.execute(f'GRANT USAGE ON SCHEMA {_pg_schema} TO "{app_sp}"')
        conn.execute(f'GRANT SELECT ON ALL TABLES IN SCHEMA {_pg_schema} TO "{app_sp}"')
        conn.execute(f'ALTER DEFAULT PRIVILEGES IN SCHEMA {_pg_schema} GRANT SELECT ON TABLES TO "{app_sp}"')
    conn.execute("CREATE SCHEMA IF NOT EXISTS monitoring_events")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS monitoring_events.monitoring_alert_dispositions (
          monitoring_disposition_id TEXT PRIMARY KEY,
          alert_id TEXT NOT NULL,
          disposition_decision TEXT NOT NULL CHECK (disposition_decision IN ('false_positive','escalate')),
          disposition_rationale TEXT NOT NULL,
          policy_id TEXT NOT NULL,
          decided_by TEXT NOT NULL,
          decided_at TIMESTAMPTZ NOT NULL,
          UNIQUE (alert_id, disposition_decision, disposition_rationale)
        )
    """)
    conn.execute("ALTER TABLE monitoring_events.monitoring_alert_dispositions REPLICA IDENTITY FULL")
    conn.execute(f'GRANT USAGE ON SCHEMA monitoring_events TO "{app_sp}"')
    conn.execute(f'GRANT SELECT, INSERT ON monitoring_events.monitoring_alert_dispositions TO "{app_sp}"')

# The reverse CDF streams Postgres monitoring_events changes back into a Delta table. Its logical
# home is the gold layer; in single mode the gold layer is the demo schema, and the reverse-ETL engine
# names the Delta table from the Postgres table (lb_<pg_table>_history) with no logical prefix, so the
# reconcile job reads it by that physical name in demo_schema.
_cdf_delta_schema = _demo_schema if _single else "gold"
database_parent = f"projects/{instance_name}/branches/production/databases/databricks-postgres"
cdf_name = f"{database_parent}/cdf-configs/monitoring_events"
try:
    cdf = w.postgres.get_cdf_config(cdf_name)
    if (cdf.catalog, cdf.schema, cdf.postgres_schema) != (catalog, _cdf_delta_schema, "monitoring_events"):
        raise RuntimeError(f"Existing Lakebase CDF {cdf_name} targets an unexpected destination")
except NotFound:
    w.postgres.create_cdf_config(
        parent=database_parent,
        cdf_config=CdfConfig(catalog=catalog, schema=_cdf_delta_schema, postgres_schema="monitoring_events"),
        cdf_config_id="monitoring_events",
    ).wait()

print({"schema": _SYNCED_SCHEMA, "pipelines": pipeline_ids, "reader": app_sp,
       "cdf": cdf_name, "cdf_destination": f"{catalog}.{_cdf_delta_schema}"})
