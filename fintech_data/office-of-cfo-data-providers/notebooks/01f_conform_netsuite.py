# Databricks notebook source
# MAGIC %md
# MAGIC # Conform NetSuite Objects → Canonical Bronze
# MAGIC
# MAGIC The NetSuite **Lakeflow Connector** lands native NetSuite object Delta tables. This
# MAGIC notebook conforms them into the exact canonical schema the DLT pipeline expects,
# MAGIC **overwriting the canonical tables**:
# MAGIC
# MAGIC | Native object | Canonical table |
# MAGIC |---|---|
# MAGIC | `bronze_netsuite_gl` (revenue transaction lines) | `gl_revenue` |
# MAGIC | `bronze_netsuite_invoice` (AR Invoice) | `invoices` |
# MAGIC | `bronze_netsuite_gl_opex` (GL account balances) | `finance_opex_other` |
# MAGIC | `bronze_netsuite_vendorbill` (AP VendorBill) | `vendor_content_costs` |
# MAGIC
# MAGIC Conform is a pure field rename (native carrier → canonical name); Delta preserves types,
# MAGIC so the canonical tables are byte-identical to the direct-generated versions. Must run
# MAGIC after `generate_synthetic_data` (GL + VendorBill natives) and `generate_finance_ops`
# MAGIC (Invoice + GL-opex natives), and before the DLT pipeline.

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("bronze_schema", "beacon_bronze")
CATALOG = dbutils.widgets.get("catalog")
BRONZE = dbutils.widgets.get("bronze_schema")

spark.sql(f"USE CATALOG `{CATALOG}`")
spark.sql(f"USE SCHEMA `{BRONZE}`")

from pyspark.sql import functions as F

# COMMAND ----------

# MAGIC %md ## gl_revenue ← bronze_netsuite_gl

# COMMAND ----------

gl_revenue = (spark.table("bronze_netsuite_gl").select(
        F.col("External_ID").alias("gl_line_id"),
        F.col("posting_period_date").alias("revenue_month"),
        F.col("entity_external_id").alias("client_id"),
        F.col("item_external_id").alias("product_id"),
        F.col("contract_external_id").alias("contract_id"),
        F.col("amount").alias("recognized_revenue_usd"),
        F.col("currency").alias("billing_currency"),
        F.col("deferred_amount").alias("deferred_revenue_usd"),
        F.col("account_number").alias("gl_account_code"),
    ))
gl_revenue.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("gl_revenue")
print(f"gl_revenue: {spark.table('gl_revenue').count()} rows")

# COMMAND ----------

# MAGIC %md ## invoices ← bronze_netsuite_invoice

# COMMAND ----------

invoices = (spark.table("bronze_netsuite_invoice").select(
        F.col("transaction_id").alias("invoice_id"),
        F.col("entity_external_id").alias("client_id"),
        F.col("item_external_id").alias("product_id"),
        F.col("contract_external_id").alias("contract_id"),
        F.col("posting_period_date").alias("invoice_month"),
        F.col("total").alias("invoiced_amount_usd"),
        F.col("status").alias("invoice_status"),
        F.col("billing_basis").alias("billing_basis"),
    ))
invoices.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("invoices")
print(f"invoices: {spark.table('invoices').count()} rows")

# COMMAND ----------

# MAGIC %md ## finance_opex_other ← bronze_netsuite_gl_opex

# COMMAND ----------

finance_opex_other = (spark.table("bronze_netsuite_gl_opex").select(
        F.col("department").alias("function"),
        F.col("posting_period_date").alias("month"),
        F.col("amount").alias("actual_usd"),
    ))
finance_opex_other.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("finance_opex_other")
print(f"finance_opex_other: {spark.table('finance_opex_other').count()} rows")

# COMMAND ----------

# MAGIC %md ## vendor_content_costs ← bronze_netsuite_vendorbill

# COMMAND ----------

vendor_content_costs = (spark.table("bronze_netsuite_vendorbill").select(
        F.col("External_ID").alias("cost_id"),
        F.col("entity_name").alias("vendor_name"),
        F.col("vendor_category").alias("vendor_type"),
        F.col("posting_period_date").alias("billing_month"),
        F.col("class_name").alias("product_family_affected"),
        F.col("amount").alias("cost_usd"),
        F.col("pricing_basis").alias("contract_pricing_basis"),
        F.col("license_period_end").alias("license_period_end"),
    ))
vendor_content_costs.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("vendor_content_costs")
print(f"vendor_content_costs: {spark.table('vendor_content_costs').count()} rows")

# COMMAND ----------

dbutils.notebook.exit(
    "OK: conformed bronze_netsuite_* → gl_revenue, invoices, finance_opex_other, vendor_content_costs")
