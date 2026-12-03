# Databricks notebook source
"""
Run one of this project's SQL files against the target catalog.schema (DAB setup-job task).

The project's SQL files are committed with the demo's qualifier
`solution_builder.demo_managed_services_incident_cockpit_d849bb` written in full,
so they also run as-is in the SQL editor. This task swaps that qualifier for the
bundle's resolved catalog.schema (dev-mode prefix included) and runs each statement.

Used for:
- metric_view/mv_service.sql       → CREATE OR REPLACE VIEW … WITH METRICS (no PySpark API)
- pipeline/freeze_narratives.sql   → narrative_cache seed/merge (pins the AI text)

Parameters: file (bundle-relative path), catalog, schema,
            statements ("all" | N — run only the first N statements; "1" on
            freeze_narratives.sql = just the CREATE TABLE, needed before the
            pipeline's first run because gold_findings/gold_insights read the cache)
"""

# COMMAND ----------

dbutils.widgets.text("file", "", "Bundle-relative SQL file")
dbutils.widgets.text("catalog", "", "Catalog")
dbutils.widgets.text("schema", "", "Schema")
dbutils.widgets.text("statements", "all", "all | first N")
limit = dbutils.widgets.get("statements")
rel, catalog, schema = (dbutils.widgets.get(k) for k in ("file", "catalog", "schema"))
assert rel and catalog and schema, "file, catalog, schema are required"

# COMMAND ----------

import os, re

nb = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
bundle_root = os.path.dirname(os.path.dirname(os.path.dirname(nb)))   # …/files/src/deploy/run_sql_file → …/files
path = f"/Workspace{bundle_root}/{rel}"
print(f"Running {path} on {catalog}.{schema}")

SRC = "solution_builder.demo_managed_services_incident_cockpit_d849bb"
with open(path) as f:
    sql = f.read()
print(f"Substituted {sql.count(SRC)} occurrences of {SRC} → {catalog}.{schema}")
sql = sql.replace(SRC, f"{catalog}.{schema}")

# Split on statement-ending semicolons (end of line). Semicolons inside strings
# / comments in these files are never at end of line.
stmts = [s.strip() for s in re.split(r";[ \t]*(?:\n|$)", sql) if re.sub(r"--[^\n]*", "", s).strip()]
if limit != "all":
    stmts = stmts[: int(limit)]
for i, s in enumerate(stmts, 1):
    first = next(l for l in s.splitlines() if l.strip() and not l.lstrip().startswith("--"))
    print(f"[{i}/{len(stmts)}] {first[:100]}")
    spark.sql(s)
print("done")
