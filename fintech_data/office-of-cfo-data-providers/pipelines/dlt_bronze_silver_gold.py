# Databricks notebook source
# MAGIC %md
# MAGIC # DLT — Bronze → Silver → Gold
# MAGIC
# MAGIC Reads bronze tables produced by `01_generate_synthetic_data.py` and the Auto Loader
# MAGIC cost feeds from `01c_ingest_cost_feeds.py`, builds intermediate silver views, and
# MAGIC materializes gold tables consumed by the app, Genie spaces, and the Lakeview dashboard.
# MAGIC
# MAGIC **Silver layer:** in-memory `@dlt.view` (visible in UC lineage; not persisted)
# MAGIC
# MAGIC **Gold tables:**
# MAGIC
# MAGIC | Table | Grain | Used by |
# MAGIC |---|---|---|
# MAGIC | `product_pl_monthly` | product × month × region | Scene 1, Product P&L Genie, Dashboard p1 |
# MAGIC | `product_tco_monthly` | product × month | Scene 1 (TCO), Product P&L Genie |
# MAGIC | `usage_vs_entitlement` | client × product × month | Scene 2, Usage Genie, Dashboard p2 |
# MAGIC | `client_profitability` | client (trailing-12-months) | Scene 4, Renewal Genie, Dashboard p3 |
# MAGIC | `vendor_margin_attribution` | vendor × month | Scene 3, Product P&L Genie, Dashboard p1 |
# MAGIC
# MAGIC **TCO cost stack:** content (vendor) + cloud (AWS/Azure/GCP, unified from the three
# MAGIC native billing feeds) + personnel (Workday, fully-loaded). Gross margin = revenue −
# MAGIC content − cloud; operating (fully-loaded) margin also subtracts personnel.

# COMMAND ----------

import dlt
from pyspark.sql import functions as F
from pyspark.sql.window import Window

# DLT pipeline configuration variables (set in resources/dlt_pipeline.yml)
BRONZE_CATALOG = spark.conf.get("bronze_catalog")
BRONZE = spark.conf.get("bronze_schema")

def br(table: str) -> str:
    return f"`{BRONZE_CATALOG}`.`{BRONZE}`.`{table}`"

# Tunable magnitude scales (mirror the content-cost realism scale pattern). Cloud keeps the
# gross-margin story near Beacon's ~74.5%; personnel sizes the fully-loaded margin gap.
CLOUD_TCO_SCALE = 1.55
PERSONNEL_TCO_SCALE = 1.00

# Products flagged `Legacy On-Prem` in the catalog carry a heavy self-managed infrastructure +
# ops burden. We model it as an explicit on-prem infra cost sized to pull their fully-loaded
# operating margin down to LEGACY_TARGET_OM, so the P&L driver is unmistakably infrastructure
# (not content) — the signal behind the technology-modernization narrative.
LEGACY_TARGET_OM = 0.04

# COMMAND ----------

# MAGIC %md
# MAGIC ## Silver views — cleansed, joined, monthly grain

# COMMAND ----------

@dlt.view(comment="API gateway logs aggregated to client × product × month.")
def silver_api_usage_monthly():
    return (
        spark.read.table(br("api_gateway_logs"))
        .withColumn("month", F.date_trunc("month", F.col("timestamp")).cast("date"))
        .groupBy("client_id", "product_id", "month")
        .agg(
            F.count("*").alias("total_calls"),
            F.sum(F.when(F.col("response_status_code") == 200, 1).otherwise(0)).alias("successful_calls"),
            F.sum(F.when(~F.col("entitlement_check_passed"), 1).otherwise(0)).alias("blocked_overage_calls"),
            F.avg("latency_ms").alias("avg_latency_ms"),
        )
    )


@dlt.view(comment="Monthly entitlement cap per client × product, derived from active contracts. Entitlement scaled to bring it into the same order of magnitude as observed call volume (so the gold layer has a realistic mix of overage / under-utilization rather than all-zero utilization).")
def silver_entitlement_monthly():
    # contracts_clm.api_calls_entitled_monthly was generated as seats × thousands —
    # 3-4 orders of magnitude above the per-call row volume Spark generates for the
    # demo (actual_calls avg ~18). With 1/1000 scale entitlement stays well above
    # actual usage and utilization is uniformly low. Using 0.0002 puts entitlement
    # in the 11-720 range (avg ~140) so the natural variance of actual_calls (0-45)
    # produces a realistic mix of Overage / Normal / Under-utilized cases at gold.
    ENTITLEMENT_SCALE_FACTOR = 0.0002

    contracts = spark.read.table(br("contracts_clm"))
    months = (spark.read.table(br("gl_revenue"))
              .select("revenue_month").distinct()
              .withColumnRenamed("revenue_month", "month"))
    return (
        contracts.alias("c").crossJoin(months.alias("m"))
        .where("m.month BETWEEN c.contract_start AND c.contract_end")
        .select(
            F.col("c.client_id"),
            F.col("c.product_id"),
            F.col("c.contract_id"),
            F.col("m.month"),
            F.greatest(F.lit(1),
                       (F.col("c.api_calls_entitled_monthly")
                        * F.lit(ENTITLEMENT_SCALE_FACTOR)).cast("long")
                      ).alias("entitled_calls"),
            F.col("c.seats_licensed"),
            F.col("c.annual_contract_value_usd"),
            F.col("c.price_model"),
            F.col("c.renewal_status"),
        )
    )


@dlt.view(comment="Recognized revenue at client × product × month grain.")
def silver_revenue_monthly():
    return (
        spark.read.table(br("gl_revenue"))
        .groupBy("client_id", "product_id", "revenue_month")
        .agg(F.sum("recognized_revenue_usd").alias("revenue_usd"))
        .withColumnRenamed("revenue_month", "month")
    )


@dlt.view(comment="Content vendor cost rolled up to product_family × month. Scaled to bring TTM gross margin in line with Beacon Data Group' ~74.5% reported margin (originally bronze data produced ~92% margin which was too high for a data-provider P&L).")
def silver_content_cost_family_monthly():
    # Target gross margin = 74.5% → COGS = 25.5% of revenue. Original bronze produced
    # content + infra cost at ~7.7% of revenue, so total COGS needs a 3.31× scale.
    # Applied here in DLT (vs regenerating bronze) so the synthetic vendor catalog and
    # GlobalMarket/IndexCo shock patterns are preserved exactly — only the magnitude shifts.
    COST_REALISM_SCALE = 3.31
    return (
        spark.read.table(br("vendor_content_costs"))
        .groupBy("product_family_affected", "billing_month")
        .agg(F.sum("cost_usd").alias("content_cost_raw"))
        .withColumn("content_cost_usd", F.col("content_cost_raw") * F.lit(COST_REALISM_SCALE))
        .drop("content_cost_raw")
        .withColumnRenamed("product_family_affected", "product_family")
        .withColumnRenamed("billing_month", "month")
    )


