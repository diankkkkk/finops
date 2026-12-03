# Databricks notebook source
# DBTITLE 1,Module docstring
"""
Grant the App's service principal access to the demo data and both Genie agents
(DAB setup-job task). Adapted from the solution-builder reference grant_app_uc.py.

Without these the app's first chart / scan-context query fails with
INSUFFICIENT_PERMISSIONS, and the boot-time Delta → Lakebase sync is skipped.

Granted:
  - USE_CATALOG on the catalog                          (best-effort)
  - USE_SCHEMA + SELECT on the schema (gold_* / silver_* / mv_service / narrative_cache)
                                                        (best-effort)
  - READ_VOLUME on raw_data                             (strict)
  - CAN_RUN on the Delivery and Portfolio Genie agents  (strict)
The catalog/schema grants need MANAGE on them; if the job owner lacks it they
are skipped and logged instead of failing the task. On the fins-demo target the
app SP already has these privileges via `account users` on the catalog.
The volume and Genie spaces are created (and owned) by the job owner, so those
grants must succeed.
(Postgres-plane grants are separate: the grant_app_lakebase task.)

Parameters: catalog, schema, app_name, genie_space_id, genie_space_vp_id
"""

# COMMAND ----------

for k in ("catalog", "schema", "app_name", "genie_space_id", "genie_space_vp_id"):
    dbutils.widgets.text(k, "", k)
catalog, schema, app_name, genie_id, genie_vp_id = (dbutils.widgets.get(k) for k in
    ("catalog", "schema", "app_name", "genie_space_id", "genie_space_vp_id"))
assert all([catalog, schema, app_name, genie_id, genie_vp_id]), "all parameters are required"

# COMMAND ----------

# DBTITLE 1,Apply grants
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
sp = w.apps.get(name=app_name).service_principal_client_id
assert sp, f"App '{app_name}' has no service_principal_client_id"
print(f"App SP: {sp}")

# Catalog/schema grants need MANAGE — best-effort (skip on permission errors).
PERM_MARKERS = ("PERMISSION_DENIED", "INSUFFICIENT_PERMISSIONS", "does not have MANAGE")
for stmt in [
    f"GRANT USE_CATALOG ON CATALOG `{catalog}` TO `{sp}`",
    f"GRANT USE_SCHEMA, SELECT ON SCHEMA `{catalog}`.`{schema}` TO `{sp}`",
]:
    print(f"  {stmt}")
    try:
        spark.sql(stmt)
    except Exception as e:
        if any(m in str(e) for m in PERM_MARKERS):
            print(f"  skipped (no MANAGE): {stmt} — {str(e).splitlines()[0]}")
        else:
            raise

# Volume grant is strict: the job owner creates (and owns) raw_data.
stmt = f"GRANT READ_VOLUME ON VOLUME `{catalog}`.`{schema}`.raw_data TO `{sp}`"
print(f"  {stmt}")
spark.sql(stmt)

for sid in (genie_id, genie_vp_id):
    w.api_client.do("PATCH", f"/api/2.0/permissions/genie/{sid}", body={"access_control_list": [
        {"service_principal_name": sp, "permission_level": "CAN_RUN"}]})
    print(f"  Genie {sid}: CAN_RUN → app SP")
print("grants applied")