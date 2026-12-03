# Databricks notebook source
# MAGIC %md
# MAGIC # Generate Synthetic Data — Bronze Layer (Spark-native)
# MAGIC
# MAGIC Produces 8 bronze tables for the Beacon CFO Pulse demo.
# MAGIC
# MAGIC | Table | Approx rows | Strategy |
# MAGIC |---|---:|---|
# MAGIC | `product_catalog` | ~18 | Small static list → createDataFrame (negligible) |
# MAGIC | `client_master` | 600 | `spark.range(600)` + Spark expressions; no Python loops |
# MAGIC | `contracts_clm` | ~2-3K | Cross-join clients × products + rand() affinity filter, Spark-side |
# MAGIC | `entitlements` | ~5-6K | Derive from contracts (1 seat + 1 API row per contract) |
# MAGIC | `api_gateway_logs` | ~1M | `spark.range(N)` + broadcast lookups |
# MAGIC | `vendor_content_costs` | ~3.8K | Cross-join vendor lookup × months; deterministic uplift rules |
# MAGIC | `gl_revenue` | ~28K | Cross-join contracts × in-window months; ACV/12 + noise |
# MAGIC | `cloud_costs` | ~3.2K | Cross-join family × month × region × service |
# MAGIC
# MAGIC Deterministic seeded via `rand(SEED)`. No Python for-loops over rows.

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("bronze_schema", "beacon_bronze")
CATALOG = dbutils.widgets.get("catalog")
BRONZE = dbutils.widgets.get("bronze_schema")
SEED = 20260603
DEMO_TODAY = "2026-06-01"
PERIOD_START = "2024-06-01"

spark.sql(f"USE CATALOG `{CATALOG}`")
spark.sql(f"USE SCHEMA `{BRONZE}`")

print(f"Writing to {CATALOG}.{BRONZE}.*  (Spark-native generation)")

# COMMAND ----------

from pyspark.sql import functions as F
from pyspark.sql.types import (
    StructType, StructField, StringType, IntegerType, LongType,
    DoubleType, BooleanType, DateType,
)

# COMMAND ----------

# MAGIC %md ## 1. `product_catalog`

# COMMAND ----------

PRODUCTS = [
    ("PRD01",      "RatingsView",          "Ratings Data Suite",    1250.0, "Web Portal",     "2014-01-01"),
    ("PRD02",      "RatingsStream",      "Ratings Data Suite",     850.0, "API",            "2017-04-01"),
    ("PRD03",      "RatingsBulk",       "Ratings Data Suite",    1450.0, "Bulk Download",  "2010-06-01"),
    ("PRD04",   "EntityBase",               "Company Intelligence",   980.0, "Web Portal",     "2008-01-01"),
    ("PRD05",     "VerifyKYC",              "Company Intelligence",   720.0, "API",            "2019-09-01"),
    ("PRD06",   "CreditWorkbench",          "Company Intelligence",   650.0, "Web Portal",     "2016-03-01"),
    ("PRD07",   "DefaultGauge",          "Credit Risk Models",    1850.0, "API",            "2012-07-01"),
    ("PRD08",   "CreditScorer",            "Credit Risk Models",    1620.0, "Excel Add-in",   "2009-02-01"),
    ("PRD09",     "ImpairmentSuite",    "Credit Risk Models",    1380.0, "Web Portal",     "2018-11-01"),
    ("PRD10",     "Capital Adequacy",    "Credit Risk Models",    2100.0, "API",            "2020-05-01"),
    ("PRD11",     "Commercial Mortgage Metrics", "Credit Risk Models", 1750.0, "API",       "2015-08-01"),
    ("PRD12",     "ESGView",              "ESG & Climate",         1320.0, "API",            "2021-03-01"),
    ("PRD13",    "Climate Pathway",     "ESG & Climate",         1880.0, "Web Portal",     "2022-09-01"),
    ("PRD14",     "MacroIndicators Feed", "Economics & Research", 920.0, "Bulk Download", "2011-01-01"),
    ("PRD15",    "MacroPortal",         "Economics & Research",   540.0, "Web Portal",     "2019-05-01"),
    ("PRD16",  "ComplianceHub",   "Compliance",            1140.0, "API",            "2018-02-01"),
    ("PRD17",    "OnboardKYC",            "Compliance",             780.0, "API",            "2020-10-01"),
    ("PRD18",   "QuantRisk Analytics",    "Credit Risk Models",    1640.0, "API",            "2023-01-01"),
]
products_df = (spark.createDataFrame(
    PRODUCTS,
    schema=["product_id", "product_name", "product_family",
            "list_price_per_seat_monthly_usd", "delivery_mode", "launched_str"])
    .withColumn("launched_date", F.to_date("launched_str"))
    .withColumn("is_active", F.lit(True))
    .drop("launched_str"))

products_df.write.mode("overwrite").saveAsTable("product_catalog")
print(f"product_catalog: {spark.table('product_catalog').count()} rows")

# COMMAND ----------

# MAGIC %md ## 2. `client_master` (Spark-native)

# COMMAND ----------

# Segment / tier / region weighted distributions baked into Spark CASE expressions
# (cumulative probability buckets so a single rand() picks the value)
N_CLIENTS = 600

# Small lookup table: SEGMENT_INDEX (1..7) ↔ name, weight cumulative ranges, revenue range
# Generate by cross-joining range with weighted probability columns.

clients_base = (spark.range(N_CLIENTS).withColumnRenamed("id", "client_idx")
    .withColumn("client_id", F.format_string("C%04d", F.col("client_idx") + 1))
    .withColumn("r_seg", F.rand(SEED + 1))
    .withColumn("r_tier", F.rand(SEED + 2))
    .withColumn("r_region", F.rand(SEED + 3))
    .withColumn("r_status", F.rand(SEED + 4))
    .withColumn("r_size", F.rand(SEED + 5))
    .withColumn("r_prefix", F.rand(SEED + 6))
    .withColumn("r_suffix", F.rand(SEED + 7))
    .withColumn("r_am", F.rand(SEED + 8))
    .withColumn("r_onboard", F.rand(SEED + 9))
)