# COMMAND ----------

# MAGIC %md
# MAGIC ## Silver — multi-cloud cost unification (AWS + Azure + GCP)
# MAGIC Normalizes the three provider-native billing feeds into one FOCUS-like schema:
# MAGIC currency-convert to USD via `fx_rates`, resolve the product tag/label (empty →
# MAGIC `Unallocated`), and stamp the provider. Untagged spend is allocated to families
# MAGIC downstream by each provider/month's tagged-cost share.

# COMMAND ----------

@dlt.view(comment="AWS + Azure + GCP billing normalized to one row-per-line-item schema: provider, month, service, product_family (Unallocated if untagged), native cost, currency, USD cost.")
def silver_cloud_cost_unified():
    fx = spark.read.table(br("fx_rates")).select(
        F.col("billing_period").alias("bp7"), "currency", "usd_per_unit")

    # AWS CUR — already USD
    aws = (spark.read.table(br("bronze_aws_cur"))
           .select(
               F.lit("AWS").alias("provider"),
               F.col("bill_billing_period_start_date").alias("billing_period"),
               F.col("line_item_product_code").alias("service"),
               F.col("product_region").alias("region"),
               F.when(F.trim(F.coalesce(F.col("resource_tags_user_product"), F.lit(""))) == "",
                      F.lit("Unallocated"))
                .otherwise(F.col("resource_tags_user_product")).alias("product_family"),
               F.col("line_item_unblended_cost").cast("double").alias("cost_native"),
               F.lit("USD").alias("currency")))

    # Azure — Tags JSON string, currency may be EUR
    azure = (spark.read.table(br("bronze_azure_cost"))
             .withColumn("tag_family", F.get_json_object("Tags", "$.product"))
             .select(
                 F.lit("Azure").alias("provider"),
                 F.col("BillingPeriod").alias("billing_period"),
                 F.col("MeterCategory").alias("service"),
                 F.col("ResourceLocation").alias("region"),
                 F.coalesce(F.col("tag_family"), F.lit("Unallocated")).alias("product_family"),
                 F.col("CostInBillingCurrency").cast("double").alias("cost_native"),
                 F.col("Currency").alias("currency")))

    # GCP — labels is a JSON array of {key,value}
    gcp = (spark.read.table(br("bronze_gcp_billing"))
           .withColumn("lbl", F.from_json("labels", "array<struct<key:string,value:string>>"))
           .withColumn("tag_family",
                       F.expr("try_element_at(filter(lbl, x -> x.key = 'product'), 1).value"))
           .select(
               F.lit("GCP").alias("provider"),
               F.col("invoice_month").alias("billing_period"),
               F.col("service_description").alias("service"),
               F.col("location_region").alias("region"),
               F.coalesce(F.col("tag_family"), F.lit("Unallocated")).alias("product_family"),
               F.col("cost").cast("double").alias("cost_native"),
               F.col("currency").alias("currency")))

    # Normalize billing period to a 7-char "yyyy-MM" key — robust to feeds whose reader
    # inferred a full date (e.g. CSV → "2024-06-01") vs. a "yyyy-MM" string.
    unified = (aws.unionByName(azure).unionByName(gcp)
               .withColumn("bp7", F.substring(F.col("billing_period").cast("string"), 1, 7)))

    # Normalize each provider's raw service name into a cross-cloud service category.
    sg = (F.when(F.col("service").isin(
                    "AmazonEC2", "AmazonEKS", "Virtual Machines",
                    "Azure Kubernetes Service", "Compute Engine", "Google Kubernetes Engine"), "Compute")
          .when(F.col("service").isin("AmazonS3", "Storage", "Cloud Storage"), "Storage")
          .when(F.col("service").isin("AWSDataTransfer", "Bandwidth"), "Networking")
          .when(F.col("service").isin("AmazonRDS", "Azure SQL Database", "Cloud SQL"), "Database")
          .when(F.col("service").isin("AWSGlue", "BigQuery"), "Analytics")
          .when(F.col("service").isin("AmazonSageMaker", "Azure Machine Learning", "Vertex AI"), "ML")
          .otherwise("Other"))

    return (unified
            .join(fx, on=["bp7", "currency"], how="left")
            .withColumn("usd_per_unit", F.coalesce(F.col("usd_per_unit"), F.lit(1.0)))
            .withColumn("month", F.to_date(F.concat(F.col("bp7"), F.lit("-01"))))
            .withColumn("service_group", sg)
            .withColumn("cost_usd", F.round(F.col("cost_native") * F.col("usd_per_unit"), 2))
            .select("provider", "month", "service", "service_group", "region",
                    "product_family", "cost_native", "currency", "cost_usd"))


@dlt.view(comment="Cloud cost by provider × service_group × product_family × month. Untagged (Unallocated) spend for each provider/month is redistributed across the tagged (service × family) cells by their share of that provider/month's tagged cost, then scaled by CLOUD_TCO_SCALE.")
def silver_cloud_cost_provider_service_family_monthly():
    u = dlt.read("silver_cloud_cost_unified")

    tagged = (u.where(F.col("product_family") != "Unallocated")
              .groupBy("provider", "month", "service_group", "product_family")
              .agg(F.sum("cost_usd").alias("tagged_usd")))
    untagged = (u.where(F.col("product_family") == "Unallocated")
                .groupBy("provider", "month")
                .agg(F.sum("cost_usd").alias("untagged_usd")))

    prov_month_total = Window.partitionBy("provider", "month")
    return (tagged
            .withColumn("prov_month_tagged", F.sum("tagged_usd").over(prov_month_total))
            .join(untagged, on=["provider", "month"], how="left")
            .fillna(0.0, ["untagged_usd"])
            .withColumn("share",
                        F.when(F.col("prov_month_tagged") > 0,
                               F.col("tagged_usd") / F.col("prov_month_tagged")).otherwise(F.lit(0.0)))
            .withColumn("cost_usd",
                        (F.col("tagged_usd") + F.col("untagged_usd") * F.col("share")) * F.lit(CLOUD_TCO_SCALE))
            .select("provider", "month", "service_group", "product_family",
                    F.round("cost_usd", 2).alias("cost_usd")))


@dlt.view(comment="Cloud cost by provider × product_family × month (rollup over service_group). Keeps gross margin near Beacon's ~74.5%.")
def silver_cloud_cost_provider_family_monthly():
    return (dlt.read("silver_cloud_cost_provider_service_family_monthly")
            .groupBy("provider", "month", "product_family")
            .agg(F.sum("cost_usd").alias("cost_usd")))


@dlt.view(comment="Total cloud infra cost per product_family × month (sum of AWS+Azure+GCP). Replaces the legacy single-cloud cloud_costs source for TCO.")
def silver_infra_cost_family_monthly():
    return (dlt.read("silver_cloud_cost_provider_family_monthly")
            .groupBy("product_family", "month")
            .agg(F.sum("cost_usd").alias("infra_cost_usd")))


