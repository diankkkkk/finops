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
from pyspark.sql.functions import lower, col, when

# COMMAND ----------

# Load unstructured tables
calls = spark.table(f"{DB}.call_transcripts")
docs = spark.table(f"{DB}.policy_documents")

# COMMAND ----------

# Process Call Transcripts
calls_cleaned = calls.withColumn(
    "mentions_investment", when(lower(col("transcript")).like("%investment%"), 1).otherwise(0)
).withColumn(
    "mentions_upgrade", when(lower(col("transcript")).like("%upgrade%"), 1).otherwise(0)
).withColumn(
    "mentions_dependents", when(lower(col("transcript")).like("%dependents%"), 1).otherwise(0)
)

# COMMAND ----------

# Process Policy Documents
docs_cleaned = docs.withColumn(
    "mentions_term_life", when(lower(col("document_text")).like("%term life%"), 1).otherwise(0)
).withColumn(
    "mentions_whole_life", when(lower(col("document_text")).like("%whole life%"), 1).otherwise(0)
).withColumn(
    "mentions_indexed_ul", when(lower(col("document_text")).like("%indexed ul%"), 1).otherwise(0)
).withColumn(
    "mentions_rider", when(lower(col("document_text")).like("%rider%"), 1).otherwise(0)
)

# COMMAND ----------

from pyspark.sql.functions import max

# Aggregate per Customer
calls_agg = calls_cleaned.groupBy("customer_id").agg(
    max("mentions_investment").alias("call_mentions_investment"),
    max("mentions_upgrade").alias("call_mentions_upgrade"),
    max("mentions_dependents").alias("call_mentions_dependents")
)

docs_agg = docs_cleaned.groupBy("customer_id").agg(
    max("mentions_term_life").alias("doc_mentions_term_life"),
    max("mentions_whole_life").alias("doc_mentions_whole_life"),
    max("mentions_indexed_ul").alias("doc_mentions_indexed_ul"),
    max("mentions_rider").alias("doc_mentions_rider")
)

# COMMAND ----------

# Join together and save
unstructured_signals = calls_agg.join(docs_agg, on="customer_id", how="outer").fillna(0)

unstructured_signals.write.mode("overwrite").saveAsTable(f"{DB}.unstructured_signals")