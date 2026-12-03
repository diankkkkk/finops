# Databricks notebook source
# DBTITLE 1,Header
# MAGIC %md
# MAGIC # NextGen Life — Environment Setup
# MAGIC Idempotent. Safe to re-run. Steps:
# MAGIC 1. Create catalog + schema
# MAGIC 2. Create views mirroring `source_catalog` (or skip if empty)
# MAGIC 3. Grant the app SP data permissions (UC + warehouse)
# MAGIC 4. Grant the app SP resource access (pipeline, jobs, dashboard, Genie) and sync env vars to the running app

# COMMAND ----------

# DBTITLE 1,Parameters
# Core parameters
dbutils.widgets.text("catalog",        "",  "Target catalog")
dbutils.widgets.text("schema",         "",  "Target schema")
dbutils.widgets.text("warehouse_id",   "",  "SQL Warehouse ID")
dbutils.widgets.text("source_catalog", "",  "Source catalog for views (blank = skip)")
dbutils.widgets.text("app_name",       "",  "App name (for SP lookup)")
dbutils.widgets.text("workspace_host", "",  "Workspace URL (no trailing slash)")

# Resource IDs (passed from bundle deploy via ${resources.*})
dbutils.widgets.text("pipeline_id",       "", "SDP Pipeline ID")
dbutils.widgets.text("job_orchestrator",  "", "Close Orchestrator Job ID")
dbutils.widgets.text("job_synth_data",    "", "Synthetic Data Job ID")
dbutils.widgets.text("job_exception",     "", "Exception Agent Job ID (if separate)")
dbutils.widgets.text("job_ldti",          "", "LDTI Job ID (if separate)")
dbutils.widgets.text("dashboard_id",      "", "AI/BI Dashboard ID")
dbutils.widgets.text("genie_space_id",    "", "Genie Space ID")

CATALOG        = dbutils.widgets.get("catalog")
SCHEMA         = dbutils.widgets.get("schema")
WAREHOUSE_ID   = dbutils.widgets.get("warehouse_id")
SOURCE_CATALOG = dbutils.widgets.get("source_catalog").strip()
APP_NAME       = dbutils.widgets.get("app_name")
WORKSPACE_HOST = dbutils.widgets.get("workspace_host").strip()

PIPELINE_ID      = dbutils.widgets.get("pipeline_id").strip()
JOB_ORCHESTRATOR = dbutils.widgets.get("job_orchestrator").strip()
JOB_SYNTH_DATA   = dbutils.widgets.get("job_synth_data").strip()
JOB_EXCEPTION    = dbutils.widgets.get("job_exception").strip()
JOB_LDTI         = dbutils.widgets.get("job_ldti").strip()
DASHBOARD_ID     = dbutils.widgets.get("dashboard_id").strip()
GENIE_SPACE_ID   = dbutils.widgets.get("genie_space_id").strip()

print(f"catalog={CATALOG}  schema={SCHEMA}  source_catalog={SOURCE_CATALOG or '(standalone)'}  app={APP_NAME}")
print(f"pipeline={PIPELINE_ID or '(none)'}  orchestrator_job={JOB_ORCHESTRATOR or '(none)'}")

# COMMAND ----------

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState
from databricks.sdk.service.sql import WarehouseAccessControlRequest, WarehousePermissionLevel

w = WorkspaceClient()

def run_sql(stmt: str, label: str = "") -> bool:
    resp = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID, statement=stmt, wait_timeout="30s"
    )
    ok = resp.status.state == StatementState.SUCCEEDED
    icon = "\u2713" if ok else "\u2717"
    print(f"  {icon} {label or stmt[:80]}" + (f" \u2192 {resp.status.error}" if not ok else ""))
    return ok

# COMMAND ----------

# DBTITLE 1,Step 1 — Create catalog & schema
print("\n=== Step 1: Catalog & Schema ===")
run_sql(f"CREATE CATALOG IF NOT EXISTS `{CATALOG}`",          f"CREATE CATALOG {CATALOG}")
run_sql(f"CREATE SCHEMA  IF NOT EXISTS `{CATALOG}`.{SCHEMA}", f"CREATE SCHEMA  {CATALOG}.{SCHEMA}")