# COMMAND ----------

# MAGIC %md
# MAGIC ## Silver — Workday personnel cost
# MAGIC Fully-loaded monthly cost per worker = base/12 × (1 + benefits) × FTE, converted to
# MAGIC USD. Direct engineering cost centers map 1:1 to a family; shared platform centers
# MAGIC allocate across families by revenue share (Platform/SRE) or by direct headcount
# MAGIC share (Content Ops / Data Governance).

# COMMAND ----------

@dlt.view(comment="Personnel cost + FTE per cost_center × product_family × month. Direct engineering centers map to one family; shared platform centers are spread across families by revenue share (Platform/SRE) or direct-headcount share (Content Ops / Data Governance). Rolls up to silver_personnel_cost_family_monthly and powers the product drill-down.")
def silver_personnel_cost_center_family_monthly():
    fx = spark.read.table(br("fx_rates")).select(
        F.col("billing_period").alias("fx_period"),
        F.col("currency").alias("fx_currency"),
        "usd_per_unit")
    ccmap = spark.read.table(br("cost_center_map"))

    workers = (spark.read.table(br("bronze_workday_workers"))
               .withColumn("bp7", F.substring(F.col("snapshot_period").cast("string"), 1, 7))
               .withColumn("month", F.to_date(F.concat(F.col("bp7"), F.lit("-01"))))
               .join(fx, (F.col("bp7") == F.col("fx_period")) & (F.col("currency") == F.col("fx_currency")), "left")
               .withColumn("usd_per_unit", F.coalesce(F.col("usd_per_unit"), F.lit(1.0)))
               .withColumn("loaded_cost_usd",
                           (F.col("annual_base_pay") / F.lit(12.0))
                           * (F.lit(1.0) + F.col("benefits_load_pct"))
                           * F.col("fte") * F.col("usd_per_unit") * F.lit(PERSONNEL_TCO_SCALE))
               .join(ccmap.select("cost_center", "cost_center_name", "product_family", "allocation_method"),
                     on="cost_center", how="left"))

    # Family revenue share (for the revenue_share shared pools)
    products = spark.read.table(br("product_catalog")).select("product_id", "product_family")
    rev_fam = (dlt.read("silver_revenue_monthly").join(products, on="product_id", how="left")
               .groupBy("product_family", "month")
               .agg(F.sum("revenue_usd").alias("fam_rev")))
    rev_tot = Window.partitionBy("month")
    rev_share = (rev_fam
                 .withColumn("month_rev", F.sum("fam_rev").over(rev_tot))
                 .withColumn("rev_share", F.when(F.col("month_rev") > 0, F.col("fam_rev") / F.col("month_rev")).otherwise(F.lit(0.0)))
                 .select("product_family", "month", "rev_share"))

    # 1) Direct cost centers → their own family
    direct = (workers.where(F.col("product_family") != "SHARED")
              .groupBy("cost_center", "cost_center_name", "product_family", "month")
              .agg(F.sum("loaded_cost_usd").alias("cost_usd"), F.sum("fte").alias("fte")))

    # Direct-headcount share (for the headcount shared pools)
    hc_tot = Window.partitionBy("month")
    hc_share = (direct.groupBy("product_family", "month").agg(F.sum("fte").alias("fam_fte"))
                .withColumn("month_fte", F.sum("fam_fte").over(hc_tot))
                .withColumn("hc_share", F.when(F.col("month_fte") > 0, F.col("fam_fte") / F.col("month_fte")).otherwise(F.lit(0.0)))
                .select("product_family", "month", "hc_share"))

    # 2) Shared pools per cost_center × month, expanded across families by the right driver
    shared = (workers.where(F.col("product_family") == "SHARED")
              .groupBy("cost_center", "cost_center_name", "allocation_method", "month")
              .agg(F.sum("loaded_cost_usd").alias("pool_cost"), F.sum("fte").alias("pool_fte")))
    shared_rev = (shared.where(F.col("allocation_method") == "revenue_share")
                  .join(rev_share, on="month", how="inner")
                  .select("cost_center", "cost_center_name", "product_family", "month",
                          (F.col("pool_cost") * F.col("rev_share")).alias("cost_usd"),
                          (F.col("pool_fte") * F.col("rev_share")).alias("fte")))
    shared_hc = (shared.where(F.col("allocation_method") == "headcount")
                 .join(hc_share, on="month", how="inner")
                 .select("cost_center", "cost_center_name", "product_family", "month",
                         (F.col("pool_cost") * F.col("hc_share")).alias("cost_usd"),
                         (F.col("pool_fte") * F.col("hc_share")).alias("fte")))

    return direct.unionByName(shared_rev).unionByName(shared_hc)


@dlt.view(comment="Fully-loaded personnel cost and allocated FTE per product_family × month (rollup of the cost-center detail).")
def silver_personnel_cost_family_monthly():
    return (dlt.read("silver_personnel_cost_center_family_monthly")
            .groupBy("product_family", "month")
            .agg(F.round(F.sum("cost_usd"), 2).alias("personnel_cost_usd"),
                 F.round(F.sum("fte"), 2).alias("personnel_fte")))


@dlt.view(comment="Revenue share of each product within its product_family by month — used to allocate family-level costs to individual products.")
def silver_product_revenue_share():
    products = spark.read.table(br("product_catalog"))
    revenue = dlt.read("silver_revenue_monthly").alias("r").join(
        products.select("product_id", "product_family").alias("p"),
        on="product_id", how="inner",
    )
    by_product = (revenue.groupBy("product_id", "product_family", "month")
                  .agg(F.sum("revenue_usd").alias("product_revenue_usd")))
    fam_window = Window.partitionBy("product_family", "month")
    return (by_product
            .withColumn("family_revenue_usd", F.sum("product_revenue_usd").over(fam_window))
            .withColumn(
                "product_revenue_share",
                F.when(F.col("family_revenue_usd") > 0,
                       F.col("product_revenue_usd") / F.col("family_revenue_usd"))
                .otherwise(F.lit(0.0))
            )
            .select("product_id", "product_family", "month",
                    "product_revenue_usd", "family_revenue_usd", "product_revenue_share"))


# COMMAND ----------

# MAGIC %md
# MAGIC ## Gold tables

# COMMAND ----------

