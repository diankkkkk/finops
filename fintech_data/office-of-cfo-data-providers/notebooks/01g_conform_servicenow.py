# Databricks notebook source
# MAGIC %md
# MAGIC # Conform ServiceNow Objects → Canonical Bronze
# MAGIC
# MAGIC The ServiceNow **Lakeflow Connector** lands the native `incident` object as
# MAGIC `bronze_servicenow_incident`. This notebook conforms it into the exact canonical schema
# MAGIC the DLT pipeline expects, **overwriting** `support_tickets`:
# MAGIC
# MAGIC | Native object | Canonical table |
# MAGIC |---|---|
# MAGIC | `bronze_servicenow_incident` | `support_tickets` |
# MAGIC
# MAGIC Conform is a pure field rename (native carrier → canonical name); Delta preserves types,
# MAGIC so `support_tickets` is byte-identical to the direct-generated version. Must run after
# MAGIC `generate_finance_ops` and before the DLT pipeline.

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("bronze_schema", "beacon_bronze")
CATALOG = dbutils.widgets.get("catalog")
BRONZE = dbutils.widgets.get("bronze_schema")

spark.sql(f"USE CATALOG `{CATALOG}`")
spark.sql(f"USE SCHEMA `{BRONZE}`")

from pyspark.sql import functions as F

# COMMAND ----------

# MAGIC %md ## support_tickets ← bronze_servicenow_incident

# COMMAND ----------

support_tickets = (spark.table("bronze_servicenow_incident").select(
        F.col("number").alias("ticket_id"),
        F.col("u_account").alias("client_id"),
        F.col("u_product").alias("product_id"),
        F.col("opened_at").alias("opened_month"),
        F.col("priority").alias("priority"),
        F.col("contact_type").alias("channel"),
        F.col("time_worked_minutes").alias("handle_minutes"),
    ))
support_tickets.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("support_tickets")
print(f"support_tickets: {spark.table('support_tickets').count()} rows")

# COMMAND ----------

dbutils.notebook.exit("OK: conformed bronze_servicenow_incident → support_tickets")
