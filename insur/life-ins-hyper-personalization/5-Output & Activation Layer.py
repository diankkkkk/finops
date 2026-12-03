# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC ### Demo configuration
# MAGIC Catalog/schema are parameterized via widgets so the demo runs in any workspace.
# MAGIC Defaults follow the FINS Demo Gateway convention (sub-vertical catalog, demo schema).

# COMMAND ----------

dbutils.widgets.text("catalog", "insurance")
dbutils.widgets.text("schema", "life_ins_hyper_personalization")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
DB = f"{CATALOG}.{SCHEMA}"

spark.sql(f"CREATE CATALOG IF NOT EXISTS {CATALOG}")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {DB}")
spark.sql(f"USE CATALOG {CATALOG}")
spark.sql(f"USE SCHEMA {SCHEMA}")
## Add Segmentation Flags (Simple Rule-Based Columns)
from pyspark.sql.functions import when

# COMMAND ----------

# Reload your final prediction table if needed
preds = spark.table(f"{DB}.final_clustered")
preds_alias = preds.alias("p")
customers = spark.table(f"{DB}.customers_silver")
cust_alias = customers.select("customer_id", "occupation", "income", "dependents").alias("c")

# COMMAND ----------

# Rejoin customer metadata (for segmentation)
preds_joined = preds_alias.join(cust_alias, on="customer_id", how="left")

# COMMAND ----------

preds_joined.printSchema()

# COMMAND ----------

#List columns explicitly and avoid duplicates
from pyspark.sql.functions import col

segmented_cleaned = preds_joined.select(
    col("customer_id"),
    col("p.predicted_label"),
    col("p.num_policies"),
    col("c.income"),
    col("c.occupation"),
    col("c.dependents")
)

# COMMAND ----------

# Add Segmentation Columns
segmented_cleaned = segmented_cleaned \
    .withColumn("segment_lead_high_propensity", when(col("predicted_label") == 1, 1).otherwise(0)) \
    .withColumn("segment_high_net_worth", when(col("income") > 200000, 1).otherwise(0)) \
    .withColumn("segment_professional", when(col("occupation").isin("Doctor", "Lawyer", "Entrepreneur"), 1).otherwise(0)) \
    .withColumn("segment_uninsured_dependents", when((col("num_policies") == 0) & (col("dependents") > 0), 1).otherwise(0))

# COMMAND ----------

# Save to Unity Catalog
segmented_cleaned.write \
    .mode("overwrite") \
    .option("overwriteSchema", "true") \
    .saveAsTable(f"{DB}.activation_segments")