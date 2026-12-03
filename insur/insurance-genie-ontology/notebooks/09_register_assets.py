# Databricks notebook source
# MAGIC %md
# MAGIC # U9 — Register the workspace assets the app links to
# MAGIC
# MAGIC The app's "Open in Databricks" bar links to the dashboard this bundle deployed. A dashboard id is
# MAGIC workspace-specific, so it is written neither in the repo nor in the app's configuration. This notebook
# MAGIC **finds the dashboard by its display name at run time** and records its id in `ontology_assets`, next
# MAGIC to the Genie Agent registry (`ontology_genie_agents`) the app already reads. The app builds the link
# MAGIC from that row; if there is no row it simply shows no dashboard link.
# MAGIC
# MAGIC Re-run this task after redeploying or recreating the dashboard (the id changes). It only writes
# MAGIC `ontology_assets`; it never edits or deletes the dashboard.

# COMMAND ----------

dbutils.widgets.text("catalog", "")
dbutils.widgets.text("schema", "")
dbutils.widgets.text("dashboard_name", "")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
DASHBOARD_NAME = dbutils.widgets.get("dashboard_name")

import re

def _q(name: str) -> str:
    """Quote a Unity Catalog identifier only when it needs it (e.g. a hyphen)."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else f"`{name}`"

if not CATALOG or not SCHEMA:
    raise ValueError("The `catalog` and `schema` widgets are required (the bundle variables supply them).")
if not DASHBOARD_NAME:
    raise ValueError("The `dashboard_name` widget is required (the bundle passes the dashboard's display name).")
FQ = f"{_q(CATALOG)}.{_q(SCHEMA)}"
print(f"{FQ} · looking for dashboard {DASHBOARD_NAME!r}")

# COMMAND ----------

from databricks.sdk import WorkspaceClient

w = WorkspaceClient()

def _active(d) -> bool:
    return str(getattr(d.lifecycle_state, "value", d.lifecycle_state)).upper() == "ACTIVE"

matches = [d for d in w.lakeview.list() if d.display_name == DASHBOARD_NAME and _active(d)]
# If the name is not unique (e.g. an old copy), take the newest and say so rather than guess silently.
matches.sort(key=lambda d: str(d.create_time or ""), reverse=True)
if len(matches) > 1:
    print(f"  WARNING: {len(matches)} active dashboards are named {DASHBOARD_NAME!r}; using the newest "
          f"({matches[0].dashboard_id}). The others: {[d.dashboard_id for d in matches[1:]]}")

rows = []
if matches:
    d = matches[0]
    try:
        w.lakeview.get_published(d.dashboard_id)
        published = True
    except Exception:                                            # noqa: BLE001
        published = False
    rows.append(("dashboard", d.display_name, d.dashboard_id, published))
    print(f"  found dashboard {d.dashboard_id} (published={published})")
else:
    print(f"  no active dashboard named {DASHBOARD_NAME!r}; the app will show no dashboard link")

# COMMAND ----------

from pyspark.sql import functions as F

(spark.createDataFrame(rows, "asset_kind string, title string, asset_id string, published boolean")
    .withColumn("registered_at", F.current_timestamp())
    .write.mode("overwrite").option("overwriteSchema", "true")
    .saveAsTable(f"{FQ}.ontology_assets"))

spark.sql(f"""
COMMENT ON TABLE {FQ}.ontology_assets IS
'Workspace assets the demo app links to (currently the dashboard), found by name at run time by
notebooks/09_register_assets.py. The app reads asset_id from here rather than holding it in config.'
""")
display(spark.table(f"{FQ}.ontology_assets"))