@dlt.table(
    name="product_pl_monthly",
    comment="Product-level P&L by month × region — revenue, allocated content/cloud (AWS+Azure+GCP)/personnel cost, gross margin (content+cloud) and operating margin (fully-loaded incl. personnel).",
    table_properties={"quality": "gold"},
)
@dlt.expect_or_fail("nonneg_revenue", "revenue_usd >= 0")
@dlt.expect("plausible_margin_pct", "gross_margin_pct BETWEEN -1.0 AND 1.0")
def product_pl_monthly():
    products = spark.read.table(br("product_catalog"))
    clients = spark.read.table(br("client_master")).select("client_id", "region")

    # Revenue at product × month × region grain (join with client region)
    rev = (spark.read.table(br("gl_revenue"))
           .join(clients, on="client_id", how="left")
           .groupBy("product_id", "revenue_month", "region")
           .agg(F.sum("recognized_revenue_usd").alias("revenue_usd"))
           .withColumnRenamed("revenue_month", "month"))

    share = dlt.read("silver_product_revenue_share")

    def alloc(family_view, value_col, out_col):
        return (family_view
                .join(share, on=["product_family", "month"], how="inner")
                .withColumn(out_col, F.col(value_col) * F.col("product_revenue_share"))
                .select("product_id", "month", out_col))

    content_cost = alloc(dlt.read("silver_content_cost_family_monthly"),
                         "content_cost_usd", "content_cost_alloc")
    personnel_cost = alloc(dlt.read("silver_personnel_cost_family_monthly"),
                           "personnel_cost_usd", "personnel_cost_alloc")

    # Per-provider cloud allocation (pivot providers to columns)
    cloud_pf = dlt.read("silver_cloud_cost_provider_family_monthly")
    cloud_prod = (cloud_pf.join(share, on=["product_family", "month"], how="inner")
                  .withColumn("cost_alloc", F.col("cost_usd") * F.col("product_revenue_share"))
                  .groupBy("product_id", "month")
                  .pivot("provider", ["AWS", "Azure", "GCP"])
                  .agg(F.sum("cost_alloc"))
                  .withColumnRenamed("AWS", "cloud_cost_aws_alloc")
                  .withColumnRenamed("Azure", "cloud_cost_azure_alloc")
                  .withColumnRenamed("GCP", "cloud_cost_gcp_alloc")
                  .fillna(0.0, ["cloud_cost_aws_alloc", "cloud_cost_azure_alloc", "cloud_cost_gcp_alloc"]))

    # Region split: prorate product-level cost by region's share of product revenue that month
    rev_with_region_share = (rev
        .withColumn("region_product_total_window",
                    F.sum("revenue_usd").over(Window.partitionBy("product_id", "month")))
        .withColumn("region_share",
                    F.when(F.col("region_product_total_window") > 0,
                           F.col("revenue_usd") / F.col("region_product_total_window"))
                    .otherwise(F.lit(0.0)))
        .drop("region_product_total_window"))

    joined = (rev_with_region_share
              .join(content_cost, on=["product_id", "month"], how="left")
              .join(cloud_prod, on=["product_id", "month"], how="left")
              .join(personnel_cost, on=["product_id", "month"], how="left")
              .fillna(0.0, ["content_cost_alloc", "cloud_cost_aws_alloc", "cloud_cost_azure_alloc",
                            "cloud_cost_gcp_alloc", "personnel_cost_alloc"])
              .withColumn("content_cost_usd", F.col("content_cost_alloc") * F.col("region_share"))
              .withColumn("cloud_cost_aws_usd", F.col("cloud_cost_aws_alloc") * F.col("region_share"))
              .withColumn("cloud_cost_azure_usd", F.col("cloud_cost_azure_alloc") * F.col("region_share"))
              .withColumn("cloud_cost_gcp_usd", F.col("cloud_cost_gcp_alloc") * F.col("region_share"))
              .withColumn("personnel_cost_usd", F.col("personnel_cost_alloc") * F.col("region_share"))
              # Base cloud (AWS+Azure+GCP) before any legacy hosting burden.
              .withColumn("cloud_cost_base_usd",
                          F.col("cloud_cost_aws_usd") + F.col("cloud_cost_azure_usd") + F.col("cloud_cost_gcp_usd"))
              # Legacy on-prem products carry a heavy, un-modernized hosting footprint. We size an
              # `onprem_cost_usd` burden to pull their fully-loaded operating margin down to
              # LEGACY_TARGET_OM, then FOLD it into the cloud provider columns (prorated by each
              # provider's existing share; all to AWS if a product has no base cloud). This keeps
              # cloud_cost_usd == AWS+Azure+GCP so the Scene 1 provider mix / waterfall / TCO all
              # reconcile, while `onprem_cost_usd` + `hosting_model` stay as explicit signals the
              # copilot can name for the modernization pitch. Cloud-native products get no burden.
              .join(products.select("product_id", "hosting_model"), on="product_id", how="left")
              .withColumn("_base_op_margin",
                          F.col("revenue_usd") - F.col("content_cost_usd")
                          - F.col("cloud_cost_base_usd") - F.col("personnel_cost_usd"))
              .withColumn("onprem_cost_usd",
                          F.when(F.col("hosting_model") == "Legacy On-Prem",
                                 F.greatest(F.lit(0.0),
                                            F.col("_base_op_margin") - F.lit(LEGACY_TARGET_OM) * F.col("revenue_usd")))
                           .otherwise(F.lit(0.0)))
              .withColumn("_aws_frac",
                          F.when(F.col("cloud_cost_base_usd") > 0,
                                 F.col("cloud_cost_aws_usd") / F.col("cloud_cost_base_usd")).otherwise(F.lit(1.0)))
              .withColumn("_azure_frac",
                          F.when(F.col("cloud_cost_base_usd") > 0,
                                 F.col("cloud_cost_azure_usd") / F.col("cloud_cost_base_usd")).otherwise(F.lit(0.0)))
              .withColumn("_gcp_frac",
                          F.when(F.col("cloud_cost_base_usd") > 0,
                                 F.col("cloud_cost_gcp_usd") / F.col("cloud_cost_base_usd")).otherwise(F.lit(0.0)))
              .withColumn("cloud_cost_aws_usd",
                          F.col("cloud_cost_aws_usd") + F.col("onprem_cost_usd") * F.col("_aws_frac"))
              .withColumn("cloud_cost_azure_usd",
                          F.col("cloud_cost_azure_usd") + F.col("onprem_cost_usd") * F.col("_azure_frac"))
              .withColumn("cloud_cost_gcp_usd",
                          F.col("cloud_cost_gcp_usd") + F.col("onprem_cost_usd") * F.col("_gcp_frac"))
              .withColumn("cloud_cost_usd",
                          F.col("cloud_cost_aws_usd") + F.col("cloud_cost_azure_usd") + F.col("cloud_cost_gcp_usd"))
              # infra_cost_usd retained (== total cloud) for backward compatibility
              .withColumn("infra_cost_usd", F.col("cloud_cost_usd"))
              .withColumn("total_cost_usd", F.col("content_cost_usd") + F.col("cloud_cost_usd"))
              .withColumn("gross_margin_usd", F.col("revenue_usd") - F.col("total_cost_usd"))
              .withColumn("gross_margin_pct",
                          F.when(F.col("revenue_usd") > 0,
                                 F.col("gross_margin_usd") / F.col("revenue_usd")).otherwise(F.lit(0.0)))
              .withColumn("fully_loaded_cost_usd", F.col("total_cost_usd") + F.col("personnel_cost_usd"))
              .withColumn("operating_margin_usd", F.col("revenue_usd") - F.col("fully_loaded_cost_usd"))
              .withColumn("operating_margin_pct",
                          F.when(F.col("revenue_usd") > 0,
                                 F.col("operating_margin_usd") / F.col("revenue_usd")).otherwise(F.lit(0.0)))
              .join(products.select("product_id", "product_name", "product_family"),
                    on="product_id", how="left")
              .select(
                  "month", "product_id", "product_name", "product_family", "region",
                  "hosting_model",
                  F.round("revenue_usd", 2).alias("revenue_usd"),
                  F.round("content_cost_usd", 2).alias("content_cost_usd"),
                  F.round("cloud_cost_aws_usd", 2).alias("cloud_cost_aws_usd"),
                  F.round("cloud_cost_azure_usd", 2).alias("cloud_cost_azure_usd"),
                  F.round("cloud_cost_gcp_usd", 2).alias("cloud_cost_gcp_usd"),
                  F.round("cloud_cost_usd", 2).alias("cloud_cost_usd"),
                  F.round("onprem_cost_usd", 2).alias("onprem_cost_usd"),
                  F.round("infra_cost_usd", 2).alias("infra_cost_usd"),
                  F.round("personnel_cost_usd", 2).alias("personnel_cost_usd"),
                  F.round("total_cost_usd", 2).alias("total_cost_usd"),
                  F.round("gross_margin_usd", 2).alias("gross_margin_usd"),
                  F.round("gross_margin_pct", 4).alias("gross_margin_pct"),
                  F.round("fully_loaded_cost_usd", 2).alias("fully_loaded_cost_usd"),
                  F.round("operating_margin_usd", 2).alias("operating_margin_usd"),
                  F.round("operating_margin_pct", 4).alias("operating_margin_pct"),
              ))
    return joined