# COMMAND ----------

# DBTITLE 1,Step 2 — Mirror views from source catalog
print("\n=== Step 2: Views ===")
if SOURCE_CATALOG:
    print(f"Mirroring {SOURCE_CATALOG}.{SCHEMA} → {CATALOG}.{SCHEMA}")
    tables = list(w.tables.list(catalog_name=SOURCE_CATALOG, schema_name=SCHEMA))
    if not tables:
        print(f"  ! No tables found in {SOURCE_CATALOG}.{SCHEMA} — check source_catalog param.")
    for t in tables:
        run_sql(
            f"CREATE OR REPLACE VIEW `{CATALOG}`.{SCHEMA}.{t.name} "
            f"AS SELECT * FROM `{SOURCE_CATALOG}`.{SCHEMA}.{t.name}",
            f"VIEW {t.name}"
        )
else:
    print("  source_catalog is empty — skipping views.")
    print("  Deploy the SDP pipeline targeting this catalog to populate tables.")

# COMMAND ----------

# DBTITLE 1,Step 3 — App SP data grants (UC + warehouse)
print("\n=== Step 3: SP Permissions ===")
try:
    app  = w.apps.get(APP_NAME)
    sp   = app.service_principal_client_id
    print(f"App SP client_id: {sp}")

    for stmt, label in [
        (f"GRANT USE CATALOG ON CATALOG `{CATALOG}` TO `{sp}`",           "USE CATALOG"),
        (f"GRANT USE SCHEMA  ON SCHEMA  `{CATALOG}`.{SCHEMA} TO `{sp}`",  "USE SCHEMA"),
        (f"GRANT SELECT      ON SCHEMA  `{CATALOG}`.{SCHEMA} TO `{sp}`",  "SELECT on schema"),
    ]:
        run_sql(stmt, label)

    w.warehouses.update_permissions(
        warehouse_id=WAREHOUSE_ID,
        access_control_list=[
            WarehouseAccessControlRequest(
                service_principal_name=sp,
                permission_level=WarehousePermissionLevel.CAN_USE,
            )
        ],
    )
    print(f"  \u2713 CAN_USE on warehouse {WAREHOUSE_ID}")

except Exception as e:
    print(f"  ! Could not auto-grant SP permissions: {e}")
    print(f"  Run these manually after deploying the app:")
    print(f"    GRANT USE CATALOG ON CATALOG `{CATALOG}` TO `<sp_client_id>`;")
    print(f"    GRANT USE SCHEMA  ON SCHEMA  `{CATALOG}`.{SCHEMA} TO `<sp_client_id>`;")
    print(f"    GRANT SELECT      ON SCHEMA  `{CATALOG}`.{SCHEMA} TO `<sp_client_id>`;")

print("  (continued in Step 4 for resource-level grants)")

# COMMAND ----------

# DBTITLE 1,Step 4 — Grant SP access to resources + sync app env vars
from databricks.sdk.service.iam import ObjectPermissions, AccessControlRequest, PermissionLevel

print("\n=== Step 4: Resource permissions & app env sync ===")

try:
    app = w.apps.get(APP_NAME)
    sp_name = app.service_principal_name
    sp_id = app.service_principal_id
    print(f"  App SP: {sp_name} (id={sp_id})")
except Exception as e:
    print(f"  ! App '{APP_NAME}' not found — skipping resource grants: {e}")
    sp_name = None

