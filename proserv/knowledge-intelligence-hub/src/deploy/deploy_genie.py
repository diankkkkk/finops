# Databricks notebook source
# MAGIC %md
# MAGIC # Deploy the Firm Knowledge Genie space
# MAGIC Creates or updates the leadership-analytics Genie space from the curated
# MAGIC definition in `genie/genie_space.json` (rich data dictionary + verified
# MAGIC example SQL). Rebinds every table identifier + every catalog/schema
# MAGIC reference in the curated SQL to the target catalog/schema so it works on
# MAGIC any deploy. Idempotent (get-then-update by title).
# MAGIC
# MAGIC REQUIRES databricks-sdk>=0.114.0 (sdk_latest environment).
# MAGIC Outputs `genie_space_id` via task values for downstream tasks.

# COMMAND ----------

dbutils.widgets.text("catalog", "proserv", "Catalog")
dbutils.widgets.text("schema", "knowledge_intelligence_hub", "Schema")
dbutils.widgets.text("warehouse_id", "", "Warehouse ID")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
warehouse_id = dbutils.widgets.get("warehouse_id")

SPACE_NAME = "Meridian Firm Knowledge v2 — Leadership Analytics"
SPACE_DESCRIPTION = (
    "Meridian Advisory turned 20 years of scattered engagement work into a governed "
    "knowledge lifecycle. This room measures its health: reuse rate, % stale, sanitization "
    "throughput, search-success and entitlement-block rates. Start with the suggested "
    "questions in order."
)

# COMMAND ----------

import json
import os

from databricks.sdk import WorkspaceClient

w = WorkspaceClient()

if not warehouse_id:
    for wh in w.warehouses.list():
        warehouse_id = wh.id
        break
    print(f"Resolved warehouse: {warehouse_id}")

# COMMAND ----------

# Load the curated space definition synced alongside this notebook.
# Notebook runs from {bundle_root}/src/deploy/deploy_genie.py;
# the curated JSON is at {bundle_root}/genie/genie_space.json.
notebook_path = (
    dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
)
bundle_root = os.path.dirname(os.path.dirname(os.path.dirname(notebook_path)))
genie_json = f"/Workspace{bundle_root}/genie/genie_space.json"
print(f"Reading curated space: {genie_json}")

with open(genie_json) as f:
    space = json.load(f)

# Rebind to the target catalog/schema. The curated file was authored against
# the source catalog/schema; rewrite both the table identifiers and every
# fully-qualified reference inside the example SQL strings.
SRC_PREFIX = "proserv.knowledge_intelligence_hub"
DST_PREFIX = f"{catalog}.{schema}"

for t in space.get("data_sources", {}).get("tables", []):
    t["identifier"] = t["identifier"].replace(SRC_PREFIX, DST_PREFIX)

for ex in space.get("instructions", {}).get("example_question_sqls", []):
    ex["sql"] = [line.replace(SRC_PREFIX, DST_PREFIX) for line in ex.get("sql", [])]

for instr in space.get("instructions", {}).get("text_instructions", []):
    instr["content"] = [c.replace(SRC_PREFIX, DST_PREFIX) for c in instr.get("content", [])]

serialized_space = json.dumps(space)
print(f"Tables bound: {len(space['data_sources']['tables'])}")

# COMMAND ----------

existing_id = None
# Newer SDK returns a GenieListSpacesResponse (not iterable); read .spaces.
_spaces_resp = w.genie.list_spaces(page_size=200)
for s in (getattr(_spaces_resp, "spaces", None) or []):
    if s.title == SPACE_NAME:
        existing_id = s.space_id
        print(f"Found existing space: {existing_id}")
        break

if existing_id:
    w.genie.update_space(
        space_id=existing_id, warehouse_id=warehouse_id, serialized_space=serialized_space
    )
    space_id = existing_id
    print(f"Genie space updated: {space_id}")
else:
    created = w.genie.create_space(
        warehouse_id=warehouse_id,
        title=SPACE_NAME,
        description=SPACE_DESCRIPTION,
        serialized_space=serialized_space,
    )
    space_id = created.space_id
    print(f"Genie space created: {space_id}")

# COMMAND ----------

dbutils.jobs.taskValues.set(key="genie_space_id", value=space_id)
print(f"genie_space_id = {space_id}")
print("Set config/app.json genieSpaceId to this value if rebinding the app.")