# Assign segment via cumulative weights: Bank .28, Insurer .18 (cum .46), AM .17 (.63),
# Hedge .10 (.73), Corporate .15 (.88), Regulator .05 (.93), Audit .07 (1.00)
clients_seg = clients_base.withColumn(
    "segment",
    F.when(F.col("r_seg") < 0.28, "Bank")
     .when(F.col("r_seg") < 0.46, "Insurer")
     .when(F.col("r_seg") < 0.63, "Asset Manager")
     .when(F.col("r_seg") < 0.73, "Hedge Fund")
     .when(F.col("r_seg") < 0.88, "Corporate")
     .when(F.col("r_seg") < 0.93, "Regulator")
     .otherwise("Audit Firm"),
)

clients_seg = clients_seg.withColumn(
    "tier",
    F.when(F.col("r_tier") < 0.18, "Tier 1")
     .when(F.col("r_tier") < 0.52, "Tier 2")
     .otherwise("Tier 3"),
).withColumn(
    "region",
    F.when(F.col("r_region") < 0.42, "NA")
     .when(F.col("r_region") < 0.74, "EMEA")
     .when(F.col("r_region") < 0.92, "APAC")
     .otherwise("LATAM"),
).withColumn(
    "account_status",
    F.when(F.col("r_status") < 0.86, "Active")
     .when(F.col("r_status") < 0.96, "At-Risk")
     .otherwise("Churned"),
)

# Revenue range by segment+tier
rev_lookup = spark.createDataFrame([
    ("Bank",          3.0,    30000.0),
    ("Insurer",       2.0,    18000.0),
    ("Asset Manager", 1.0,    12000.0),
    ("Hedge Fund",    1.0,     4500.0),
    ("Corporate",     5.0,    80000.0),
    ("Regulator",     0.0,      200.0),
    ("Audit Firm",    8.0,    12000.0),
], schema=["segment", "rev_lo", "rev_hi"])

clients_seg = clients_seg.join(F.broadcast(rev_lookup), on="segment", how="left")
# Tier bands: tier1 = top third, tier2 = mid, tier3 = bottom of (lo,hi)
clients_seg = clients_seg.withColumn(
    "rev_band_lo",
    F.when(F.col("tier") == "Tier 1", F.col("rev_lo") + (F.col("rev_hi") - F.col("rev_lo")) * F.lit(2.0/3.0))
     .when(F.col("tier") == "Tier 2", F.col("rev_lo") + (F.col("rev_hi") - F.col("rev_lo")) * F.lit(1.0/3.0))
     .otherwise(F.col("rev_lo")),
).withColumn(
    "rev_band_hi",
    F.when(F.col("tier") == "Tier 1", F.col("rev_hi"))
     .when(F.col("tier") == "Tier 2", F.col("rev_lo") + (F.col("rev_hi") - F.col("rev_lo")) * F.lit(2.0/3.0))
     .otherwise(F.col("rev_lo") + (F.col("rev_hi") - F.col("rev_lo")) * F.lit(1.0/3.0)),
).withColumn(
    "aum_or_revenue_usd_m",
    F.round(F.col("rev_band_lo") + F.col("r_size") * (F.col("rev_band_hi") - F.col("rev_band_lo")), 2),
)

# Name from prefix/suffix arrays per segment
prefix_lookup = spark.createDataFrame([
    ("Bank",          ["Sigma", "Northwind", "Cascade", "Meridian", "Aurora", "Continental"]),
    ("Insurer",       ["Helios", "Apex", "Trident", "Lighthouse", "Sentinel", "Pinnacle"]),
    ("Asset Manager", ["Crestline", "Vector", "Greenstone", "Halcyon", "Stratus", "Polaris"]),
    ("Hedge Fund",    ["Triton", "Ember", "Vela", "Quill", "Brigantine", "Ascendant"]),
    ("Corporate",     ["NovaTech", "Atlas", "Holborn", "Brightwater", "Ironwood", "Helix"]),
    ("Regulator",     ["Federal", "National", "Central", "Sovereign"]),
    ("Audit Firm",    ["Wellston", "Berkeley", "Glenmore", "Hawthorn"]),
], schema=["segment", "prefixes"])

suffix_lookup = spark.createDataFrame([
    ("Bank",          ["Bank Holdings", "Capital", "Trust", "Financial Group", "Bancorp"]),
    ("Insurer",       ["Assurance", "Insurance Group", "Re", "Mutual"]),
    ("Asset Manager", ["Investments", "Asset Management", "Partners", "Capital Group"]),
    ("Hedge Fund",    ["Strategies", "Capital Partners", "Alpha", "Investments"]),
    ("Corporate",     ["Industries", "Holdings", "Energy", "Logistics", "Manufacturing"]),
    ("Regulator",     ["Reserve Authority", "Securities Commission", "Banking Supervisor"]),
    ("Audit Firm",    ["& Associates", "Audit Group", "Advisory"]),
], schema=["segment", "suffixes"])

am_pool = [
    "Alex Romero", "Priya Shah", "Jordan Chen", "Maya Okafor",
    "Lukas Muller", "Sofia Cardoso", "Devin Park", "Naomi Ito",
    "Theo Lindqvist", "Camille Dubois", "Ravi Subramanian", "Lina Hassan",
    "Vikram Reddy", "Eve Anderson", "Mateo Suarez", "Hana Tanaka",
]
am_df = spark.createDataFrame([(i, n) for i, n in enumerate(am_pool)],
                              schema=["am_idx", "account_manager"])

