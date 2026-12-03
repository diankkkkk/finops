# Databricks notebook source
# MAGIC %md
# MAGIC # Setup — Intelligent Personalization for Insurance
# MAGIC Creates the catalog/schema from scratch and runs the full data + model pipeline.
# MAGIC Safe to re-run: everything uses `CREATE ... IF NOT EXISTS` / `OVERWRITE`, and the
# MAGIC pipeline notebooks write with `mode("overwrite")`.

# COMMAND ----------

dbutils.widgets.text("catalog", "insurance")
dbutils.widgets.text("schema", "life_ins_hyper_personalization")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")

spark.sql(f"CREATE CATALOG IF NOT EXISTS {CATALOG}")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
print(f"Ensured {CATALOG}.{SCHEMA}")

# COMMAND ----------

# MAGIC %md
# MAGIC Run the pipeline notebooks in order. When deployed via the bundle, the
# MAGIC `life_ins_pipeline` job runs these as tasks; this notebook lets you build the
# MAGIC demo interactively as well. Each notebook is idempotent (overwrite writes).

# COMMAND ----------

pipeline = [
    "../2a-Data generation structured",
    "../2b-Data generation unstructured",
    "../2c-Data generation dashboard",
    "../3a-Data Processing and ETL structured",
    "../3b-Data Processing and ETL unstructured",
    "../4a-Model Training high propensity",
    "../4b-Clustering-with-Personas-FIXED",
    "../5-Output & Activation Layer",
]

for nb in pipeline:
    print(f"Running {nb} ...")
    dbutils.notebook.run(nb, 3600, {"catalog": CATALOG, "schema": SCHEMA})

print("Setup complete.")
