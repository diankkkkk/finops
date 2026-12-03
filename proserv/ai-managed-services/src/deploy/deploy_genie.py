# Databricks notebook source
"""
Deploy the demo's two Genie agents (DAB setup-job task). Adapted from the
solution-builder reference deploy_genie.py for THIS project.

  Delivery  → "Service Ops (Delivery Manager)_d849bb"      (data_generation/build_genie.py)
  Portfolio → "Portfolio Commercial (Delivery VP)_d849bb"  (data_generation/build_genie_vp.py)

The curated payloads (tables, instructions, sample questions, example SQLs) live
in the two builder scripts — imported here with GENIE_CATALOG / GENIE_SCHEMA /
GENIE_WAREHOUSE_ID pointing at the bundle target, so there is one source of truth.
No documents volume: this demo ships no PDFs.

Idempotent: a same-titled space is reused ONLY if all its tables live under this
catalog.schema (titles are workspace-wide — never touch another schema's space).

REQUIRES: databricks-sdk>=0.114.0 (environment_key: sdk_latest).
Runs AFTER deploy_metric_view (the Delivery space reads mv_service).

Parameters: catalog, schema, warehouse_id
Outputs (task values): genie_space_id (Delivery), genie_space_vp_id (Portfolio)
"""

# COMMAND ----------

dbutils.widgets.text("catalog", "", "Catalog")
dbutils.widgets.text("schema", "", "Schema")
dbutils.widgets.text("warehouse_id", "", "Warehouse ID")
catalog      = dbutils.widgets.get("catalog")
schema       = dbutils.widgets.get("schema")
warehouse_id = dbutils.widgets.get("warehouse_id")
assert catalog and schema and warehouse_id, "catalog + schema + warehouse_id are required"

# COMMAND ----------

import json, os, runpy
from databricks.sdk import WorkspaceClient

nb = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
root = f"/Workspace{os.path.dirname(os.path.dirname(os.path.dirname(nb)))}"
os.environ.update(GENIE_CATALOG=catalog, GENIE_SCHEMA=schema, GENIE_WAREHOUSE_ID=warehouse_id)

w = WorkspaceClient()

def _tables_in_scope(space_id):
    got = w.api_client.do("GET", f"/api/2.0/genie/spaces/{space_id}", query={"include_serialized_space": "true"})
    ser = json.loads(got.get("serialized_space") or "{}")
    idents = [t["identifier"] for t in ser.get("data_sources", {}).get("tables", [])]
    return bool(idents) and all(i.startswith(f"{catalog}.{schema}.") for i in idents)

def _find(title):
    token = None
    while True:
        resp = w.genie.list_spaces(page_size=200, page_token=token)
        for sp in (resp.spaces or []):
            if sp.title == title:
                if _tables_in_scope(sp.space_id):
                    return sp.space_id
                print(f"  skipping same-titled space {sp.space_id} (tables outside {catalog}.{schema})")
        token = getattr(resp, "next_page_token", None)
        if not token:
            return None

def deploy(builder, title):
    g = runpy.run_path(f"{root}/data_generation/{builder}", run_name="genie_payload")
    payload, desc = g["payload"], g["desc"]
    assert all(t["identifier"].startswith(f"{catalog}.{schema}.") for t in payload["data_sources"]["tables"])
    print(f"{title}: {len(payload['data_sources']['tables'])} tables, "
          f"{len(payload['config']['sample_questions'])} sample questions, "
          f"{len(payload['instructions']['example_question_sqls'])} example SQLs")
    sid = _find(title)
    if sid:
        print(f"  updating {sid}")
        w.genie.update_space(space_id=sid, title=title, description=desc, warehouse_id=warehouse_id,
                             serialized_space=json.dumps(payload))
    else:
        print("  creating")
        sid = w.genie.create_space(warehouse_id=warehouse_id, title=title, description=desc,
                                   serialized_space=json.dumps(payload)).space_id
    print(f"  ready: {sid}")
    return sid

# COMMAND ----------

delivery_id  = deploy("build_genie.py",    "Service Ops (Delivery Manager)_d849bb")
portfolio_id = deploy("build_genie_vp.py", "Portfolio Commercial (Delivery VP)_d849bb")

dbutils.jobs.taskValues.set(key="genie_space_id", value=delivery_id)
dbutils.jobs.taskValues.set(key="genie_space_vp_id", value=portfolio_id)
print(f"task values: genie_space_id={delivery_id}, genie_space_vp_id={portfolio_id}")
