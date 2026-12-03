# Databricks notebook source
# MAGIC %md
# MAGIC # Create Unity Catalog objects
# MAGIC First task of the `setup` job: creates the target's schema. Safe to re-run.
# MAGIC The catalog itself is a shared prerequisite and is never created or dropped here.

# COMMAND ----------

dbutils.widgets.text("catalog", "financial_services")
dbutils.widgets.text("schema", "ftb_collab_dev")
catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")

# COMMAND ----------

spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.`{schema}` COMMENT 'Front-middle-back office collaboration demo (synthetic data)'")