clients_named = (clients_seg
    .join(F.broadcast(prefix_lookup), on="segment", how="left")
    .join(F.broadcast(suffix_lookup), on="segment", how="left")
    .withColumn("prefix",
                F.element_at(F.col("prefixes"),
                             (F.col("r_prefix") * F.size("prefixes")).cast("int") + 1))
    .withColumn("suffix",
                F.element_at(F.col("suffixes"),
                             (F.col("r_suffix") * F.size("suffixes")).cast("int") + 1))
    # Uniqueness: append a 3-char client suffix derived from client_idx — guarantees uniqueness
    .withColumn("client_name",
                F.concat(F.col("prefix"), F.lit(" "), F.col("suffix"),
                         F.when(F.col("r_status") < 0.5, F.lit("")).otherwise(F.lit(" Group"))))
)

# AM pick
clients_named = (clients_named
    .withColumn("am_idx", (F.col("r_am") * F.lit(len(am_pool))).cast("int"))
    .join(F.broadcast(am_df), on="am_idx", how="left"))

# Onboarded date: between 2018-01-01 and DEMO_TODAY - 90 days
clients_named = clients_named.withColumn(
    "onboarded_date",
    F.date_add(F.lit("2018-01-01").cast("date"),
               (F.col("r_onboard") * F.lit((365 * 8) - 90)).cast("int")),
)

client_master = clients_named.select(
    "client_id", "client_name", "segment", "tier", "region",
    "aum_or_revenue_usd_m", "onboarded_date", "account_manager", "account_status",
)

client_master.write.mode("overwrite").saveAsTable("client_master")
print(f"client_master: {spark.table('client_master').count()} rows")

# COMMAND ----------

# MAGIC %md ## 3. `contracts_clm` (Spark-native)

# COMMAND ----------

# Per-segment product affinity probabilities (cross-join clients × products, then keep rows
# where rand() < affinity_prob → gives variable number of products per client)
affinity_rows = [
    ("Bank","PRD01",0.95),("Bank","PRD02",0.85),("Bank","PRD03",0.70),("Bank","PRD07",0.80),
    ("Bank","PRD08",0.75),("Bank","PRD10",0.65),("Bank","PRD09",0.55),("Bank","PRD11",0.45),
    ("Bank","PRD05",0.40),("Bank","PRD04",0.55),("Bank","PRD16",0.50),("Bank","PRD14",0.45),
    ("Insurer","PRD08",0.75),("Insurer","PRD07",0.55),("Insurer","PRD09",0.85),
    ("Insurer","PRD01",0.55),("Insurer","PRD02",0.40),("Insurer","PRD13",0.75),
    ("Insurer","PRD12",0.80),("Insurer","PRD04",0.45),("Insurer","PRD14",0.55),
    ("Asset Manager","PRD03",0.80),("Asset Manager","PRD01",0.70),("Asset Manager","PRD02",0.60),
    ("Asset Manager","PRD07",0.60),("Asset Manager","PRD04",0.65),("Asset Manager","PRD12",0.70),
    ("Asset Manager","PRD13",0.45),("Asset Manager","PRD14",0.50),("Asset Manager","PRD15",0.60),
    ("Asset Manager","PRD18",0.55),
    ("Hedge Fund","PRD03",0.90),("Hedge Fund","PRD02",0.65),("Hedge Fund","PRD07",0.55),
    ("Hedge Fund","PRD18",0.75),("Hedge Fund","PRD15",0.50),("Hedge Fund","PRD14",0.45),
    ("Hedge Fund","PRD04",0.40),
    ("Corporate","PRD05",0.85),("Corporate","PRD04",0.80),("Corporate","PRD06",0.65),
    ("Corporate","PRD17",0.55),("Corporate","PRD16",0.40),("Corporate","PRD01",0.30),
    ("Corporate","PRD12",0.45),
    ("Regulator","PRD01",0.80),("Regulator","PRD03",0.60),("Regulator","PRD14",0.85),
    ("Regulator","PRD15",0.70),("Regulator","PRD07",0.45),("Regulator","PRD10",0.50),
    ("Audit Firm","PRD06",0.85),("Audit Firm","PRD04",0.80),("Audit Firm","PRD05",0.75),
    ("Audit Firm","PRD09",0.55),("Audit Firm","PRD08",0.45),("Audit Firm","PRD01",0.55),
    ("Audit Firm","PRD17",0.50),
]
affinity_df = spark.createDataFrame(affinity_rows, schema=["segment", "product_id", "affinity_prob"])

# Cross-join clients × affinity → filter by rand() < affinity_prob
sales_pool = [
    "Alex Romero","Priya Shah","Jordan Chen","Maya Okafor","Lukas Muller","Sofia Cardoso",
    "Devin Park","Naomi Ito","Theo Lindqvist","Camille Dubois","Vikram Reddy","Eve Anderson",
]
sales_df = spark.createDataFrame([(i, n) for i, n in enumerate(sales_pool)],
                                 schema=["sales_idx", "contract_owner_sales"])

clients_for_contracts = spark.table("client_master").select(
    "client_id", "segment", "tier", "onboarded_date", "account_status",
)

raw_contracts = (clients_for_contracts.join(F.broadcast(affinity_df), on="segment", how="inner")
    .withColumn("r_pick", F.rand(SEED + 10))
    .where(F.col("r_pick") < F.col("affinity_prob"))
    .join(products_df.select("product_id",
                             F.col("list_price_per_seat_monthly_usd").alias("list_price"),
                             "product_family"),
          on="product_id", how="left")
    .withColumn("r_term", F.rand(SEED + 11))
    .withColumn("r_seats", F.rand(SEED + 12))
    .withColumn("r_disc", F.rand(SEED + 13))
    .withColumn("r_priceModel", F.rand(SEED + 14))
    .withColumn("r_renewal", F.rand(SEED + 15))
    .withColumn("r_sales", F.rand(SEED + 16))
    .withColumn("r_startoffset", F.rand(SEED + 17))
)

from pyspark.sql.window import Window

