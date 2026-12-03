# Databricks notebook source
# MAGIC %md
# MAGIC # Daily Pricing Refresh
# MAGIC
# MAGIC Generates a fresh Bloomberg pricing snapshot for all securities and writes it
# MAGIC to the landing zone volume so Auto Loader picks it up on the next pipeline
# MAGIC refresh.  Designed to run as a daily Lakeflow Job.

# COMMAND ----------

import random
import string
from datetime import date, datetime

import pandas as pd

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configuration

# COMMAND ----------

CATALOG = spark.conf.get("target_catalog", "ironshore_capital_catalog")
LANDING = f"/Volumes/{CATALOG}/bronze/landing/bloomberg_reference"
PRICING_DATE = date.today()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Read current Bloomberg reference to get the security universe

# COMMAND ----------

ref_df = spark.read.table(f"{CATALOG}.bronze.bloomberg_reference")

# Deduplicate to latest snapshot per security
from pyspark.sql import functions as F, Window

w = Window.partitionBy("ID_BB_UNIQUE").orderBy(F.col("PRICING_DATE").desc())
current = (
    ref_df
    .withColumn("_rn", F.row_number().over(w))
    .filter(F.col("_rn") == 1)
    .drop("_rn", "_ingested_at", "_source_file", "_rescued_data")
    .toPandas()
)

print(f"Loaded {len(current)} securities from bronze.bloomberg_reference")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Generate new prices with realistic daily moves

# COMMAND ----------

def jitter_price(px, is_bond=False):
    """Apply a realistic daily price move."""
    if px is None or pd.isna(px):
        return None
    px = float(px)
    # Bonds move less than equities
    max_move = 0.005 if is_bond else 0.03
    change = random.uniform(-max_move, max_move)
    new_px = round(px * (1 + change), 4)
    return max(new_px, 0.01)  # floor at 1 cent


rows = []
for _, sec in current.iterrows():
    px_last = sec.get("PX_LAST")
    is_bond = sec.get("MARKET_SECTOR_DES") == "Corp"

    new_px = jitter_price(px_last, is_bond)
    old_px = float(px_last) if px_last is not None and not pd.isna(px_last) else None

    rows.append({
        "ID_BB_UNIQUE": sec["ID_BB_UNIQUE"],
        "FIGI": sec["FIGI"],
        "COMPOSITE_FIGI": sec["COMPOSITE_FIGI"],
        "ID_ISIN": sec["ID_ISIN"],
        "ID_CUSIP": sec["ID_CUSIP"],
        "ID_SEDOL1": sec["ID_SEDOL1"],
        "TICKER": sec["TICKER"],
        "NAME": sec["NAME"],
        "SECURITY_TYP": sec["SECURITY_TYP"],
        "MARKET_SECTOR_DES": sec["MARKET_SECTOR_DES"],
        "CRNCY": sec["CRNCY"],
        "EXCH_CODE": sec["EXCH_CODE"],
        "COUNTRY_ISO": sec["COUNTRY_ISO"],
        "INDUSTRY_SECTOR": sec["INDUSTRY_SECTOR"],
        "INDUSTRY_GROUP": sec["INDUSTRY_GROUP"],
        "INDUSTRY_SUBGROUP": sec["INDUSTRY_SUBGROUP"],
        "RTG_SP": sec["RTG_SP"],
        "RTG_MOODY": sec["RTG_MOODY"],
        "RTG_FITCH": sec["RTG_FITCH"],
        "PX_LAST": new_px,
        "PX_BID": round(new_px - random.uniform(0.01, 0.50), 4) if new_px else None,
        "PX_ASK": round(new_px + random.uniform(0.01, 0.50), 4) if new_px else None,
        "PX_VOLUME": random.randint(10000, 50000000) if new_px and not is_bond else None,
        "PX_CLOSE_1D": old_px,  # yesterday's close = previous PX_LAST
        "CPN": sec["CPN"],
        "MATURITY": sec["MATURITY"],
        "YLD_YTM_MID": sec["YLD_YTM_MID"],
        "PRICING_DATE": PRICING_DATE,
    })

pricing_df = pd.DataFrame(rows)
print(f"Generated {len(pricing_df)} pricing records for {PRICING_DATE}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Write to landing zone volume

# COMMAND ----------

# Convert datetime columns to UTC to match existing schema
for col in pricing_df.columns:
    if pd.api.types.is_datetime64_any_dtype(pricing_df[col]):
        pricing_df[col] = pd.to_datetime(pricing_df[col], utc=True)

output_path = f"{LANDING}/bloomberg_pricing_{PRICING_DATE.isoformat()}.parquet"

spark_df = spark.createDataFrame(pricing_df)
spark_df.coalesce(1).write.mode("overwrite").parquet(output_path)

print(f"Written pricing snapshot to {output_path}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Trigger pipeline refresh for pricing tables

# COMMAND ----------

# The pipeline refresh is handled by the job orchestration (downstream task).
# Log summary for job run output.
display(
    spark.createDataFrame(pricing_df)
    .select("PRICING_DATE", "ID_CUSIP", "TICKER", "NAME", "PX_LAST", "PX_CLOSE_1D", "PX_BID", "PX_ASK")
    .orderBy(F.abs(F.col("PX_LAST") - F.col("PX_CLOSE_1D")).desc())
    .limit(20)
)

print(f"\nDaily pricing refresh complete: {len(pricing_df)} securities updated for {PRICING_DATE}")
