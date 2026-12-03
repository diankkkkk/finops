# Databricks notebook source
"""Record the bundle's Genie space id in app_config, where the app looks it up.

Runs during `databricks bundle deploy` (job_runs.register_genie), right after the
Genie space is created, and again whenever the space id changes."""


def _param(name, default=""):
    try:
        v = dbutils.widgets.get(name)  # noqa: F821 (Databricks-injected)
        return v if v not in (None, "") else default
    except Exception:
        return default


CATALOG, LIVE, SPACE_ID = _param("catalog"), _param("live_schema"), _param("genie_space_id")
if not (CATALOG and LIVE and SPACE_ID):
    raise ValueError(f"catalog, live_schema and genie_space_id are required: {CATALOG!r} {LIVE!r} {SPACE_ID!r}")
CFG = f"{CATALOG}.{LIVE}.app_config"
spark.sql(f"CREATE TABLE IF NOT EXISTS {CFG} (k STRING, v STRING)")  # noqa: F821
spark.sql(f"MERGE INTO {CFG} t USING (SELECT 'genie_space_id' AS k, '{SPACE_ID}' AS v) s "  # noqa: F821
          "ON t.k = s.k WHEN MATCHED THEN UPDATE SET v = s.v WHEN NOT MATCHED THEN INSERT *")
print(f"[register-genie] {CFG}: genie_space_id = {SPACE_ID}")