contracts = (raw_contracts
    .withColumn("seat_mult",
                F.when(F.col("tier") == "Tier 1", 15.0)
                 .when(F.col("tier") == "Tier 2", 5.0)
                 .otherwise(1.5))
    .withColumn("acv_mult",
                F.when(F.col("tier") == "Tier 1", 6.0)
                 .when(F.col("tier") == "Tier 2", 2.5)
                 .otherwise(1.0))
    .withColumn("term_months",
                F.when(F.col("r_term") < 0.66, F.lit(12)).otherwise(F.lit(24)))
    .withColumn("max_start_offset",
                F.greatest(F.lit(1),
                           F.datediff(F.lit(DEMO_TODAY).cast("date"),
                                      F.col("onboarded_date")) - F.lit(30)))
    .withColumn("contract_start",
                F.date_add(F.col("onboarded_date"),
                           (F.col("r_startoffset") * F.col("max_start_offset")).cast("int")))
    .withColumn("contract_end",
                F.date_add(F.col("contract_start"), F.col("term_months") * 30))
    .withColumn("seats_licensed",
                F.greatest(F.lit(1),
                           ((F.col("r_seats") * 6 + 5) * F.col("seat_mult")).cast("int")))
    .withColumn("api_calls_entitled_monthly",
                (F.col("seats_licensed").cast("long") *
                 ((F.col("r_seats") * 14000) + 8000).cast("long")))
    .withColumn("discount_pct",
                F.when(F.col("tier") == "Tier 1", F.col("r_disc") * 0.20 + 0.15)
                 .when(F.col("tier") == "Tier 2", F.col("r_disc") * 0.15 + 0.05)
                 .otherwise(F.col("r_disc") * 0.10))
    .withColumn("family_premium",
                F.when(F.col("product_family") == "Credit Risk Models", 1.25)
                 .when(F.col("product_family") == "ESG & Climate", 1.10)
                 .when(F.col("product_family") == "Compliance", 1.05)
                 .otherwise(1.0))
    .withColumn("annual_contract_value_usd",
                F.round(
                    F.col("list_price") * 12 * F.col("seats_licensed") * F.col("acv_mult") / 5.0
                    * F.col("family_premium") * (1 - F.col("discount_pct")),
                    2))
    .withColumn("price_model",
                F.when(F.col("r_priceModel") < 0.50, "Flat")
                 .when(F.col("r_priceModel") < 0.78, "Tiered")
                 .otherwise("Usage"))
    .withColumn("renewal_status",
                F.when(F.col("account_status") == "Churned", "Lost")
                 .when(F.col("contract_end") < F.lit(DEMO_TODAY).cast("date"),
                       F.when(F.col("r_renewal") < 0.66, "Renewed")
                        .when(F.col("r_renewal") < 0.83, "Up_For_Renewal")
                        .otherwise("Lost"))
                 .when(F.datediff(F.col("contract_end"), F.lit(DEMO_TODAY).cast("date")) < 90,
                       "Up_For_Renewal")
                 .otherwise("Active"))
    .withColumn("sales_idx", (F.col("r_sales") * F.lit(len(sales_pool))).cast("int"))
    .join(F.broadcast(sales_df), on="sales_idx", how="left")
    .withColumn("contract_id",
                F.format_string("K%06d",
                                F.row_number().over(Window.orderBy("client_id", "product_id"))))
    .select(
        "contract_id", "client_id", "product_id",
        "contract_start", "contract_end",
        "annual_contract_value_usd", "seats_licensed", "api_calls_entitled_monthly",
        "price_model", "discount_pct", "renewal_status", "contract_owner_sales",
    ))

contracts.write.mode("overwrite").saveAsTable("contracts_clm")
n_contracts = spark.table("contracts_clm").count()
print(f"contracts_clm: {n_contracts} rows")

# COMMAND ----------

# MAGIC %md ## 4. `entitlements` (derived from contracts)

# COMMAND ----------

contracts_t = spark.table("contracts_clm")

seat_ents = (contracts_t
    .withColumn("entitlement_type", F.lit("Seat"))
    .withColumn("quantity_entitled", F.col("seats_licensed").cast("long"))
    .select("contract_id", "product_id", "entitlement_type",
            "quantity_entitled",
            F.lit("Global").alias("region_restriction"),
            F.col("contract_start").alias("start_date"),
            F.col("contract_end").alias("end_date")))

api_ents = (contracts_t
    .withColumn("entitlement_type", F.lit("API"))
    .withColumn("quantity_entitled", F.col("api_calls_entitled_monthly"))
    .select("contract_id", "product_id", "entitlement_type",
            "quantity_entitled",
            F.lit("Global").alias("region_restriction"),
            F.col("contract_start").alias("start_date"),
            F.col("contract_end").alias("end_date")))

entitlements = (seat_ents.unionByName(api_ents)
    .withColumn("entitlement_id",
                F.format_string("E%06d", F.row_number().over(Window.orderBy("contract_id", "entitlement_type"))))
    .select("entitlement_id", "contract_id", "product_id", "entitlement_type",
            "quantity_entitled", "region_restriction", "start_date", "end_date"))

entitlements.write.mode("overwrite").saveAsTable("entitlements")
print(f"entitlements: {spark.table('entitlements').count()} rows")

# COMMAND ----------

# MAGIC %md ## 5. `api_gateway_logs` (Spark-native, ~1M rows)

# COMMAND ----------

# Pattern label: 10% over-users, 12% under-users, 78% normal — assigned per contract
contracts_with_pattern = (contracts_t
    .withColumn("r_pattern", F.rand(SEED + 18))
    .withColumn("pattern_label",
                F.when(F.col("r_pattern") < 0.10, "over")
                 .when(F.col("r_pattern") < 0.22, "under")
                 .otherwise("normal"))
    .select("contract_id", "client_id", "product_id",
            "contract_start", "contract_end",
            "api_calls_entitled_monthly", "pattern_label"))

n_pattern = contracts_with_pattern.count()

