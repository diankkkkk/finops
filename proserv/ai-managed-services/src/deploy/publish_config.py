# Databricks notebook source
"""
Publish the business-rule config CSVs to the raw_data volume (DAB setup-job task).

Runs the project's own publishers so validation stays in one place:
  config/detection_rules.csv      → raw_data/config/detection_rules/rules.csv
  config/remediation_playbook.csv → raw_data/config/remediation_playbook/playbook.csv
  config/focus_segment.csv        → raw_data/config/focus_segment/segment.csv
The pipeline reads them as silver_detection_rules / silver_remediation_playbook /
silver_focus_segment. `--no-doc` skips regenerating the specs in the workspace copy.

Parameters: catalog, schema
"""

# COMMAND ----------

dbutils.widgets.text("catalog", "", "Catalog")
dbutils.widgets.text("schema", "", "Schema")
catalog, schema = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema")
assert catalog and schema, "catalog + schema are required"

# COMMAND ----------

import os, runpy, sys

nb = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
root = f"/Workspace{os.path.dirname(os.path.dirname(os.path.dirname(nb)))}"

for script in ("publish_rules.py", "publish_playbook.py", "publish_segment.py"):
    path = f"{root}/data_generation/{script}"
    print(f"→ {script}")
    sys.argv = [path, f"--catalog={catalog}", f"--schema={schema}", "--no-doc"]
    runpy.run_path(path, run_name="__main__")
print("config published")
