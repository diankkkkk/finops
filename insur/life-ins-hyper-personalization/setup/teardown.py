# Databricks notebook source
# MAGIC %md
# MAGIC # Teardown — Intelligent Personalization for Insurance
# MAGIC Removes everything `setup` created: all demo tables and the schema.
# MAGIC Safe to re-run (`DROP ... IF EXISTS`). Leaves the catalog in place by default
# MAGIC since a catalog is often shared; set `drop_catalog=true` to remove it too.

# COMMAND ----------

dbutils.widgets.text("catalog", "insurance")
dbutils.widgets.text("schema", "life_ins_hyper_personalization")
dbutils.widgets.dropdown("drop_catalog", "false", ["false", "true"])
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
DROP_CATALOG = dbutils.widgets.get("drop_catalog") == "true"

# COMMAND ----------

# Drop the demo schema and everything in it.
spark.sql(f"DROP SCHEMA IF EXISTS {CATALOG}.{SCHEMA} CASCADE")
print(f"Dropped schema {CATALOG}.{SCHEMA}")

if DROP_CATALOG:
    spark.sql(f"DROP CATALOG IF EXISTS {CATALOG} CASCADE")
    print(f"Dropped catalog {CATALOG}")

print("Teardown complete.")
