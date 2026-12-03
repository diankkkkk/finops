# Databricks notebook source
# MAGIC %md
# MAGIC # CFO Treasury demo — data setup (bundle job)
# MAGIC Seeds **all** governed demo data from the repo, idempotently — the same
# MAGIC steps as `python3 setup/setup.py` run locally (UC containers, the
# MAGIC bronze/silver medallion + lineage, `dashboard_sections` from the
# MAGIC checked-in snapshot, and the gold + date-floating story tables).
# MAGIC
# MAGIC Deployed by the bundle as the `demo_setup` job; parameters come from the
# MAGIC bundle variables (`catalog`, `schema`, `warehouse_id`).

# COMMAND ----------
dbutils.widgets.text("catalog", "bank_pmt")
dbutils.widgets.text("schema", "cfo_banking_treasury")
dbutils.widgets.text("warehouse_id", "")

# COMMAND ----------
import os
import sys

os.environ["TREASURY_CATALOG"] = dbutils.widgets.get("catalog")
os.environ["TREASURY_SCHEMA"] = dbutils.widgets.get("schema")
if dbutils.widgets.get("warehouse_id"):
    os.environ["DATABRICKS_WAREHOUSE_ID"] = dbutils.widgets.get("warehouse_id")

# this notebook lives at <bundle root>/setup/ — the repo root is one level up
repo_root = os.path.dirname(os.getcwd())
sys.path.insert(0, repo_root)

from setup.setup import run_data_setup

run_data_setup()
print("demo data setup complete for %s.%s" % (os.environ["TREASURY_CATALOG"], os.environ["TREASURY_SCHEMA"]))
