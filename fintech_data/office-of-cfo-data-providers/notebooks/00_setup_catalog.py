# Databricks notebook source
# MAGIC %md
# MAGIC # Setup — Catalog & Schemas
# MAGIC
# MAGIC Idempotent setup for the Beacon CFO Pulse demo. Creates the four working schemas
# MAGIC under the configured catalog. Run this once before any other notebook.

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("bronze_schema", "beacon_bronze")
dbutils.widgets.text("silver_schema", "beacon_silver")
dbutils.widgets.text("gold_schema", "beacon_gold")
dbutils.widgets.text("audit_schema", "beacon_audit")

catalog = dbutils.widgets.get("catalog")
bronze_schema = dbutils.widgets.get("bronze_schema")
silver_schema = dbutils.widgets.get("silver_schema")
gold_schema = dbutils.widgets.get("gold_schema")
audit_schema = dbutils.widgets.get("audit_schema")

print(f"Target catalog: {catalog}")
print(f"Schemas: {bronze_schema}, {silver_schema}, {gold_schema}, {audit_schema}")

# COMMAND ----------

spark.sql(f"USE CATALOG `{catalog}`")

for schema in (bronze_schema, silver_schema, gold_schema, audit_schema):
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.`{schema}` COMMENT 'Beacon\\'s CFO Pulse demo — {schema}'")
    print(f"  ensured  {catalog}.{schema}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Verify

# COMMAND ----------

display(spark.sql(f"SHOW SCHEMAS IN `{catalog}` LIKE 'beacon_*'"))

# COMMAND ----------

dbutils.notebook.exit(f"OK: {catalog} schemas ensured")
