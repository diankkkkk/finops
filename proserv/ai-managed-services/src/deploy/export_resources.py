# Databricks notebook source
# DBTITLE 1,Module docstring
"""
Export the resolved resource IDs as the setup job's exit value (last task).
1. Writes the IDs to <catalog>.<schema>.app_settings — the app reads the
   job-created Genie space ID from there (its other env comes from
   databricks.yml `apps.sdi_app.config.env`).
2. Restarts the app so it boots against the finished data + Lakebase grants.
3. Exits the same JSON (kept for app/scripts/finalize_app.sh, the optional
   non-bundle path).

Parameters: catalog, schema, app_name, pipeline_id, scan_job_id, warehouse_id,
            genie_space_id, genie_space_vp_id (task values)
"""

# COMMAND ----------

import json

names = ["catalog", "schema", "app_name", "pipeline_id", "scan_job_id", "warehouse_id",
         "genie_space_id", "genie_space_vp_id"]
for n in names:
    dbutils.widgets.text(n, "", n)
vals = {n: dbutils.widgets.get(n) for n in names}

for k in ("genie_space_id", "genie_space_vp_id"):
    if vals[k].startswith("{{") or not vals[k]:
        raise RuntimeError(f"{k}={vals[k]!r} — task value substitution didn't fire.")

resources = {
    **vals,
    "dashboard_id": "",
    "ka_endpoint_name": "",
    "agent_mlflow_experiment_path": f"/Shared/solution_builder/{vals['app_name']}-agent-traces",
}
for k, v in resources.items():
    print(f"  {k} = {v}")

# COMMAND ----------

# DBTITLE 1,Write app_settings
# Bundle deploys: the app reads the job-created IDs (Genie spaces) from this
# table at runtime (server/routes/config.ts), so no post-job app redeploy is
# needed. Everything known at deploy time comes from databricks.yml app env.
fq = f"`{vals['catalog']}`.`{vals['schema']}`.app_settings"
spark.sql(f"CREATE TABLE IF NOT EXISTS {fq} (key STRING, value STRING) "
          "COMMENT 'Runtime IDs for the Service Delivery Cockpit app, written by the setup job'")
rows = [(k, str(v)) for k, v in resources.items()]
spark.createDataFrame(rows, "key STRING, value STRING").createOrReplaceTempView("_app_settings_src")
spark.sql(f"""MERGE INTO {fq} t USING _app_settings_src s ON t.key = s.key
              WHEN MATCHED THEN UPDATE SET t.value = s.value
              WHEN NOT MATCHED THEN INSERT (key, value) VALUES (s.key, s.value)""")
print(f"wrote {len(rows)} keys to {fq}")

# COMMAND ----------

# DBTITLE 1,Restart the app
# Restart the app so it boots against the finished state. On a bundle deploy
# the app first starts BEFORE this job has created its data and Lakebase
# grants, so its boot-time migrations + Delta→Lakebase sync failed. Stop/start
# keeps the active deployment (and the env from databricks.yml).
from databricks.sdk import WorkspaceClient
w = WorkspaceClient()
app = vals["app_name"]
print(f"restarting app {app}…")
try:
    w.apps.stop(name=app).result()
except Exception as e:  # already stopped
    print(f"  stop: {e}")
st = w.apps.start(name=app).result()
print(f"  app {app}: {st.app_status.state if st.app_status else '?'} {st.url or ''}")

# COMMAND ----------

# DBTITLE 1,Exit with resources JSON
dbutils.notebook.exit(json.dumps(resources))