@dlt.table(
    name="product_tco_monthly",
    comment="Total Cost of Ownership per product × month: revenue vs. content + cloud (AWS/Azure/GCP) + personnel (Workday FTE), with gross and fully-loaded operating margin. The TCO serving table for Scene 1 and the Product P&L Genie.",
    table_properties={"quality": "gold"},
)
@dlt.expect("nonneg_tco", "total_tco_usd >= 0")
def product_tco_monthly():
    pl = (dlt.read("product_pl_monthly")
          .groupBy("month", "product_id", "product_name", "product_family")
          .agg(
              F.sum("revenue_usd").alias("revenue_usd"),
              F.sum("content_cost_usd").alias("content_cost_usd"),
              F.sum("cloud_cost_aws_usd").alias("cloud_cost_aws_usd"),
              F.sum("cloud_cost_azure_usd").alias("cloud_cost_azure_usd"),
              F.sum("cloud_cost_gcp_usd").alias("cloud_cost_gcp_usd"),
              F.sum("cloud_cost_usd").alias("cloud_cost_usd"),
              F.sum("personnel_cost_usd").alias("personnel_cost_usd"),
          ))
    # attach allocated FTE per product (personnel_fte allocated by product revenue share)
    share = dlt.read("silver_product_revenue_share").select(
        "product_id", "product_family", "month", "product_revenue_share")
    fte = (dlt.read("silver_personnel_cost_family_monthly")
           .join(share, on=["product_family", "month"], how="inner")
           .withColumn("product_fte", F.col("personnel_fte") * F.col("product_revenue_share"))
           .select("product_id", "month", "product_fte"))
    return (pl.join(fte, on=["product_id", "month"], how="left").fillna(0.0, ["product_fte"])
            .withColumn("total_tco_usd",
                        F.col("content_cost_usd") + F.col("cloud_cost_usd") + F.col("personnel_cost_usd"))
            .withColumn("gross_margin_usd",
                        F.col("revenue_usd") - F.col("content_cost_usd") - F.col("cloud_cost_usd"))
            .withColumn("gross_margin_pct",
                        F.when(F.col("revenue_usd") > 0, F.col("gross_margin_usd") / F.col("revenue_usd")).otherwise(F.lit(0.0)))
            .withColumn("operating_margin_usd", F.col("revenue_usd") - F.col("total_tco_usd"))
            .withColumn("operating_margin_pct",
                        F.when(F.col("revenue_usd") > 0, F.col("operating_margin_usd") / F.col("revenue_usd")).otherwise(F.lit(0.0)))
            .select(
                "month", "product_id", "product_name", "product_family",
                F.round("revenue_usd", 2).alias("revenue_usd"),
                F.round("content_cost_usd", 2).alias("content_cost_usd"),
                F.round("cloud_cost_aws_usd", 2).alias("cloud_cost_aws_usd"),
                F.round("cloud_cost_azure_usd", 2).alias("cloud_cost_azure_usd"),
                F.round("cloud_cost_gcp_usd", 2).alias("cloud_cost_gcp_usd"),
                F.round("cloud_cost_usd", 2).alias("cloud_cost_usd"),
                F.round("personnel_cost_usd", 2).alias("personnel_cost_usd"),
                F.round("product_fte", 2).alias("personnel_fte"),
                F.round("total_tco_usd", 2).alias("total_tco_usd"),
                F.round("gross_margin_usd", 2).alias("gross_margin_usd"),
                F.round("gross_margin_pct", 4).alias("gross_margin_pct"),
                F.round("operating_margin_usd", 2).alias("operating_margin_usd"),
                F.round("operating_margin_pct", 4).alias("operating_margin_pct"),
            ))


