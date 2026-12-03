# Databricks notebook source
# MAGIC %md
# MAGIC # AFC Demo — create the isolated demo catalog
# MAGIC Unlike the shippable suite, the standalone narrative demo owns its catalog lifecycle.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_demo", "Demo catalog")
catalog = dbutils.widgets.get("catalog").strip()
import re
if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", catalog):
    raise ValueError(f"Unsafe demo catalog identifier: {catalog!r}")
catalog_exists = any(
    row["catalog"] == catalog
    for row in spark.sql("SHOW CATALOGS").select("catalog").collect()
)
if not catalog_exists:
    spark.sql(f"CREATE CATALOG `{catalog}` COMMENT 'Isolated AFC narrative demo catalog'")
print(f"Demo catalog ready: {catalog}")
