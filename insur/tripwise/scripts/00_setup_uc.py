# Databricks notebook source
# MAGIC %md
# MAGIC # TripWise setup — Unity Catalog scaffolding
# MAGIC
# MAGIC Idempotent: creates the catalog, schema, and MLflow-artifact volume only if they do not
# MAGIC already exist. Safe to run repeatedly. Run as the first task of the `tripwise_setup` job.

# COMMAND ----------

dbutils.widgets.text("catalog", "financial_services", "UC catalog")
dbutils.widgets.text("schema", "insurance_trip_wise", "UC schema")
dbutils.widgets.text("volume", "vl_premium_forecast_tripwise", "UC volume for MLflow artifacts")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
VOLUME = dbutils.widgets.get("volume")

# COMMAND ----------

spark.sql(f"CREATE CATALOG IF NOT EXISTS {CATALOG}")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {CATALOG}.{SCHEMA}.{VOLUME}")

print(f"Ready: catalog={CATALOG}, schema={SCHEMA}, volume={VOLUME}")
