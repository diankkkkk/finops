# Databricks notebook source
# MAGIC %md
# MAGIC # Generate Cost Feeds — Raw Provider-Native Files
# MAGIC
# MAGIC Produces the **raw**, provider-native cost exports that a data-provider CFO org
# MAGIC would actually receive, and lands them as files in a UC Volume so the next step
# MAGIC (`01c_ingest_cost_feeds`) can ingest them with **Auto Loader** — mirroring a real
# MAGIC FinOps / TCO pipeline (land → ingest → normalize → join → serve).
# MAGIC
# MAGIC | Feed | Format | Layout | Realism notes |
# MAGIC |---|---|---|---|
# MAGIC | AWS Cost & Usage Report | Parquet file | `aws_cur/` | CUR column names, resource tags, ~15% untagged |
# MAGIC | Azure Cost Management export | CSV file | `azure_cost/` | Meter categories, `Tags` JSON string, some **EUR** |
# MAGIC | GCP Billing export | JSON file (ndjson) | `gcp_billing/` | `service.description`, `labels[]`, some **EUR** |
# MAGIC | Workday HCM (Lakeflow Connect, Beta) | Delta table | `bronze_workday_get_workers` | Native `Get_Workers` object; monthly roster snapshot, cost centers, base pay in local currency |
# MAGIC
# MAGIC The cloud billing feeds are genuine **file exports** (no managed billing connector), so they land
# MAGIC as files → Auto Loader. Workday is a **managed connector**, so it lands a native Delta object
# MAGIC directly (like Salesforce/NetSuite/ServiceNow) and is conformed by `01h_conform_workday`.
# MAGIC
# MAGIC Two small governance reference tables are written straight to bronze Delta:
# MAGIC `cost_center_map` (Workday cost center → product family + allocation method) and
# MAGIC `fx_rates` (month × currency → USD).
# MAGIC
# MAGIC Spark-native + deterministic (`rand(SEED)`); no Python row loops.

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("bronze_schema", "beacon_bronze")

CATALOG = dbutils.widgets.get("catalog")
BRONZE = dbutils.widgets.get("bronze_schema")
SEED = 20260603
DEMO_TODAY = "2026-06-01"
PERIOD_START = "2024-06-01"
VOLUME = "cost_feeds"
VOL_ROOT = f"/Volumes/{CATALOG}/{BRONZE}/{VOLUME}"

spark.sql(f"USE CATALOG `{CATALOG}`")
spark.sql(f"USE SCHEMA `{BRONZE}`")
spark.sql(f"CREATE VOLUME IF NOT EXISTS `{CATALOG}`.`{BRONZE}`.`{VOLUME}`")
print(f"Landing raw feeds under {VOL_ROOT}")

# COMMAND ----------

from pyspark.sql import functions as F
from pyspark.sql.window import Window

# Product families — must match product_catalog / cloud_costs family names exactly.
FAMILIES = [
    "Ratings Data Suite", "Company Intelligence", "Credit Risk Models",
    "ESG & Climate", "Economics & Research", "Compliance",
]
families_df = spark.createDataFrame([(f,) for f in FAMILIES], ["product_family"])

months_df = spark.sql(
    f"SELECT explode(sequence(date'{PERIOD_START}', date'{DEMO_TODAY}', interval 1 month)) AS month"
).withColumn("billing_period", F.date_format("month", "yyyy-MM"))

# Relative monthly spend weight per family (drives realistic cost magnitude per feed).
FAMILY_WEIGHT = {
    "Ratings Data Suite": 1.00, "Company Intelligence": 0.55, "Credit Risk Models": 0.85,
    "ESG & Climate": 0.45, "Economics & Research": 0.25, "Compliance": 0.35,
}
weight_df = spark.createDataFrame(list(FAMILY_WEIGHT.items()), ["product_family", "fam_weight"])

# COMMAND ----------

# MAGIC %md
# MAGIC ## FX rates (month × currency → USD)
# MAGIC Small reference table so silver can normalize EUR/GBP cloud + payroll costs to USD.

# COMMAND ----------

