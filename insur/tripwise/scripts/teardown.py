# Databricks notebook source
# MAGIC %md
# MAGIC # TripWise teardown
# MAGIC
# MAGIC Idempotent removal of everything the `tripwise_setup` job created, in reverse dependency
# MAGIC order. Safe to run repeatedly (every drop is `IF EXISTS` / best-effort), so
# MAGIC `setup → teardown → setup` always ends in a clean, working state.
# MAGIC
# MAGIC The schema itself is only dropped when `drop_schema=true` (it may be shared with other demos).

# COMMAND ----------

dbutils.widgets.text("catalog", "financial_services", "UC catalog")
dbutils.widgets.text("schema", "insurance_trip_wise", "UC schema")
dbutils.widgets.text("volume", "vl_premium_forecast_tripwise", "UC volume")
dbutils.widgets.text("serving_endpoint", "premium_forecast_tripwise", "Model serving endpoint")
dbutils.widgets.dropdown("drop_schema", "false", ["true", "false"], "Also drop the schema")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
VOLUME = dbutils.widgets.get("volume")
ENDPOINT = dbutils.widgets.get("serving_endpoint")
DROP_SCHEMA = dbutils.widgets.get("drop_schema") == "true"

FQ = f"{CATALOG}.{SCHEMA}"
print(f"Tearing down {FQ} (drop_schema={DROP_SCHEMA})")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 1. Serving endpoint (references the model, so remove it first)

# COMMAND ----------

from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
try:
    w.serving_endpoints.delete(name=ENDPOINT)
    print(f"Deleted serving endpoint {ENDPOINT}")
except Exception as e:
    print(f"Serving endpoint {ENDPOINT} not deleted (may not exist): {e}")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 2. UC registered model

# COMMAND ----------

model_name = f"{FQ}.premium_forecast_model"
try:
    w.registered_models.delete(full_name=model_name)
    print(f"Deleted model {model_name}")
except Exception as e:
    print(f"Model {model_name} not deleted (may not exist): {e}")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 3. Tables (reverse dependency order) and the MLflow-artifact volume

# COMMAND ----------

tables = [
    # aggregates first (depend on facts/dims)
    "agg_location", "agg_driver_conversions", "agg_offer_performance",
    # ML feature table
    "ml_premium_features",
    # facts
    "fact_conversions", "fact_offers",
    # dimensions / base
    "trips", "dim_drivers", "policies", "products",
    # telemetry
    "brickwise_device_data_history", "brickwise_device_data",
]

for t in tables:
    spark.sql(f"DROP TABLE IF EXISTS {FQ}.{t}")
    print(f"Dropped table {FQ}.{t}")

spark.sql(f"DROP VOLUME IF EXISTS {FQ}.{VOLUME}")
print(f"Dropped volume {FQ}.{VOLUME}")

# COMMAND ----------
# MAGIC %md
# MAGIC ## 4. Schema (optional — only when drop_schema=true)

# COMMAND ----------

if DROP_SCHEMA:
    spark.sql(f"DROP SCHEMA IF EXISTS {FQ} CASCADE")
    print(f"Dropped schema {FQ}")
else:
    print(f"Left schema {FQ} in place (drop_schema=false)")
