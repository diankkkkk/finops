# Databricks notebook source
# MAGIC %md
# MAGIC # Conform Salesforce Objects → Canonical Bronze
# MAGIC
# MAGIC The Salesforce **Lakeflow Connector** lands native SFDC object Delta tables
# MAGIC (`bronze_sfdc_account`, `bronze_sfdc_product2` + `bronze_sfdc_pricebookentry`,
# MAGIC `bronze_sfdc_contract`, `bronze_sfdc_entitlement`) with standard + custom `__c` +
# MAGIC sys/audit fields. This notebook conforms them into the exact canonical schema the DLT
# MAGIC pipeline and `01d_generate_finance_ops` expect, **overwriting the canonical tables**:
# MAGIC
# MAGIC | Native object(s) | Canonical table |
# MAGIC |---|---|
# MAGIC | `bronze_sfdc_account` | `client_master` |
# MAGIC | `bronze_sfdc_product2` + `bronze_sfdc_pricebookentry` | `product_catalog` |
# MAGIC | `bronze_sfdc_contract` | `contracts_clm` |
# MAGIC | `bronze_sfdc_entitlement` | `entitlements` |
# MAGIC
# MAGIC Conform is a pure field rename (native carrier → canonical name); Delta preserves the
# MAGIC exact types, so the canonical tables are byte-identical to the direct-generated versions.
# MAGIC A customer swapping in their own Salesforce export only needs their fields to map to the
# MAGIC same carriers (see `docs/SOURCES.md`).

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("bronze_schema", "beacon_bronze")
CATALOG = dbutils.widgets.get("catalog")
BRONZE = dbutils.widgets.get("bronze_schema")

spark.sql(f"USE CATALOG `{CATALOG}`")
spark.sql(f"USE SCHEMA `{BRONZE}`")

from pyspark.sql import functions as F

# COMMAND ----------

# MAGIC %md ## client_master ← Account

# COMMAND ----------

client_master = (spark.table("bronze_sfdc_account")
    .where(~F.col("IsDeleted"))
    .select(
        F.col("External_ID__c").alias("client_id"),
        F.col("Name").alias("client_name"),
        F.col("Industry").alias("segment"),
        F.col("Tier__c").alias("tier"),
        F.col("Region__c").alias("region"),
        F.col("AUM_Or_Revenue_USD_M__c").alias("aum_or_revenue_usd_m"),
        F.col("Onboarded_Date__c").alias("onboarded_date"),
        F.col("Account_Manager__c").alias("account_manager"),
        F.col("Account_Status__c").alias("account_status"),
    ))
client_master.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("client_master")
print(f"client_master: {spark.table('client_master').count()} rows")

# COMMAND ----------

# MAGIC %md ## product_catalog ← Product2 ⋈ PricebookEntry

# COMMAND ----------

from pyspark.sql.window import Window

prod = spark.table("bronze_sfdc_product2").where(~F.col("IsDeleted"))
# A real Salesforce org has MANY active PricebookEntry rows per product (standard + custom
# pricebooks, per-currency entries). Reduce to exactly one price per product code before the
# join so product_catalog stays one-row-per-product_id (a left join to raw PBE would fan the
# dimension out and double-count every downstream family→product cost allocation).
_pbe_pick = Window.partitionBy("_pc").orderBy(F.col("list_price_per_seat_monthly_usd").desc_nulls_last())
pbe = (spark.table("bronze_sfdc_pricebookentry").where(F.col("IsActive"))
       .select(F.col("Product_Code__c").alias("_pc"),
               F.col("UnitPrice").alias("list_price_per_seat_monthly_usd"))
       .withColumn("_rn", F.row_number().over(_pbe_pick))
       .where(F.col("_rn") == 1)
       .drop("_rn"))
product_catalog = (prod
    .join(pbe, prod["ProductCode"] == pbe["_pc"], "left")
    .select(
        F.col("External_ID__c").alias("product_id"),
        F.col("Name").alias("product_name"),
        F.col("Family").alias("product_family"),
        F.col("list_price_per_seat_monthly_usd"),
        F.col("Delivery_Mode__c").alias("delivery_mode"),
        F.col("Launch_Date__c").alias("launched_date"),
        F.col("IsActive").alias("is_active"),
    ))

# Hosting model. Most products run on Beacon's cloud-native data platform; the two oldest —
# RatingsBulk (PRD03, 2010 bulk-download) and EntityBase (PRD04, 2008 portal) — still run on a
# self-managed legacy on-prem stack. The gold P&L layer models that hosting burden so they
# surface as low-margin, infrastructure-driven technology-modernization candidates.
LEGACY_ONPREM_IDS = ["PRD03", "PRD04"]
product_catalog = product_catalog.withColumn(
    "hosting_model",
    F.when(F.col("product_id").isin(LEGACY_ONPREM_IDS), F.lit("Legacy On-Prem"))
     .otherwise(F.lit("Cloud-Native")))

product_catalog.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("product_catalog")
print(f"product_catalog: {spark.table('product_catalog').count()} rows")

# COMMAND ----------

# MAGIC %md ## contracts_clm ← Contract (+ CPQ SBQQ__ fields)

# COMMAND ----------

contracts_clm = (spark.table("bronze_sfdc_contract")
    .where(~F.col("IsDeleted"))
    .select(
        F.col("External_ID__c").alias("contract_id"),
        F.col("Account_External_ID__c").alias("client_id"),
        F.col("SBQQ__Product__c").alias("product_id"),
        F.col("StartDate").alias("contract_start"),
        F.col("EndDate").alias("contract_end"),
        F.col("SBQQ__ACV__c").alias("annual_contract_value_usd"),
        F.col("SBQQ__Quantity__c").alias("seats_licensed"),
        F.col("API_Calls_Entitled_Monthly__c").alias("api_calls_entitled_monthly"),
        F.col("SBQQ__PricingMethod__c").alias("price_model"),
        F.col("SBQQ__Discount__c").alias("discount_pct"),
        F.col("Renewal_Status__c").alias("renewal_status"),
        F.col("Contract_Owner_Sales__c").alias("contract_owner_sales"),
    ))
contracts_clm.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("contracts_clm")
print(f"contracts_clm: {spark.table('contracts_clm').count()} rows")

# COMMAND ----------

# MAGIC %md ## entitlements ← Entitlement

# COMMAND ----------

entitlements = (spark.table("bronze_sfdc_entitlement")
    .where(~F.col("IsDeleted"))
    .select(
        F.col("External_ID__c").alias("entitlement_id"),
        F.col("Contract_External_ID__c").alias("contract_id"),
        F.col("Product__c").alias("product_id"),
        F.col("Type").alias("entitlement_type"),
        F.col("Quantity_Entitled__c").alias("quantity_entitled"),
        F.col("Region_Restriction__c").alias("region_restriction"),
        F.col("StartDate").alias("start_date"),
        F.col("EndDate").alias("end_date"),
    ))
entitlements.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("entitlements")
print(f"entitlements: {spark.table('entitlements').count()} rows")

# COMMAND ----------

dbutils.notebook.exit(
    "OK: conformed bronze_sfdc_* → client_master, product_catalog, contracts_clm, entitlements")