# ── 4a. Grant SP permissions on pipeline, jobs, dashboard ────────────────────
if sp_name:
    # Pipeline: CAN_VIEW so the app can poll status
    if PIPELINE_ID:
        try:
            w.permissions.update(
                request_object_type="pipelines",
                request_object_id=PIPELINE_ID,
                access_control_list=[
                    AccessControlRequest(
                        service_principal_name=sp_name,
                        permission_level=PermissionLevel.CAN_VIEW,
                    )
                ],
            )
            print(f"  \u2713 CAN_VIEW on pipeline {PIPELINE_ID}")
        except Exception as e:
            print(f"  \u2717 Pipeline grant failed: {e}")

    # Jobs: CAN_VIEW so the app can show run status
    for job_label, job_id in [("orchestrator", JOB_ORCHESTRATOR), ("synth_data", JOB_SYNTH_DATA),
                               ("exception", JOB_EXCEPTION), ("ldti", JOB_LDTI)]:
        if not job_id:
            continue
        try:
            w.permissions.update(
                request_object_type="jobs",
                request_object_id=job_id,
                access_control_list=[
                    AccessControlRequest(
                        service_principal_name=sp_name,
                        permission_level=PermissionLevel.CAN_VIEW,
                    )
                ],
            )
            print(f"  \u2713 CAN_VIEW on job {job_label} ({job_id})")
        except Exception as e:
            print(f"  \u2717 Job {job_label} grant failed: {e}")

    # Dashboard: CAN_READ
    if DASHBOARD_ID:
        try:
            w.permissions.update(
                request_object_type="dashboards",
                request_object_id=DASHBOARD_ID,
                access_control_list=[
                    AccessControlRequest(
                        service_principal_name=sp_name,
                        permission_level=PermissionLevel.CAN_READ,
                    )
                ],
            )
            print(f"  \u2713 CAN_READ on dashboard {DASHBOARD_ID}")
        except Exception as e:
            print(f"  \u2717 Dashboard grant failed: {e}")

    # Genie space: CAN_VIEW
    if GENIE_SPACE_ID:
        try:
            w.permissions.update(
                request_object_type="genieSpaces",
                request_object_id=GENIE_SPACE_ID,
                access_control_list=[
                    AccessControlRequest(
                        service_principal_name=sp_name,
                        permission_level=PermissionLevel.CAN_VIEW,
                    )
                ],
            )
            print(f"  \u2713 CAN_VIEW on Genie space {GENIE_SPACE_ID}")
        except Exception as e:
            print(f"  \u2717 Genie space grant failed: {e}")

print()

# COMMAND ----------

# DBTITLE 1,Step 4b — Sync env vars to the running app
# ── 4b. Push resource IDs into the app's environment ─────────────────────────
# This ensures app.py picks up the correct IDs at next restart, regardless of
# what's in app.yaml (which can't interpolate bundle variables).

from databricks.sdk.service.apps import AppEnvironment, EnvVariable

env_updates = {
    "DATABRICKS_HOST":            WORKSPACE_HOST,
    "DATABRICKS_WAREHOUSE_ID":    WAREHOUSE_ID,
    "DATABRICKS_CATALOG":         CATALOG,
    "DATABRICKS_SCHEMA":          SCHEMA,
    "DATABRICKS_PIPELINE_ID":     PIPELINE_ID,
    "DATABRICKS_JOB_ORCHESTRATOR":JOB_ORCHESTRATOR,
    "DATABRICKS_JOB_SYNTH_DATA":  JOB_SYNTH_DATA,
    "DATABRICKS_JOB_EXCEPTION":   JOB_EXCEPTION,
    "DATABRICKS_JOB_LDTI":        JOB_LDTI,
    "DATABRICKS_DASHBOARD_ID":    DASHBOARD_ID,
    "DATABRICKS_GENIE_SPACE_ID":  GENIE_SPACE_ID,
}

# Filter out empty values (resource not yet deployed)
env_vars = [EnvVariable(name=k, value=v) for k, v in env_updates.items() if v]

if env_vars and APP_NAME:
    try:
        w.apps.update(
            name=APP_NAME,
            env=[{"name": ev.name, "value": ev.value} for ev in env_vars],
        )
        print(f"\n  \u2713 Pushed {len(env_vars)} env vars to app '{APP_NAME}':")
        for ev in env_vars:
            print(f"      {ev.name} = {ev.value[:40]}{'...' if len(ev.value) > 40 else ''}")
        print("\n  Note: app will pick up new values on next deploy/restart.")
    except Exception as e:
        # Fallback: print the vars so user can set them manually
        print(f"\n  ! Could not update app env vars: {e}")
        print("  Set these manually in the App config UI or via CLI:")
        for ev in env_vars:
            print(f"    {ev.name}={ev.value}")
else:
    print("  No env vars to push (app not deployed or all resource IDs empty).")

print("\n=== Setup complete ===")