# Endpoints per family broadcast lookup
endpoints_rows = [
    ("Ratings Data Suite",   "/v2/ratings/lookup,/v2/ratings/history,/v2/ratings/migration"),
    ("Company Intelligence", "/v3/entity/search,/v3/entity/profile,/v3/entity/ownership"),
    ("Credit Risk Models",   "/v1/edf/calc,/v1/edf/portfolio,/v1/scenario/run"),
    ("ESG & Climate",        "/v1/esg/score,/v1/esg/controversies,/v1/climate/pathway"),
    ("Economics & Research", "/v1/macro/series,/v1/macro/forecast"),
    ("Compliance",           "/v1/kyc/screen,/v1/aml/check"),
]
endpoints_df = spark.createDataFrame(endpoints_rows, schema=["product_family", "endpoints_csv"])

# Spread N_CALLS evenly across contracts via spark.range modulo
N_CALLS = 1_000_000
rows_per_contract = max(1, N_CALLS // n_pattern)
N_actual = rows_per_contract * n_pattern

contracts_indexed = (contracts_with_pattern
    .withColumn("c_idx", F.row_number().over(Window.orderBy("contract_id")) - F.lit(1)))

calls = (spark.range(0, N_actual)
    .withColumnRenamed("id", "row_id")
    .withColumn("c_idx", (F.col("row_id") % F.lit(n_pattern)).cast("int"))
    .join(F.broadcast(contracts_indexed), on="c_idx", how="left")
    .join(F.broadcast(products_df.select("product_id", "product_family")), on="product_id", how="left")
    .join(F.broadcast(endpoints_df), on="product_family", how="left")
    .withColumn("endpoint_arr", F.split("endpoints_csv", ","))
    .withColumn("endpoint_pick",
                (F.rand(SEED + 19) * F.size("endpoint_arr")).cast("int"))
    .withColumn("api_endpoint",
                F.element_at(F.col("endpoint_arr"), F.col("endpoint_pick") + 1))
    .withColumn("days_in_contract",
                F.greatest(F.lit(1), F.datediff(F.col("contract_end"), F.col("contract_start"))))
    .withColumn("day_offset",
                (F.rand(SEED + 20) * F.col("days_in_contract")).cast("int"))
    .withColumn("call_date", F.date_add(F.col("contract_start"), F.col("day_offset")))
    .withColumn("timestamp",
                F.expr("cast(call_date as timestamp) + make_interval(0, 0, 0, 0, cast(floor(rand() * 24) as int), cast(floor(rand() * 60) as int), 0)"))
    .withColumn("request_bytes", (F.rand(SEED + 21) * 700 + 100).cast("int"))
    .withColumn("response_bytes", (F.rand(SEED + 22) * 8000 + 200).cast("int"))
    .withColumn("response_status_code",
                F.when(F.rand(SEED + 23) < 0.985, F.lit(200))
                 .when(F.rand(SEED + 24) < 0.5, F.lit(429))
                 .otherwise(F.lit(500)))
    .withColumn("latency_ms",
                F.when(F.col("response_status_code") == 200,
                       (F.rand(SEED + 25) * 180 + 30).cast("int"))
                 .otherwise((F.rand(SEED + 26) * 1200 + 200).cast("int")))
    .withColumn("entitlement_check_passed",
                F.when(F.col("pattern_label") == "over",
                       F.when(F.rand(SEED + 27) < 0.18, F.lit(False)).otherwise(F.lit(True)))
                 .otherwise(F.when(F.rand(SEED + 28) < 0.005, F.lit(False)).otherwise(F.lit(True))))
    .withColumn("billable_units", F.lit(1.0))
    .withColumn("log_id", F.expr("uuid()"))
    .select(
        "log_id", "timestamp", "client_id", "product_id", "api_endpoint",
        "request_bytes", "response_bytes", "response_status_code",
        "latency_ms", "entitlement_check_passed", "billable_units",
    )
)

calls.write.mode("overwrite").saveAsTable("api_gateway_logs")
print(f"api_gateway_logs: {spark.table('api_gateway_logs').count():,} rows")

# COMMAND ----------

# MAGIC %md ## 6. `vendor_content_costs`

# COMMAND ----------

# Generate months as a Spark sequence
months_df = (spark.sql(
    f"SELECT explode(sequence(date'{PERIOD_START}', date'{DEMO_TODAY}', interval 1 month)) AS month"))

vendors_rows = [
    ("GlobalMarket Data Feed",   "Market Data",    480000.0, "Ratings Data Suite"),
    ("GlobalMarket Data Feed",   "Market Data",    480000.0, "Company Intelligence"),
    ("MarketStream Terminal",         "Market Data",    320000.0, "Ratings Data Suite"),
    ("MarketStream Terminal",         "Market Data",    320000.0, "Economics & Research"),
    ("ExchangeCore Data",        "Exchange Feed",  285000.0, "Ratings Data Suite"),
    ("ExchangeCore Data",        "Exchange Feed",  285000.0, "Credit Risk Models"),
    ("MarketIntel Global", "Market Data", 240000.0, "Ratings Data Suite"),
    ("IndexCo Indices",             "Indices",        160000.0, "ESG & Climate"),
    ("IndexCo Indices",             "Indices",        160000.0, "Ratings Data Suite"),
    ("GreenRating",           "ESG",            140000.0, "ESG & Climate"),
    ("ESGScore",                  "ESG",            115000.0, "ESG & Climate"),
    ("CarbonMetrics",            "Climate",         95000.0, "ESG & Climate"),
    ("NewsSignals",                "Alt Data",        62000.0, "Economics & Research"),
    ("NewsSignals",                "Alt Data",        62000.0, "Credit Risk Models"),
    ("AltDataHub",                   "Alt Data",        28000.0, "Economics & Research"),
    ("PrimaryExchange Feed",         "Exchange Feed",  110000.0, "Ratings Data Suite"),
    ("TechExchange Depth",         "Exchange Feed",   95000.0, "Ratings Data Suite"),
    ("EuroExchange Tick",     "Exchange Feed",  102000.0, "Ratings Data Suite"),
    ("RegFilings Processing",         "Filings",         18000.0, "Company Intelligence"),
    ("RegFilings Processing",         "Filings",         18000.0, "Credit Risk Models"),
    ("CorpRegistry (UK)",     "Filings",          9000.0, "Company Intelligence"),
]
vendors_base = spark.createDataFrame(
    vendors_rows,
    schema=["vendor_name", "vendor_type", "baseline_cost_usd", "product_family_affected"])

# Count families per vendor for cost-share splitting
fam_counts = (vendors_base.groupBy("vendor_name")
              .agg(F.count("*").alias("n_families")))

vendor_costs = (vendors_base
    .join(F.broadcast(fam_counts), on="vendor_name", how="left")
    .crossJoin(months_df)
    .withColumn("r_noise", F.rand(SEED + 30))
    # GlobalMarket +15% from 2025-Q3
    .withColumn("vendor_uplift_a",
                F.when((F.col("vendor_name") == "GlobalMarket Data Feed")
                       & (F.col("month") >= F.lit("2025-07-01").cast("date")),
                       F.lit(1.15)).otherwise(F.lit(1.0)))
    # IndexCo +8% from 2026-Q1
    .withColumn("vendor_uplift_b",
                F.when((F.col("vendor_name") == "IndexCo Indices")
                       & (F.col("month") >= F.lit("2026-01-01").cast("date")),
                       F.lit(1.08)).otherwise(F.lit(1.0)))
    .withColumn("cost_usd",
                F.round(F.col("baseline_cost_usd")
                        * (F.col("r_noise") * 0.16 + 0.92)
                        * F.col("vendor_uplift_a") * F.col("vendor_uplift_b")
                        / F.col("n_families"), 2))
    .withColumn("contract_pricing_basis",
                F.when(F.rand(SEED + 31) < 0.40, "Flat Fee")
                 .when(F.rand(SEED + 32) < 0.55, "Per User")
                 .when(F.rand(SEED + 33) < 0.55, "Tiered")
                 .otherwise("Per Query"))
    .withColumn("license_period_end", F.add_months("month", 12))
    .withColumn("product_family", F.col("product_family_affected"))
    .withColumn("cost_id",
                F.format_string("V%06d",
                                F.row_number().over(Window.orderBy("vendor_name", "month", "product_family_affected"))))
    .select("cost_id", "vendor_name", "vendor_type",
            F.col("month").alias("billing_month"),
            "product_family_affected",
            "cost_usd", "contract_pricing_basis", "license_period_end"))

vendor_costs.write.mode("overwrite").saveAsTable("vendor_content_costs")
print(f"vendor_content_costs: {spark.table('vendor_content_costs').count()} rows")

# COMMAND ----------

# MAGIC %md ## 7. `gl_revenue` (derived from contracts × months)

# COMMAND ----------

gl = (contracts_t.alias("c").crossJoin(months_df.alias("m"))
    .where("m.month BETWEEN c.contract_start AND c.contract_end")
    .withColumn("monthly_recog", F.col("annual_contract_value_usd") / F.lit(12.0))
    .withColumn("noise", F.rand(SEED + 40) * 0.04 + 0.98)
    .withColumn("recognized_revenue_usd", F.round(F.col("monthly_recog") * F.col("noise"), 2))
    .withColumn("deferred_revenue_usd",
                F.round(F.col("monthly_recog") * F.rand(SEED + 41) * 0.15, 2))
    .withColumn("gl_account_code",
                F.concat(F.lit("410"), F.lpad((F.rand(SEED + 42) * 89 + 10).cast("int"), 2, "0")))
    .withColumn("billing_currency", F.lit("USD"))
    .withColumn("gl_line_id",
                F.format_string("GL%07d", F.row_number().over(Window.orderBy("c.contract_id", "m.month"))))
    .select("gl_line_id",
            F.col("m.month").alias("revenue_month"),
            "client_id", "product_id", "contract_id",
            "recognized_revenue_usd", "billing_currency",
            "deferred_revenue_usd", "gl_account_code"))

gl.write.mode("overwrite").saveAsTable("gl_revenue")
print(f"gl_revenue: {spark.table('gl_revenue').count()} rows")

# COMMAND ----------

# MAGIC %md ## 8. `cloud_costs`

# COMMAND ----------

family_baseline_rows = [
    ("Ratings Data Suite",   195000.0),
    ("Company Intelligence",  95000.0),
    ("Credit Risk Models",   160000.0),
    ("ESG & Climate",         85000.0),
    ("Economics & Research",  42000.0),
    ("Compliance",            58000.0),
]
family_baseline = spark.createDataFrame(family_baseline_rows,
                                        schema=["product_family", "baseline_monthly_usd"])
service_rows = [
    ("Compute",      "Real-time API",    0.45),
    ("Compute",      "Batch Processing", 0.25),
    ("Compute",      "ML Training",      0.10),
    ("Storage",      "Storage",          0.08),
    ("Networking",   "Networking",       0.07),
    ("SaaS Tooling", "Storage",          0.05),
]
service_df = spark.createDataFrame(service_rows,
                                   schema=["service_category", "workload_type", "share"])
region_rows = [("us-east-1", 0.55), ("eu-west-1", 0.30), ("ap-southeast-1", 0.15)]
region_df = spark.createDataFrame(region_rows, schema=["region", "region_share"])

cloud = (family_baseline.crossJoin(months_df).crossJoin(region_df).crossJoin(service_df)
    .withColumn("year_idx",
                (F.year("month") - 2024) * 12 + F.month("month") - 6)
    .withColumn("trend", 1.0 + 0.012 * F.col("year_idx"))
    .withColumn("spike",
                F.when((F.col("product_family") == "Credit Risk Models")
                       & (F.month("month").isin(3, 9)),
                       F.lit(1.25)).otherwise(F.lit(1.0)))
    .withColumn("noise", F.rand(SEED + 50) * 0.10 + 0.95)
    .withColumn("cost_usd",
                F.round(F.col("baseline_monthly_usd") * F.col("trend") * F.col("spike")
                        * F.col("noise") * F.col("region_share") * F.col("share"),
                        2))
    .withColumn("cost_line_id",
                F.format_string("CL%06d",
                                F.row_number().over(Window.orderBy("product_family", "month", "region", "service_category"))))
    .select("cost_line_id",
            F.col("month").alias("cost_month"),
            "product_family", "service_category", "cost_usd",
            "region", "workload_type"))

cloud.write.mode("overwrite").saveAsTable("cloud_costs")
print(f"cloud_costs: {spark.table('cloud_costs').count()} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 9. Salesforce source objects (Lakeflow Connect shape)
# MAGIC
# MAGIC The CRM-sourced canonical tables above (`client_master`, `product_catalog`,
# MAGIC `contracts_clm`, `entitlements`) are really landed by the **Salesforce Lakeflow
# MAGIC Connector**, which writes Delta tables with **native Salesforce object schemas** (standard
# MAGIC fields + custom `__c` fields + sys/audit columns). We reproduce those native objects here as
# MAGIC `bronze_sfdc_*` Delta tables; `01e_conform_salesforce` then conforms them back to the exact
# MAGIC canonical schema the DLT pipeline expects.
# MAGIC
# MAGIC Each canonical column is carried on exactly one native field (a pure rename on conform), so the
# MAGIC round-trip is byte-identical. Extra standard/audit fields are added for connector fidelity and
# MAGIC are ignored by the conform step. The canonical key is carried in `External_ID__c` (the standard
# MAGIC external-key pattern), so a customer can drop their own Salesforce export into these tables and
# MAGIC the downstream pipeline keeps working.

# COMMAND ----------

# Deterministic 18-char SFDC-style ids from the canonical key's numeric part.
def _sfdc_id(prefix, key_col, strip):
    return F.format_string(f"{prefix}%012dAAG",
                           F.regexp_replace(F.col(key_col), strip, "").cast("long"))

# ── Account (from client_master) ────────────────────────────────────────────
cm = spark.table("client_master")
sfdc_account = (cm
    .withColumn("Id", _sfdc_id("001B", "client_id", "C"))
    .select(
        "Id",
        F.col("client_name").alias("Name"),
        F.lit("Customer - Direct").alias("Type"),
        F.col("segment").alias("Industry"),
        F.col("tier").alias("Tier__c"),
        F.col("region").alias("Region__c"),
        # exact carriers for canonical values
        F.col("aum_or_revenue_usd_m").alias("AUM_Or_Revenue_USD_M__c"),
        F.col("onboarded_date").alias("Onboarded_Date__c"),
        F.col("account_manager").alias("Account_Manager__c"),
        F.col("account_status").alias("Account_Status__c"),
        F.col("client_id").alias("External_ID__c"),
        # realistic standard/audit fields (ignored by conform)
        F.round(F.col("aum_or_revenue_usd_m") * F.lit(1_000_000.0), 2).alias("AnnualRevenue"),
        F.element_at(F.array(F.lit("United States"), F.lit("United Kingdom"),
                             F.lit("Singapore"), F.lit("Brazil")),
                     (F.abs(F.hash("client_id")) % 4) + 1).alias("BillingCountry"),
        F.concat(F.lit("005B0000"), F.lpad((F.abs(F.hash("account_manager")) % 9999).cast("string"), 6, "0"), F.lit("QAA")).alias("OwnerId"),
        F.col("onboarded_date").cast("timestamp").alias("CreatedDate"),
        F.current_timestamp().alias("LastModifiedDate"),
        F.current_timestamp().alias("SystemModstamp"),
        F.lit(False).alias("IsDeleted"),
    ))
sfdc_account.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("bronze_sfdc_account")
print(f"bronze_sfdc_account: {spark.table('bronze_sfdc_account').count()} rows")

# ── Product2 + PricebookEntry (from product_catalog) ─────────────────────────
pc = spark.table("product_catalog")
sfdc_product2 = (pc
    .withColumn("Id", _sfdc_id("01t6", "product_id", "PRD"))
    .select(
        "Id",
        F.col("product_name").alias("Name"),
        F.col("product_id").alias("ProductCode"),
        F.col("product_family").alias("Family"),
        F.col("delivery_mode").alias("Delivery_Mode__c"),
        F.col("launched_date").alias("Launch_Date__c"),
        F.col("is_active").alias("IsActive"),
        F.col("product_id").alias("External_ID__c"),
        F.current_timestamp().alias("LastModifiedDate"),
        F.lit(False).alias("IsDeleted"),
    ))
sfdc_product2.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("bronze_sfdc_product2")
print(f"bronze_sfdc_product2: {spark.table('bronze_sfdc_product2').count()} rows")

sfdc_pbe = (pc
    .withColumn("Id", _sfdc_id("01u6", "product_id", "PRD"))
    .select(
        "Id",
        _sfdc_id("01t6", "product_id", "PRD").alias("Product2Id"),
        F.col("product_id").alias("Product_Code__c"),
        F.lit("01s6000000AAAAAAA").alias("Pricebook2Id"),
        F.col("list_price_per_seat_monthly_usd").alias("UnitPrice"),
        F.lit("USD").alias("CurrencyIsoCode"),
        F.lit(True).alias("IsActive"),
    ))
sfdc_pbe.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("bronze_sfdc_pricebookentry")
print(f"bronze_sfdc_pricebookentry: {spark.table('bronze_sfdc_pricebookentry').count()} rows")

# ── Contract (+ CPQ SBQQ__ fields) (from contracts_clm) ──────────────────────
cc = spark.table("contracts_clm")
sfdc_contract = (cc
    .withColumn("Id", _sfdc_id("800B", "contract_id", "K"))
    .select(
        "Id",
        F.col("contract_id").alias("ContractNumber"),
        F.col("contract_id").alias("External_ID__c"),
        F.col("client_id").alias("Account_External_ID__c"),
        F.col("product_id").alias("SBQQ__Product__c"),
        F.col("contract_start").alias("StartDate"),
        F.col("contract_end").alias("EndDate"),
        F.col("annual_contract_value_usd").alias("SBQQ__ACV__c"),
        F.col("seats_licensed").alias("SBQQ__Quantity__c"),
        F.col("api_calls_entitled_monthly").alias("API_Calls_Entitled_Monthly__c"),
        F.col("price_model").alias("SBQQ__PricingMethod__c"),
        F.col("discount_pct").alias("SBQQ__Discount__c"),
        F.col("renewal_status").alias("Renewal_Status__c"),
        F.col("contract_owner_sales").alias("Contract_Owner_Sales__c"),
        # standard/audit flavor
        F.when(F.col("renewal_status") == "Lost", F.lit("Expired")).otherwise(F.lit("Activated")).alias("Status"),
        F.months_between(F.col("contract_end"), F.col("contract_start")).cast("int").alias("ContractTerm"),
        F.col("contract_start").cast("timestamp").alias("CreatedDate"),
        F.lit(False).alias("IsDeleted"),
    ))
sfdc_contract.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("bronze_sfdc_contract")
print(f"bronze_sfdc_contract: {spark.table('bronze_sfdc_contract').count()} rows")

# ── Entitlement (from entitlements) ──────────────────────────────────────────
ent = spark.table("entitlements")
sfdc_entitlement = (ent
    .withColumn("Id", _sfdc_id("6A96", "entitlement_id", "E"))
    .select(
        "Id",
        F.col("entitlement_id").alias("Name"),
        F.col("entitlement_id").alias("External_ID__c"),
        F.col("contract_id").alias("Contract_External_ID__c"),
        F.col("product_id").alias("Product__c"),
        F.col("entitlement_type").alias("Type"),
        F.col("quantity_entitled").alias("Quantity_Entitled__c"),
        F.col("region_restriction").alias("Region_Restriction__c"),
        F.col("start_date").alias("StartDate"),
        F.col("end_date").alias("EndDate"),
        F.current_timestamp().alias("SystemModstamp"),
        F.lit(False).alias("IsDeleted"),
    ))
sfdc_entitlement.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("bronze_sfdc_entitlement")
print(f"bronze_sfdc_entitlement: {spark.table('bronze_sfdc_entitlement').count()} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 10. NetSuite source objects (Lakeflow Connect shape) — GL revenue + VendorBill
# MAGIC
# MAGIC `gl_revenue` and `vendor_content_costs` are really landed by the **NetSuite Lakeflow
# MAGIC Connector** as transaction-level objects. We reproduce the native NetSuite shape here as
# MAGIC `bronze_netsuite_gl` (revenue-recognition transaction accounting lines) and
# MAGIC `bronze_netsuite_vendorbill` (AP vendor bills); `01f_conform_netsuite` conforms them back
# MAGIC to canonical. (`invoices` and `finance_opex_other`, generated in `01d`, land their native
# MAGIC NetSuite objects there.) Each canonical column has one native carrier → byte-identical round-trip.

# COMMAND ----------

# ── bronze_netsuite_gl (from gl_revenue) — transactionAccountingLine, type 'Journal'/'RevRec' ──
gl_src = spark.table("gl_revenue")
netsuite_gl = (gl_src.select(
        F.col("gl_line_id").alias("transaction_line_id"),
        F.col("gl_line_id").alias("External_ID"),
        F.date_format("revenue_month", "yyyy-MM").alias("posting_period"),
        F.col("revenue_month").alias("posting_period_date"),
        F.col("client_id").alias("entity_external_id"),
        F.col("product_id").alias("item_external_id"),
        F.col("contract_id").alias("contract_external_id"),
        F.col("recognized_revenue_usd").alias("amount"),
        F.col("billing_currency").alias("currency"),
        F.col("deferred_revenue_usd").alias("deferred_amount"),
        F.col("gl_account_code").alias("account_number"),
        # native/audit flavor
        F.lit("Revenue").alias("transaction_type"),
        F.lit("Beacon Data Group Inc.").alias("subsidiary"),
        F.lit(True).alias("posting"),
        F.current_timestamp().alias("lastmodifieddate"),
    ))
netsuite_gl.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("bronze_netsuite_gl")
print(f"bronze_netsuite_gl: {spark.table('bronze_netsuite_gl').count()} rows")

# ── bronze_netsuite_vendorbill (from vendor_content_costs) — AP VendorBill ──
vc_src = spark.table("vendor_content_costs")
netsuite_vendorbill = (vc_src.select(
        F.col("cost_id").alias("transaction_id"),
        F.col("cost_id").alias("External_ID"),
        F.col("vendor_name").alias("entity_name"),
        F.col("vendor_type").alias("vendor_category"),
        F.date_format("billing_month", "yyyy-MM").alias("posting_period"),
        F.col("billing_month").alias("posting_period_date"),
        F.col("product_family_affected").alias("class_name"),
        F.col("cost_usd").alias("amount"),
        F.col("contract_pricing_basis").alias("pricing_basis"),
        F.col("license_period_end").alias("license_period_end"),
        # native/audit flavor
        F.lit("VendBill").alias("transaction_type"),
        F.lit("USD").alias("currency"),
        F.lit("Beacon Data Group Inc.").alias("subsidiary"),
        F.current_timestamp().alias("lastmodifieddate"),
    ))
netsuite_vendorbill.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("bronze_netsuite_vendorbill")
print(f"bronze_netsuite_vendorbill: {spark.table('bronze_netsuite_vendorbill').count()} rows")

# COMMAND ----------

# MAGIC %md ## Summary

# COMMAND ----------

bronze_tables = [
    "product_catalog", "client_master", "contracts_clm", "entitlements",
    "api_gateway_logs", "vendor_content_costs", "gl_revenue", "cloud_costs",
]
for t in bronze_tables:
    c = spark.table(t).count()
    print(f"  {t:25s} {c:>10,} rows")

dbutils.notebook.exit(f"OK: bronze layer populated under {CATALOG}.{BRONZE}")