@dlt.table(
    name="product_cost_detail_monthly",
    comment="Tidy per-product TCO cost breakdown: one row per product × month × cost_category (Content/Cloud/Personnel) × component (content vendor / cloud provider / Workday cost center) × service_group (cloud service category: Compute/Storage/Networking/Database/Analytics/ML). Allocated USD (and FTE for personnel). Category subtotals reconcile to product_tco_monthly. Powers the Scene 1 product drill-down.",
    table_properties={"quality": "gold"},
)
def product_cost_detail_monthly():
    share = dlt.read("silver_product_revenue_share").select(
        "product_id", "product_family", "month", "product_revenue_share")
    products = spark.read.table(br("product_catalog")).select("product_id", "product_name")

    # Content — by content vendor (family total × product revenue share)
    content = (dlt.read("vendor_margin_attribution")
               .groupBy("month", "product_family", "vendor_name")
               .agg(F.sum("cost_usd").alias("fam_cost"))
               .join(share, on=["product_family", "month"], how="inner")
               .select("product_id", "product_family", "month",
                       F.lit("Content").alias("cost_category"),
                       F.col("vendor_name").alias("component"),
                       F.lit(None).cast("string").alias("service_group"),
                       (F.col("fam_cost") * F.col("product_revenue_share")).alias("cost_usd"),
                       F.lit(None).cast("double").alias("fte")))

    # Cloud — by provider × service category (Compute/Storage/Networking/…)
    cloud = (dlt.read("silver_cloud_cost_provider_service_family_monthly")
             .join(share, on=["product_family", "month"], how="inner")
             .select("product_id", "product_family", "month",
                     F.lit("Cloud").alias("cost_category"),
                     F.col("provider").alias("component"),
                     F.col("service_group").alias("service_group"),
                     (F.col("cost_usd") * F.col("product_revenue_share")).alias("cost_usd"),
                     F.lit(None).cast("double").alias("fte")))

    # Personnel — by Workday cost center (with allocated FTE)
    personnel = (dlt.read("silver_personnel_cost_center_family_monthly")
                 .join(share, on=["product_family", "month"], how="inner")
                 .select("product_id", "product_family", "month",
                         F.lit("Personnel").alias("cost_category"),
                         F.col("cost_center_name").alias("component"),
                         F.lit(None).cast("string").alias("service_group"),
                         (F.col("cost_usd") * F.col("product_revenue_share")).alias("cost_usd"),
                         (F.col("fte") * F.col("product_revenue_share")).alias("fte")))

    # Legacy on-prem hosting burden (product_pl_monthly.onprem_cost_usd) — the cloud category
    # in `cloud` above is built from the provider feeds and excludes this folded burden, so emit
    # it as an explicit Cloud component to keep the drill-down reconciled with product_tco_monthly.
    onprem = (dlt.read("product_pl_monthly")
              .groupBy("month", "product_id", "product_family")
              .agg(F.sum("onprem_cost_usd").alias("cost_usd"))
              .where(F.col("cost_usd") > 0)
              .select("product_id", "product_family", "month",
                      F.lit("Cloud").alias("cost_category"),
                      F.lit("Legacy On-Prem Hosting").alias("component"),
                      F.lit("On-Prem / Legacy").alias("service_group"),
                      F.col("cost_usd"),
                      F.lit(None).cast("double").alias("fte")))

    return (content.unionByName(cloud).unionByName(personnel).unionByName(onprem)
            .join(products, on="product_id", how="left")
            .select("month", "product_id", "product_name", "product_family",
                    "cost_category", "component", "service_group",
                    F.round("cost_usd", 2).alias("cost_usd"),
                    F.round("fte", 4).alias("fte")))


@dlt.table(
    name="usage_vs_entitlement",
    comment="Per client × product × month: entitled vs. observed usage, overage detection, revenue leakage estimate.",
    table_properties={"quality": "gold"},
)
@dlt.expect("nonneg_calls", "actual_calls >= 0")
def usage_vs_entitlement():
    ent = dlt.read("silver_entitlement_monthly")
    use = dlt.read("silver_api_usage_monthly")
    clients = spark.read.table(br("client_master")).select(
        "client_id", "client_name", "segment", "tier", "region", "account_manager",
    )
    products = spark.read.table(br("product_catalog")).select(
        "product_id", "product_name", "product_family",
    )

    joined = (ent.join(use,
                       on=["client_id", "product_id", "month"],
                       how="left")
              .fillna(0, ["total_calls", "successful_calls", "blocked_overage_calls"])
              .withColumn("actual_calls", F.col("total_calls"))
              .withColumn("utilization_pct",
                          F.when(F.col("entitled_calls") > 0,
                                 F.col("actual_calls") / F.col("entitled_calls"))
                          .otherwise(F.lit(0.0)))
              .withColumn("overage_calls",
                          F.greatest(F.lit(0), F.col("actual_calls") - F.col("entitled_calls")))
              # Average per-call revenue (under entitlement): ACV / 12 / entitled_calls
              .withColumn("price_per_call_usd",
                          F.when(F.col("entitled_calls") > 0,
                                 (F.col("annual_contract_value_usd") / F.lit(12.0))
                                 / F.col("entitled_calls"))
                          .otherwise(F.lit(0.0)))
              .withColumn("leakage_revenue_usd",
                          F.round(F.col("overage_calls") * F.col("price_per_call_usd"), 2))
              .withColumn("usage_status",
                          F.when(F.col("utilization_pct") > 1.0, F.lit("Overage"))
                          .when(F.col("utilization_pct") < 0.5, F.lit("Under-utilized"))
                          .otherwise(F.lit("Normal")))
              .join(clients, on="client_id", how="left")
              .join(products, on="product_id", how="left")
              .select(
                  "month", "client_id", "client_name", "segment", "tier", "region", "account_manager",
                  "product_id", "product_name", "product_family", "contract_id",
                  "entitled_calls", "actual_calls", "successful_calls", "blocked_overage_calls",
                  F.round("utilization_pct", 4).alias("utilization_pct"),
                  "overage_calls",
                  F.round("price_per_call_usd", 6).alias("price_per_call_usd"),
                  "leakage_revenue_usd",
                  "usage_status",
                  "renewal_status",
              ))

    return joined