cur_rows = [("USD", 1.00), ("EUR", 1.08), ("GBP", 1.27)]
cur_df = spark.createDataFrame(cur_rows, ["currency", "base_rate"])
fx_rates = (months_df.select("month", "billing_period").crossJoin(cur_df)
            # small deterministic monthly drift so it looks like real FX, USD pinned to 1.0
            .withColumn("drift", F.when(F.col("currency") == "USD", F.lit(0.0))
                        .otherwise((F.rand(SEED + 1) - 0.5) * 0.04))
            .withColumn("usd_per_unit", F.round(F.col("base_rate") * (1 + F.col("drift")), 4))
            .select("month", "billing_period", "currency", "usd_per_unit"))
fx_rates.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("fx_rates")
print(f"fx_rates: {fx_rates.count()} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Cost-center map (Workday → product family)
# MAGIC Direct product-aligned engineering centers map 1:1 to a family; shared platform
# MAGIC centers allocate across all families by a driver (`revenue_share` or `headcount`).

# COMMAND ----------

cost_center_rows = [
    # cost_center, cost_center_name, product_family, allocation_method
    ("CC-1001", "Ratings Platform Engineering", "Ratings Data Suite", "direct"),
    ("CC-1002", "Company Intelligence Engineering", "Company Intelligence", "direct"),
    ("CC-1003", "Credit Risk Modeling", "Credit Risk Models", "direct"),
    ("CC-1004", "ESG & Climate Engineering", "ESG & Climate", "direct"),
    ("CC-1005", "Economics & Research Engineering", "Economics & Research", "direct"),
    ("CC-1006", "Compliance Engineering", "Compliance", "direct"),
    ("CC-2001", "Platform & Data Infrastructure", "SHARED", "revenue_share"),
    ("CC-2002", "SRE / Cloud Operations", "SHARED", "revenue_share"),
    ("CC-2003", "Content Operations", "SHARED", "headcount"),
    ("CC-2004", "Data Governance & Quality", "SHARED", "headcount"),
]
cost_center_map = spark.createDataFrame(
    cost_center_rows, ["cost_center", "cost_center_name", "product_family", "allocation_method"])
cost_center_map.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("cost_center_map")
print(f"cost_center_map: {cost_center_map.count()} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. AWS Cost & Usage Report (CUR) → Parquet
# MAGIC Grain: line item per family × service × region × month. ~15% of rows are emitted
# MAGIC with an **empty product tag** to exercise untagged-spend allocation downstream.

# COMMAND ----------

aws_services = spark.createDataFrame([
    ("AmazonEC2", "Compute", 0.42), ("AmazonRDS", "Compute", 0.14),
    ("AmazonS3", "Storage", 0.12), ("AmazonEKS", "Compute", 0.10),
    ("AWSDataTransfer", "Networking", 0.07), ("AmazonSageMaker", "ML", 0.09),
    ("AWSGlue", "Analytics", 0.06),
], ["line_item_product_code", "service_group", "svc_share"])
aws_regions = spark.createDataFrame(
    [("us-east-1", 0.55, "111122223333"), ("eu-west-1", 0.30, "444455556666"),
     ("ap-southeast-1", 0.15, "777788889999")],
    ["product_region", "region_share", "usage_account_id"])

AWS_BASELINE = 210000.0  # blended monthly AWS spend at family_weight = 1.0
aws = (families_df.join(weight_df, "product_family")
       .crossJoin(months_df).crossJoin(aws_regions).crossJoin(aws_services)
       .withColumn("yidx", (F.year("month") - 2024) * 12 + F.month("month") - 6)
       .withColumn("trend", 1.0 + 0.011 * F.col("yidx"))
       .withColumn("noise", F.rand(SEED + 10) * 0.12 + 0.94)
       .withColumn("unblended",
                   F.round(F.lit(AWS_BASELINE) * F.col("fam_weight") * F.col("region_share")
                           * F.col("svc_share") * F.col("trend") * F.col("noise"), 2))
       # ~15% of line items land without a product tag (realistic tag coverage gap)
       .withColumn("_tagged", F.rand(SEED + 11) > 0.15)
       .withColumn("resource_tags_user_product",
                   F.when(F.col("_tagged"), F.col("product_family")).otherwise(F.lit("")))
       .withColumn("line_item_usage_type",
                   F.concat_ws("-", F.col("product_region"), F.col("service_group")))
       .select(
           F.col("billing_period").alias("bill_billing_period_start_date"),
           "usage_account_id",
           "line_item_product_code",
           "line_item_usage_type",
           F.lit("Usage").alias("line_item_line_item_type"),
           F.col("product_region"),
           F.col("unblended").alias("line_item_unblended_cost"),
           F.lit("USD").alias("line_item_currency_code"),
           "resource_tags_user_product",
       ))
(aws.coalesce(4).write.mode("overwrite").parquet(f"{VOL_ROOT}/aws_cur"))
print(f"aws_cur: {aws.count()} line items → {VOL_ROOT}/aws_cur")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Azure Cost Management export → CSV
# MAGIC EU subscription billed in **EUR** (exercises FX normalization). `Tags` is a JSON
# MAGIC string as Azure emits it.

# COMMAND ----------

azure_meters = spark.createDataFrame([
    ("Virtual Machines", "Compute", 0.40), ("Azure SQL Database", "Compute", 0.16),
    ("Storage", "Storage", 0.14), ("Azure Kubernetes Service", "Compute", 0.12),
    ("Bandwidth", "Networking", 0.08), ("Azure Machine Learning", "ML", 0.10),
], ["meter_category", "service_group", "svc_share"])
azure_subs = spark.createDataFrame([
    ("sub-us-prod", "eastus", "USD", 0.60),
    ("sub-eu-prod", "westeurope", "EUR", 0.40),
], ["subscription_id", "resource_location", "currency", "sub_share"])

AZURE_BASELINE = 96000.0
azure = (families_df.join(weight_df, "product_family")
         .crossJoin(months_df).crossJoin(azure_subs).crossJoin(azure_meters)
         .withColumn("yidx", (F.year("month") - 2024) * 12 + F.month("month") - 6)
         .withColumn("trend", 1.0 + 0.010 * F.col("yidx"))
         .withColumn("noise", F.rand(SEED + 20) * 0.12 + 0.94)
         .withColumn("cost_native",
                     F.round(F.lit(AZURE_BASELINE) * F.col("fam_weight") * F.col("sub_share")
                             * F.col("svc_share") * F.col("trend") * F.col("noise"), 2))
         .withColumn("resource_group",
                     F.concat(F.lit("rg-"), F.lower(F.regexp_replace("product_family", "[^A-Za-z]", ""))))
         .withColumn("_tagged", F.rand(SEED + 21) > 0.12)
         .withColumn("Tags",
                     F.when(F.col("_tagged"),
                            F.concat(F.lit('{"product":"'), F.col("product_family"), F.lit('"}')))
                     .otherwise(F.lit("{}")))
         .select(
             F.col("billing_period").alias("BillingPeriod"),
             F.col("subscription_id").alias("SubscriptionId"),
             F.col("resource_group").alias("ResourceGroup"),
             F.col("meter_category").alias("MeterCategory"),
             F.col("resource_location").alias("ResourceLocation"),
             F.col("cost_native").alias("CostInBillingCurrency"),
             F.col("currency").alias("Currency"),
             "Tags",
         ))
(azure.coalesce(3).write.mode("overwrite").option("header", "true").csv(f"{VOL_ROOT}/azure_cost"))
print(f"azure_cost: {azure.count()} rows → {VOL_ROOT}/azure_cost")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. GCP Billing export → JSON (newline-delimited)
# MAGIC `labels` emitted as a JSON array of {key,value} like the real export; some spend
# MAGIC billed in **EUR**.

# COMMAND ----------

gcp_services = spark.createDataFrame([
    ("Compute Engine", "Compute", 0.44), ("Cloud SQL", "Compute", 0.14),
    ("Cloud Storage", "Storage", 0.13), ("Google Kubernetes Engine", "Compute", 0.11),
    ("BigQuery", "Analytics", 0.10), ("Vertex AI", "ML", 0.08),
], ["service_description", "service_group", "svc_share"])
gcp_locs = spark.createDataFrame([
    ("us-central1", "USD", 0.65), ("europe-west1", "EUR", 0.35),
], ["location_region", "currency", "loc_share"])

GCP_BASELINE = 72000.0
gcp = (families_df.join(weight_df, "product_family")
       .crossJoin(months_df).crossJoin(gcp_locs).crossJoin(gcp_services)
       .withColumn("yidx", (F.year("month") - 2024) * 12 + F.month("month") - 6)
       .withColumn("trend", 1.0 + 0.013 * F.col("yidx"))
       .withColumn("noise", F.rand(SEED + 30) * 0.12 + 0.94)
       .withColumn("cost_native",
                   F.round(F.lit(GCP_BASELINE) * F.col("fam_weight") * F.col("loc_share")
                           * F.col("svc_share") * F.col("trend") * F.col("noise"), 2))
       .withColumn("sku_description",
                   F.concat(F.col("service_description"), F.lit(" – "), F.col("service_group"), F.lit(" usage")))
       .withColumn("_tagged", F.rand(SEED + 31) > 0.14)
       # labels as JSON array of {key,value}; empty array when untagged
       .withColumn("labels",
                   F.when(F.col("_tagged"),
                          F.concat(F.lit('[{"key":"product","value":"'), F.col("product_family"),
                                   F.lit('"}]')))
                   .otherwise(F.lit("[]")))
       .select(
           F.lit("01AB23-CD45EF-6789GH").alias("billing_account_id"),
           F.col("billing_period").alias("invoice_month"),
           F.col("service_description").alias("service_description"),
           "sku_description",
           F.col("location_region").alias("location_region"),
           F.col("cost_native").alias("cost"),
           F.col("currency").alias("currency"),
           "labels",
       ))
(gcp.coalesce(3).write.mode("overwrite").json(f"{VOL_ROOT}/gcp_billing"))
print(f"gcp_billing: {gcp.count()} rows → {VOL_ROOT}/gcp_billing")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Workday HCM (Lakeflow Connect shape) → `bronze_workday_get_workers`
# MAGIC The **Workday HCM Lakeflow Connector** (Beta) ingests via Workday API domains (e.g.
# MAGIC `Get_Workers`), landing native-schema Delta tables — NOT files. We reproduce a native
# MAGIC `Get_Workers`-style worker roster here as `bronze_workday_get_workers` (one snapshot row per
# MAGIC worker × period, Workday field names); `01h_conform_workday` conforms it back to the canonical
# MAGIC `bronze_workday_workers` schema the DLT pipeline reads. One roster snapshot per month; headcount
# MAGIC grows over the window; base pay in local currency (USD/EUR/GBP). Fully-loaded cost is derived
# MAGIC downstream from base × benefits × FTE.

# COMMAND ----------

# ~320 workers spread across the 10 cost centers with location-driven currency.
N_WORKERS = 320
cc_alloc = spark.createDataFrame([
    ("CC-1001", 0.16), ("CC-1002", 0.10), ("CC-1003", 0.15), ("CC-1004", 0.09),
    ("CC-1005", 0.06), ("CC-1006", 0.07), ("CC-2001", 0.13), ("CC-2002", 0.10),
    ("CC-2003", 0.08), ("CC-2004", 0.06),
], ["cost_center", "cc_share"])
# cumulative bounds for bucketing a uniform draw into cost centers
w = Window.orderBy("cost_center")
cc_bounds = (cc_alloc
             .withColumn("hi", F.sum("cc_share").over(w))
             .withColumn("lo", F.col("hi") - F.col("cc_share")))

locations = spark.createDataFrame([
    ("New York, US", "USD", 0.34, 165000.0), ("London, UK", "GBP", 0.22, 98000.0),
    ("Frankfurt, DE", "EUR", 0.18, 92000.0), ("Bengaluru, IN", "USD", 0.16, 52000.0),
    ("Toronto, CA", "USD", 0.10, 118000.0),
], ["location", "currency", "loc_share", "loc_base"])
loc_w = Window.orderBy("location")
loc_bounds = (locations
              .withColumn("hi", F.sum("loc_share").over(loc_w))
              .withColumn("lo", F.col("hi") - F.col("loc_share")))

job_families = spark.createDataFrame([
    ("Software Engineering", 1.00), ("Data Engineering", 1.02), ("Site Reliability", 1.08),
    ("Data Science", 1.12), ("Content Operations", 0.72), ("Product Management", 1.20),
], ["job_family", "pay_factor"])
jf_w = Window.orderBy("job_family")
jf_bounds = (job_families
             .withColumn("hi", (F.sum(F.lit(1)).over(jf_w)) / job_families.count())
             .withColumn("lo", F.col("hi") - F.lit(1.0) / job_families.count()))

workers = (spark.range(N_WORKERS).withColumnRenamed("id", "wnum")
           .withColumn("worker_id", F.format_string("WD%05d", F.col("wnum") + F.lit(100001)))
           .withColumn("u_cc", F.rand(SEED + 40))
           .withColumn("u_loc", F.rand(SEED + 41))
           .withColumn("u_jf", F.rand(SEED + 42))
           .withColumn("u_fte", F.rand(SEED + 43))
           .withColumn("u_pay", F.rand(SEED + 44))
           .withColumn("hire_offset_mo", (F.rand(SEED + 45) * 60).cast("int"))  # hired up to 5y before window end
           )
workers = (workers
           .join(F.broadcast(cc_bounds), (F.col("u_cc") >= F.col("lo")) & (F.col("u_cc") < F.col("hi")), "left")
           .drop("lo", "hi", "cc_share")
           .join(F.broadcast(loc_bounds), (F.col("u_loc") >= F.col("lo")) & (F.col("u_loc") < F.col("hi")), "left")
           .drop("lo", "hi", "loc_share")
           .join(F.broadcast(jf_bounds), (F.col("u_jf") >= F.col("lo")) & (F.col("u_jf") < F.col("hi")), "left")
           .drop("lo", "hi")
           .fillna({"cost_center": "CC-2001", "location": "New York, US", "currency": "USD",
                    "loc_base": 165000.0, "job_family": "Software Engineering", "pay_factor": 1.0})
           .withColumn("fte", F.when(F.col("u_fte") > 0.92, F.lit(0.5)).otherwise(F.lit(1.0)))
           .withColumn("annual_base_pay",
                       F.round(F.col("loc_base") * F.col("pay_factor") * (0.8 + F.col("u_pay") * 0.5), 0))
           .withColumn("benefits_load_pct", F.lit(0.28))
           .withColumn("hire_date",
                       F.date_format(F.add_months(F.lit(DEMO_TODAY), -F.col("hire_offset_mo")), "yyyy-MM-dd"))
           .withColumn("worker_type", F.when(F.col("fte") < 1.0, F.lit("Part time")).otherwise(F.lit("Regular")))
           .withColumn("legal_name", F.concat(F.lit("Worker "), F.col("worker_id")))
           .select("worker_id", "legal_name", "cost_center", "job_family", "location",
                   "currency", "fte", "annual_base_pay", "benefits_load_pct",
                   "worker_type", "hire_date"))

# Monthly snapshot: a worker appears in month M if hired on/before M. Headcount therefore
# grows toward N_WORKERS over the window — a realistic Workday period extract.
snapshots = (workers.crossJoin(months_df.select("month", "billing_period"))
             .where(F.col("hire_date") <= F.date_format("month", "yyyy-MM-dd"))
             .withColumn("snapshot_period", F.col("billing_period"))
             .drop("month", "billing_period"))

# Land native Workday Get_Workers-style object (Delta, connector shape). Field names mirror the
# Workday HCM connector output; conform (01h) renames these back to the canonical worker schema.
# One canonical column per native field → byte-identical round-trip.
workday_get_workers = (snapshots.select(
        F.col("worker_id").alias("Worker_ID"),
        F.col("legal_name").alias("Legal_Name"),
        F.col("cost_center").alias("Cost_Center_ID"),
        F.col("job_family").alias("Job_Family"),
        F.col("location").alias("Location"),
        F.col("currency").alias("Currency"),
        F.col("fte").alias("FTE"),
        F.col("annual_base_pay").alias("Annual_Base_Pay_Amount"),
        F.col("benefits_load_pct").alias("Benefits_Load_Percent"),
        F.col("worker_type").alias("Worker_Type"),
        F.col("hire_date").alias("Hire_Date"),
        F.col("snapshot_period").alias("Effective_Period"),
        # native/audit flavor (ignored by conform)
        F.lit("Active").alias("Position_Status"),
        F.concat(F.lit("Beacon Data Group"), F.lit(" — Global")).alias("Company"),
    ))
workday_get_workers.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("bronze_workday_get_workers")
print(f"bronze_workday_get_workers: {spark.table('bronze_workday_get_workers').count()} worker-months")

# COMMAND ----------

# MAGIC %md ## Verify landed cloud files (Workday now lands as a Delta connector object)

# COMMAND ----------

for sub in ("aws_cur", "azure_cost", "gcp_billing"):
    n = len(dbutils.fs.ls(f"{VOL_ROOT}/{sub}"))
    print(f"  {sub:12s}: {n} files")

dbutils.notebook.exit(
    f"OK: cloud file feeds landed in {VOL_ROOT}; bronze_workday_get_workers, fx_rates, cost_center_map in {BRONZE}")
