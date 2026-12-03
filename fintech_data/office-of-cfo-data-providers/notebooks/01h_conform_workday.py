# Databricks notebook source
# MAGIC %md
# MAGIC # Conform Workday HCM Object → Canonical Bronze
# MAGIC
# MAGIC The **Workday HCM Lakeflow Connector** (Beta) lands the native `Get_Workers` roster object as
# MAGIC `bronze_workday_get_workers` (Workday field names, one row per worker × period). This notebook
# MAGIC conforms it into the canonical `bronze_workday_workers` schema the DLT pipeline
# MAGIC (`silver_personnel_cost_*`) reads:
# MAGIC
# MAGIC | Native object | Canonical table |
# MAGIC |---|---|
# MAGIC | `bronze_workday_get_workers` | `bronze_workday_workers` |
# MAGIC
# MAGIC Conform is a pure field rename (native carrier → canonical name). Unlike the SaaS conforms this
# MAGIC does not overwrite a hand-generated canonical table — `bronze_workday_workers` is produced *only*
# MAGIC here (previously it came from Auto Loader). The DLT silver views read the same column names as
# MAGIC before, so downstream is unchanged. Must run after `generate_cost_feeds` and before the DLT pipeline.

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("bronze_schema", "beacon_bronze")
CATALOG = dbutils.widgets.get("catalog")
BRONZE = dbutils.widgets.get("bronze_schema")

spark.sql(f"USE CATALOG `{CATALOG}`")
spark.sql(f"USE SCHEMA `{BRONZE}`")

from pyspark.sql import functions as F

# COMMAND ----------

# MAGIC %md ## bronze_workday_workers ← bronze_workday_get_workers

# COMMAND ----------

workday_workers = (spark.table("bronze_workday_get_workers").select(
        F.col("Worker_ID").alias("worker_id"),
        F.col("Legal_Name").alias("legal_name"),
        F.col("Cost_Center_ID").alias("cost_center"),
        F.col("Job_Family").alias("job_family"),
        F.col("Location").alias("location"),
        F.col("Currency").alias("currency"),
        F.col("FTE").alias("fte"),
        F.col("Annual_Base_Pay_Amount").alias("annual_base_pay"),
        F.col("Benefits_Load_Percent").alias("benefits_load_pct"),
        F.col("Worker_Type").alias("worker_type"),
        F.col("Hire_Date").alias("hire_date"),
        F.col("Effective_Period").alias("snapshot_period"),
    ))
workday_workers.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("bronze_workday_workers")
print(f"bronze_workday_workers: {spark.table('bronze_workday_workers').count()} worker-months")

# COMMAND ----------

dbutils.notebook.exit("OK: conformed bronze_workday_get_workers → bronze_workday_workers")