@dlt.table(
    name="client_profitability",
    comment="Trailing-12-month fully-loaded profitability per client — now including allocated cloud (AWS+Azure+GCP) and Workday personnel cost alongside content, support, and sales loadings.",
    table_properties={"quality": "gold"},
)
def client_profitability():
    # Anchor on a "current" demo month (most recent month in data)
    rev = dlt.read("silver_revenue_monthly")
    current_month = rev.agg(F.max("month")).collect()[0][0]
    window_start = F.expr(f"add_months(date('{current_month}'), -11)")

    rev_in_window = (rev
                     .where(F.col("month") >= window_start)
                     .where(F.col("month") <= F.lit(current_month)))

    rev_by_client = (rev_in_window
                     .groupBy("client_id")
                     .agg(F.sum("revenue_usd").alias("revenue_ttm_usd")))

    # Allocate content + cloud + personnel cost to clients by share of revenue × family
    products = spark.read.table(br("product_catalog")).select("product_id", "product_family")
    rev_by_client_family = (rev_in_window.join(products, on="product_id", how="left")
                            .groupBy("client_id", "product_family")
                            .agg(F.sum("revenue_usd").alias("client_family_revenue")))

    family_rev_total = (rev_in_window.join(products, on="product_id", how="left")
                        .groupBy("product_family")
                        .agg(F.sum("revenue_usd").alias("family_revenue_total")))

    def family_ttm(view, col, out):
        return (dlt.read(view)
                .where(F.col("month") >= window_start)
                .where(F.col("month") <= F.lit(current_month))
                .groupBy("product_family").agg(F.sum(col).alias(out)))

    family_content = family_ttm("silver_content_cost_family_monthly", "content_cost_usd", "family_content_ttm")
    family_infra = family_ttm("silver_infra_cost_family_monthly", "infra_cost_usd", "family_infra_ttm")
    family_personnel = family_ttm("silver_personnel_cost_family_monthly", "personnel_cost_usd", "family_personnel_ttm")

    allocations = (rev_by_client_family
                   .join(family_rev_total, on="product_family", how="left")
                   .join(family_content, on="product_family", how="left")
                   .join(family_infra, on="product_family", how="left")
                   .join(family_personnel, on="product_family", how="left")
                   .fillna(0.0, ["family_revenue_total", "family_content_ttm", "family_infra_ttm", "family_personnel_ttm"])
                   .withColumn("client_share",
                               F.when(F.col("family_revenue_total") > 0,
                                      F.col("client_family_revenue") / F.col("family_revenue_total"))
                               .otherwise(F.lit(0.0)))
                   .withColumn("content_cost_alloc", F.col("client_share") * F.col("family_content_ttm"))
                   .withColumn("infra_cost_alloc", F.col("client_share") * F.col("family_infra_ttm"))
                   .withColumn("personnel_cost_alloc", F.col("client_share") * F.col("family_personnel_ttm"))
                   .groupBy("client_id")
                   .agg(F.sum("content_cost_alloc").alias("content_cost_ttm_usd"),
                        F.sum("infra_cost_alloc").alias("infra_cost_ttm_usd"),
                        F.sum("personnel_cost_alloc").alias("personnel_cost_ttm_usd")))

    # Real support cost attributed per client from the support-ticket feed (TTM)
    support_ttm = (dlt.read("support_cost_client_monthly")
                   .where(F.col("month") >= window_start)
                   .where(F.col("month") <= F.lit(current_month))
                   .groupBy("client_id")
                   .agg(F.sum("support_cost_usd").alias("support_cost_ttm_usd")))

    clients = spark.read.table(br("client_master"))

    result = (rev_by_client.join(allocations, on="client_id", how="left")
              .join(support_ttm, on="client_id", how="left")
              .fillna(0.0, ["content_cost_ttm_usd", "infra_cost_ttm_usd", "personnel_cost_ttm_usd",
                            "support_cost_ttm_usd"])
              # Support cost now sourced from support_tickets (above); sales (GTM) loading remains synthetic
              .withColumn("sales_cost_ttm_usd", F.col("revenue_ttm_usd") * F.lit(0.055))
              .withColumn("total_cost_ttm_usd",
                          F.col("content_cost_ttm_usd") + F.col("infra_cost_ttm_usd")
                          + F.col("personnel_cost_ttm_usd")
                          + F.col("support_cost_ttm_usd") + F.col("sales_cost_ttm_usd"))
              .withColumn("net_margin_usd", F.col("revenue_ttm_usd") - F.col("total_cost_ttm_usd"))
              .withColumn("net_margin_pct",
                          F.when(F.col("revenue_ttm_usd") > 0,
                                 F.col("net_margin_usd") / F.col("revenue_ttm_usd"))
                          .otherwise(F.lit(0.0)))
              .join(clients, on="client_id", how="left")
              .select(
                  "client_id", "client_name", "segment", "tier", "region", "account_manager",
                  "account_status",
                  F.round("revenue_ttm_usd", 2).alias("revenue_ttm_usd"),
                  F.round("content_cost_ttm_usd", 2).alias("content_cost_ttm_usd"),
                  F.round("infra_cost_ttm_usd", 2).alias("infra_cost_ttm_usd"),
                  F.round("personnel_cost_ttm_usd", 2).alias("personnel_cost_ttm_usd"),
                  F.round("support_cost_ttm_usd", 2).alias("support_cost_ttm_usd"),
                  F.round("sales_cost_ttm_usd", 2).alias("sales_cost_ttm_usd"),
                  F.round("total_cost_ttm_usd", 2).alias("total_cost_ttm_usd"),
                  F.round("net_margin_usd", 2).alias("net_margin_usd"),
                  F.round("net_margin_pct", 4).alias("net_margin_pct"),
                  F.lit(current_month).alias("as_of_month"),
              ))

    return result


@dlt.table(
    name="vendor_margin_attribution",
    comment="Per content vendor × month: cost, products supported, revenue dependent, margin elasticity to +10% vendor price shock.",
    table_properties={"quality": "gold"},
)
def vendor_margin_attribution():
    vc = spark.read.table(br("vendor_content_costs"))
    rev_by_family = (dlt.read("silver_revenue_monthly")
                     .join(spark.read.table(br("product_catalog")).select("product_id", "product_family"),
                           on="product_id", how="left")
                     .groupBy("product_family", "month")
                     .agg(F.sum("revenue_usd").alias("family_revenue_usd")))

    # Same cost realism scale as the silver content cost view — keeps vendor-level
    # numbers proportional to the family-level rollup used in P&L.
    COST_REALISM_SCALE = 3.31
    return (vc
            .withColumnRenamed("billing_month", "month")
            .withColumnRenamed("product_family_affected", "product_family")
            .withColumn("cost_usd", F.col("cost_usd") * F.lit(COST_REALISM_SCALE))
            .join(rev_by_family, on=["product_family", "month"], how="left")
            .fillna(0.0, ["family_revenue_usd"])
            .withColumn("margin_impact_at_plus10pct_usd",
                        F.round(F.col("cost_usd") * F.lit(0.10), 2))
            .select(
                "month", "vendor_name", "vendor_type", "product_family",
                F.round("cost_usd", 2).alias("cost_usd"),
                "contract_pricing_basis",
                "license_period_end",
                F.round("family_revenue_usd", 2).alias("family_revenue_usd"),
                "margin_impact_at_plus10pct_usd",
            ))


# COMMAND ----------

# MAGIC %md
# MAGIC ## Support cost (Zendesk-style tickets)

# COMMAND ----------

@dlt.table(
    name="support_cost_client_monthly",
    comment="Customer-support cost per client × month, derived from the support-ticket feed: ticket volume and handle-minutes turned into a fully-loaded support cost. Feeds client_profitability (replacing a flat loading) and the FP&A Customer Support function.",
    table_properties={"quality": "gold"},
)
def support_cost_client_monthly():
    SUPPORT_RATE_PER_MIN = 1.75  # fully-loaded support agent cost per handle-minute
    clients = spark.read.table(br("client_master")).select(
        "client_id", "client_name", "segment", "tier", "region")
    return (spark.read.table(br("support_tickets"))
            .withColumnRenamed("opened_month", "month")
            .groupBy("client_id", "month")
            .agg(F.count("*").alias("ticket_count"),
                 F.round(F.sum("handle_minutes"), 1).alias("handle_minutes"))
            .withColumn("support_cost_usd", F.round(F.col("handle_minutes") * F.lit(SUPPORT_RATE_PER_MIN), 2))
            .join(clients, on="client_id", how="left")
            .select("month", "client_id", "client_name", "segment", "tier", "region",
                    "ticket_count", "handle_minutes", "support_cost_usd"))


# COMMAND ----------

# MAGIC %md
# MAGIC ## Revenue Assurance — invoice reconciliation
# MAGIC 3-way reconciliation of recognized revenue vs. invoiced amount vs. observed usage
# MAGIC (unbilled overage), per client × product × month, with a reconciliation status.

# COMMAND ----------

