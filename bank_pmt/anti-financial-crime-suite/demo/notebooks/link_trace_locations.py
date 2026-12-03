# Databricks notebook source
# MAGIC %md
# MAGIC # Link MLflow UC trace locations (as the deploy identity)
# MAGIC
# MAGIC MLflow 3 links an experiment to its UC trace tables (`<prefix>_otel_spans` / `_otel_logs`) the
# MAGIC first time the location is set — an operation that CREATES those tables as the caller. The
# MAGIC onboarding app runs as its service principal, which holds USE CATALOG / USE SCHEMA but not
# MAGIC CREATE TABLE on a bank-provisioned schema, so at runtime the link fails and tracing degrades to
# MAGIC experiment-only (no UC-backed spans, and a cross-process journey renders as two graphs).
# MAGIC
# MAGIC This notebook performs that link as the DEPLOY identity, which owns the tables it creates. It then
# MAGIC grants the app service principal SELECT + MODIFY on each trace table, so at runtime the app finds
# MAGIC the experiment already bound to its location and only appends spans — no CREATE TABLE needed.
# MAGIC
# MAGIC The experiment names, trace schemas and table prefixes MUST match the app's environment
# MAGIC (resources/onboarding_app.yml). Physical schema/prefix are resolved through the same
# MAGIC `agent_framework.schema` layout the app uses, so single and multi mode both land correctly.
# MAGIC
# MAGIC The job environment provides `mlflow` and the `agent_framework` wheel.

# COMMAND ----------
import os

dbutils.widgets.text("catalog", "", "UC catalog")
dbutils.widgets.text("schema_mode", "multi", "multi | single")
dbutils.widgets.text("demo_schema", "", "single-mode physical schema")
dbutils.widgets.text("warehouse_id", "", "SQL warehouse the trace exporter writes through")
dbutils.widgets.text("app_name", "", "Onboarding app whose service principal reads/writes traces")

catalog = dbutils.widgets.get("catalog").strip()
schema_mode = dbutils.widgets.get("schema_mode").strip() or "multi"
demo_schema = dbutils.widgets.get("demo_schema").strip()
warehouse_id = dbutils.widgets.get("warehouse_id").strip()
app_name = dbutils.widgets.get("app_name").strip()
if not catalog or not warehouse_id or not app_name:
    raise ValueError("catalog, warehouse_id and app_name are required")

os.environ["SCHEMA_MODE"] = schema_mode
os.environ["DEMO_SCHEMA"] = demo_schema
os.environ["CATALOG"] = catalog
os.environ["DATABRICKS_WAREHOUSE_ID"] = warehouse_id
os.environ["MLFLOW_TRACING_SQL_WAREHOUSE_ID"] = warehouse_id
if schema_mode == "single" and not demo_schema:
    raise ValueError("schema_mode=single requires demo_schema")

# COMMAND ----------
from agent_framework.schema import physical_schema, physical_table
from databricks.sdk import WorkspaceClient
import mlflow
from mlflow.entities.trace_location import UnityCatalog

w = WorkspaceClient()
app_sp = (w.apps.get(name=app_name).service_principal_client_id or "").strip()
if not app_sp:
    raise RuntimeError(f"App {app_name} has no service principal")

# (experiment_name, logical trace schema, logical table prefix) — mirror resources/onboarding_app.yml.
# MLflow links an experiment to a UC location only while the experiment is empty, so an experiment that
# has accrued process-local traces cannot be linked and must use a fresh name (the investigation one did).
_experiments = [
    (f"/Shared/afc-demo-onboarding-traces-{catalog}", "audit", "demo_kyc"),
    (f"/Shared/afc-demo-investigation-traces-{catalog}-uc", "investigations_demo", "demo_inv"),
]

from mlflow.tracking._tracking_service.utils import _get_store

for experiment_name, logical_schema, logical_prefix in _experiments:
    phys_schema = physical_schema(logical_schema)
    phys_prefix = physical_table(logical_schema, logical_prefix)
    expected_spans = f"{catalog}.{phys_schema}.{phys_prefix}_otel_spans"
    # Idempotent: if the experiment is already linked to this location, skip the link (re-linking is
    # rejected once the experiment has traces) and only re-apply the grants. Otherwise link it now, which
    # creates the trace tables as this identity (the deploy user, which has CREATE TABLE).
    existing = mlflow.get_experiment_by_name(experiment_name)
    linked_to = None
    if existing is not None:
        loc = getattr(_get_store().get_experiment(existing.experiment_id), "trace_location", None)
        linked_to = getattr(loc, "full_otel_spans_table_name", None) if loc else None
    if linked_to == expected_spans:
        print(f"Already linked {experiment_name} -> {expected_spans}; skipping link, re-granting")
    else:
        mlflow.set_experiment(
            experiment_name=experiment_name,
            trace_location=UnityCatalog(catalog_name=catalog, schema_name=phys_schema, table_prefix=phys_prefix),
        )
        print(f"Linked {experiment_name} -> {catalog}.{phys_schema}.{phys_prefix}_*")

    # Grant the app SP on every trace object MLflow created under this prefix, so at runtime the app
    # appends spans to the existing, already-linked tables without needing CREATE TABLE. MLflow creates
    # MANAGED tables (otel_spans/logs/metrics/annotations — the exporter writes these) plus VIEWS
    # (trace_unified/metadata). MODIFY applies only to the tables; grant SELECT on everything and MODIFY
    # on the writable tables.
    objects = [
        (row["table_name"], row["table_type"])
        for row in spark.sql(
            f"SELECT table_name, table_type FROM system.information_schema.tables "
            f"WHERE table_catalog='{catalog}' AND table_schema='{phys_schema}'"
        ).collect()
        if row["table_name"].startswith(phys_prefix + "_")
    ]
    if not objects:
        raise RuntimeError(
            f"linking {experiment_name} created no {phys_prefix}_* trace tables in {catalog}.{phys_schema} "
            f"— MLflow may create them lazily on first export; a trace must be logged before granting.")
    granted = []
    for name, table_type in objects:
        spark.sql(f"GRANT SELECT ON TABLE {catalog}.{phys_schema}.`{name}` TO `{app_sp}`")
        if table_type in ("MANAGED", "EXTERNAL"):
            spark.sql(f"GRANT MODIFY ON TABLE {catalog}.{phys_schema}.`{name}` TO `{app_sp}`")
        granted.append(f"{name}({table_type})")
    print(f"  granted to {app_sp}: {granted}")

print("Trace locations linked and granted. Restart the app so it binds to the existing locations.")
