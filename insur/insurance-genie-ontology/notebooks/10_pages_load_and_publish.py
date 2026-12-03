# Databricks notebook source
# MAGIC %md
# MAGIC # U10 — Load and publish the Pages (PLACEHOLDER)
# MAGIC
# MAGIC **Not implemented yet, on purpose. This task succeeds without doing anything.**
# MAGIC
# MAGIC TODO(pages-api): implement this step when the public Pages API is available (targeted with Pages GA,
# MAGIC 2026-11-09). Until then the Pages are loaded and published by hand; see `MANUAL_DEPLOY.md`.
# MAGIC
# MAGIC When the API exists, this task should:
# MAGIC
# MAGIC 0. First clean out the Pages that were imported by hand, so the load below does not create duplicates.
# MAGIC 1. Read the staged Pages from `ontology_pages` (written by notebook 06), skipping any Page that already
# MAGIC    exists in its subdomain so a re-run never creates duplicates.
# MAGIC 2. Create each missing Page under the subdomain named in its `subdomain_tag`.
# MAGIC 3. Publish them. Drafts are visible only to their owner; published Pages are available to everyone.
# MAGIC 4. Optionally write each live Page URL back to `ontology_pages.page_url` so the app can deep-link.
# MAGIC
# MAGIC Notebook 06 already carries a dormant `create_pages_via_api()` and re-probes for the API on every run.
# MAGIC It was written before the public schema existed, so check it against the released API before reusing it.

# COMMAND ----------

dbutils.widgets.text("catalog", "")
dbutils.widgets.text("schema", "")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")

import re

def _q(name: str) -> str:
    """Quote a Unity Catalog identifier only when it needs it (e.g. a hyphen)."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else f"`{name}`"

# Read-only status so the run log says what is waiting to be loaded. Never fails the task.
staged = None
if CATALOG and SCHEMA:
    try:
        staged = spark.sql(f"SELECT COUNT(*) AS n FROM {_q(CATALOG)}.{_q(SCHEMA)}.ontology_pages").collect()[0]["n"]
    except Exception as e:                                         # noqa: BLE001
        print(f"  could not count staged Pages: {str(e)[:120]}")

msg = (f"SKIPPED (placeholder): {staged if staged is not None else 'the'} staged Pages are not loaded or "
       f"published by this pipeline yet. Import and publish them by hand (MANUAL_DEPLOY.md); this step "
       f"will do it once the public Pages API is available.")
print(msg)
dbutils.notebook.exit(msg)