@dlt.table(
    name="revenue_assurance_monthly",
    comment="Per client × product × month: recognized revenue vs. invoiced amount vs. unbilled overage, with a reconciliation status (Aligned / Under-billed / Over-billed / Disputed) and billing variance. Powers the Revenue Assurance scene.",
    table_properties={"quality": "gold"},
)
def revenue_assurance_monthly():
    # Invoices aggregated to client × product × month (a client/product may hold several contracts)
    inv = (spark.read.table(br("invoices"))
           .groupBy("client_id", "product_id", F.col("invoice_month").alias("month"))
           .agg(F.sum("invoiced_amount_usd").alias("invoiced_usd"),
                F.max(F.when(F.col("invoice_status") == "Disputed", 1).otherwise(0)).alias("any_disputed"),
                F.max(F.when(F.col("invoice_status") == "Open", 1).otherwise(0)).alias("any_open")))

    rev = dlt.read("silver_revenue_monthly").withColumnRenamed("revenue_usd", "recognized_usd")
    usage = (dlt.read("usage_vs_entitlement")
             .groupBy("client_id", "product_id", "month")
             .agg(F.sum("leakage_revenue_usd").alias("unbilled_overage_usd"),
                  F.sum("overage_calls").alias("overage_calls")))

    clients = spark.read.table(br("client_master")).select("client_id", "client_name", "segment", "tier", "region")
    products = spark.read.table(br("product_catalog")).select("product_id", "product_name", "product_family")

    return (rev.join(inv, on=["client_id", "product_id", "month"], how="left")
            .join(usage, on=["client_id", "product_id", "month"], how="left")
            .fillna(0.0, ["invoiced_usd", "unbilled_overage_usd"])
            .fillna(0, ["any_disputed", "any_open", "overage_calls"])
            .withColumn("billing_variance_usd", F.round(F.col("invoiced_usd") - F.col("recognized_usd"), 2))
            .withColumn("reconciliation_status",
                        F.when(F.col("any_disputed") == 1, "Disputed")
                         .when(F.col("unbilled_overage_usd") > 1.0, "Under-billed")
                         .when(F.col("invoiced_usd") > F.col("recognized_usd") * 1.05, "Over-billed")
                         .when(F.col("any_open") == 1, "Open")
                         .otherwise("Aligned"))
            # Plain-language root cause for each reconciliation status, so the Revenue Assurance
            # Genie/copilot can explain *why* recognized and invoiced diverge (e.g. an automated
            # invoice that omitted the negotiated contract discount → Over-billed).
            .withColumn("discrepancy_reason",
                        F.when(F.col("reconciliation_status") == "Over-billed",
                               F.lit("Contract discount not applied on the automated invoice"))
                         .when(F.col("reconciliation_status") == "Under-billed",
                               F.lit("Metered usage overage not captured on the invoice"))
                         .when(F.col("reconciliation_status") == "Disputed",
                               F.lit("Customer dispute — invoice under review"))
                         .when(F.col("reconciliation_status") == "Open",
                               F.lit("Invoice issued; payment not yet received"))
                         .otherwise(F.lit(None).cast("string")))
            .join(clients, on="client_id", how="left")
            .join(products, on="product_id", how="left")
            .select("month", "client_id", "client_name", "segment", "tier", "region",
                    "product_id", "product_name", "product_family",
                    F.round("recognized_usd", 2).alias("recognized_usd"),
                    F.round("invoiced_usd", 2).alias("invoiced_usd"),
                    F.round("unbilled_overage_usd", 2).alias("unbilled_overage_usd"),
                    "overage_calls", "billing_variance_usd", "reconciliation_status",
                    "discrepancy_reason"))


# COMMAND ----------

# MAGIC %md
# MAGIC ## FP&A — functional operating expense (plan vs. actual vs. forecast)
# MAGIC Company-level opex by function per month. Content / Cloud / Personnel / Support are
# MAGIC sourced from the gold layer (real numbers); Sales & Marketing and G&A from
# MAGIC `finance_opex_other`. Budget and forecast are derived from actuals with a deterministic,
# MAGIC function-specific plan variance so the plan-vs-actual view has realistic texture.

# COMMAND ----------

@dlt.table(
    name="fpa_expense_monthly",
    comment="FP&A functional operating expense by function × month: actual, budget (plan), forecast, and plan variance. The management-company view for the CFO Morning View / FP&A scene.",
    table_properties={"quality": "gold"},
)
def fpa_expense_monthly():
    PERIOD_START = "2024-06-01"

    def bymonth(view, col, fn):
        return (dlt.read(view).groupBy("month").agg(F.sum(col).alias("actual_usd"))
                .withColumn("function", F.lit(fn)))

    content = bymonth("silver_content_cost_family_monthly", "content_cost_usd", "Content Acquisition")
    cloud = bymonth("silver_infra_cost_family_monthly", "infra_cost_usd", "Cloud Infrastructure")
    personnel = bymonth("silver_personnel_cost_family_monthly", "personnel_cost_usd", "R&D / Product Engineering")
    support = bymonth("support_cost_client_monthly", "support_cost_usd", "Customer Support")
    other = (spark.read.table(br("finance_opex_other"))
             .select("month", F.col("actual_usd"), "function"))

    actual = content.unionByName(cloud).unionByName(personnel).unionByName(support).unionByName(other)

    # Deterministic per-function plan bias (>0 = actual tends to run over budget = unfavorable)
    bias = spark.createDataFrame([
        ("Content Acquisition", 0.04), ("Cloud Infrastructure", 0.06),
        ("R&D / Product Engineering", -0.02), ("Customer Support", 0.03),
        ("Sales & Marketing", -0.03), ("G&A", 0.01),
    ], ["function", "bias"])

    return (actual.join(F.broadcast(bias), on="function", how="left").fillna(0.0, ["bias"])
            .withColumn("midx", F.months_between(F.col("month"), F.lit(PERIOD_START).cast("date")))
            # plan factor: bias + a small seasonal wave → some months favorable, some not
            .withColumn("plan_factor", F.lit(1.0) + F.col("bias") + F.sin(F.col("midx") / F.lit(2.0)) * F.lit(0.025))
            .withColumn("budget_usd", F.round(F.col("actual_usd") / F.col("plan_factor"), 2))
            # forecast = a mid-cycle re-forecast that moved halfway from plan toward actual
            .withColumn("forecast_usd", F.round((F.col("budget_usd") + F.col("actual_usd")) / F.lit(2.0), 2))
            .withColumn("variance_usd", F.round(F.col("actual_usd") - F.col("budget_usd"), 2))
            .withColumn("variance_pct",
                        F.round(F.when(F.col("budget_usd") != 0,
                                       (F.col("actual_usd") - F.col("budget_usd")) / F.col("budget_usd"))
                                .otherwise(F.lit(0.0)), 4))
            .select("month", "function",
                    F.round("actual_usd", 2).alias("actual_usd"),
                    "budget_usd", "forecast_usd", "variance_usd", "variance_pct"))
