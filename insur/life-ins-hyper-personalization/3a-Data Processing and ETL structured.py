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
# Load customer data
customers_df = spark.table(f"{DB}.customers").toPandas()

# COMMAND ----------

# Install libraries
%pip install fuzzywuzzy
from fuzzywuzzy import fuzz
from itertools import combinations

# COMMAND ----------

# Create duplicate function
def is_duplicate(c1, c2, name_thresh=85, email_thresh=90):
    name_score = fuzz.token_sort_ratio(c1["name"], c2["name"])
    email_score = fuzz.ratio(c1["email"], c2["email"])
    return name_score >= name_thresh and email_score >= email_thresh

# COMMAND ----------

#Create duplicate set
dupes = []
for a, b in combinations(customers_df.to_dict(orient="records"), 2):
    if is_duplicate(a, b):
        dupes.append((a["customer_id"], b["customer_id"]))

# COMMAND ----------

# Create duplicate DataFrame
import pandas as pd
dupe_pairs_df = pd.DataFrame(dupes, columns=["cust_id_1", "cust_id_2"])

from pyspark.sql.types import StructType, StructField, StringType

# COMMAND ----------

# Define schema
dupe_schema = StructType([
    StructField("cust_id_1", StringType(), True),
    StructField("cust_id_2", StringType(), True)
])

# COMMAND ----------

# Create DataFrame safely
if dupes:
    dupe_pairs_df = pd.DataFrame(dupes, columns=["cust_id_1", "cust_id_2"])
    dupe_sdf = spark.createDataFrame(dupe_pairs_df)
else:
    # Create an empty Spark DataFrame with predefined schema
    dupe_sdf = spark.createDataFrame([], dupe_schema)

display(dupe_sdf)

# COMMAND ----------

# Deduplicate and Save customers_silver
clean_customers_df = customers_df.drop_duplicates(subset=["name", "email"])
clean_customers_sdf = spark.createDataFrame(clean_customers_df)

# COMMAND ----------

clean_customers_sdf.write \
    .option("overwriteSchema", "true") \
    .mode("overwrite") \
    .saveAsTable(f"{DB}.customers_silver")

# COMMAND ----------

# Clean policies and transactions to silver
policies_sdf = spark.table(f"{DB}.policies")
transactions_sdf = spark.table(f"{DB}.transactions")

# COMMAND ----------

# Filter for valid policies
policies_silver = policies_sdf.filter("customer_id IS NOT NULL AND coverage_amount > 0")
policies_silver.write.mode("overwrite").saveAsTable(f"{DB}.policies_silver")

# COMMAND ----------

# Join transactions to valid policy IDs
valid_policy_ids = policies_silver.select("policy_id").distinct()
transactions_silver = transactions_sdf.join(valid_policy_ids, on="policy_id", how="inner")
transactions_silver.write.mode("overwrite").saveAsTable(f"{DB}.transactions_silver")

# COMMAND ----------

# Normalize column types
from pyspark.sql.functions import col

customers_cleaned = clean_customers_sdf \
    .withColumn("income", col("income").cast("double")) \
    .withColumn("dependents", col("dependents").cast("int"))

# COMMAND ----------

customers_cleaned.write \
    .option("overwriteSchema", "true") \
    .mode("overwrite") \
    .saveAsTable(f"{DB}.customers_silver")

# COMMAND ----------

spark.sql("DESCRIBE TABLE {catalog}.{schema}.customers_silver").show()