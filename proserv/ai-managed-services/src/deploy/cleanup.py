# Databricks notebook source
"""
Pre-destroy cleanup (job `sdi_cleanup`) — removes what the setup job created
OUTSIDE the bundle's own state, so `bundle destroy` leaves no orphans:

  - trash the Genie agents whose tables all live in the bundle schema
    (created by deploy_genie)
  - delete the app's MLflow agent-traces experiment
  - revoke the app SP's USE_CATALOG grant (grant_app_uc)

Everything else (app, jobs, pipeline + tables, volume, schema, Lakebase
project incl. its roles/databases) is removed by `bundle destroy`.
Idempotent: tolerates "already gone". Run:  databricks bundle run sdi_cleanup

Parameters: catalog, schema, app_name
"""

# COMMAND ----------

import json
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound, ResourceDoesNotExist

GONE = (NotFound, ResourceDoesNotExist)
for k in ("catalog", "schema", "app_name"):
    dbutils.widgets.text(k, "", k)
CATALOG, SCHEMA, APP = (dbutils.widgets.get(k) for k in ("catalog", "schema", "app_name"))
assert all([CATALOG, SCHEMA, APP]), "catalog, schema and app_name are required"
w = WorkspaceClient()

# COMMAND ----------

prefix = f"{CATALOG}.{SCHEMA}."
token = None
while True:
    resp = w.genie.list_spaces(page_size=200, page_token=token)
    for sp in resp.spaces or []:
        try:
            got = w.api_client.do("GET", f"/api/2.0/genie/spaces/{sp.space_id}",
                                  query={"include_serialized_space": "true"})
        except GONE:
            continue
        ser = json.loads(got.get("serialized_space") or "{}")
        ids = [t["identifier"] for t in ser.get("data_sources", {}).get("tables", [])]
        if ids and all(i.startswith(prefix) for i in ids):
            w.genie.trash_space(space_id=sp.space_id)
            print(f"trashed Genie agent '{sp.title}' ({sp.space_id})")
    token = getattr(resp, "next_page_token", None)
    if not token:
        break

# COMMAND ----------

exp_path = f"/Shared/solution_builder/{APP}-agent-traces"
try:
    exp = w.experiments.get_by_name(exp_path)
    if exp.experiment:
        w.experiments.delete_experiment(exp.experiment.experiment_id)
        print(f"deleted MLflow experiment {exp_path}")
except GONE:
    print(f"no MLflow experiment at {exp_path}")

try:
    sp = w.apps.get(name=APP).service_principal_client_id
except GONE:
    sp = None
if sp:
    try:
        spark.sql(f"REVOKE USE_CATALOG ON CATALOG `{CATALOG}` FROM `{sp}`")
        print("revoked app SP USE_CATALOG")
    except Exception as e:  # principal may already be gone
        print(f"revoke skipped: {e}")
print("cleanup done — now run: databricks bundle destroy")
