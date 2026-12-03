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
# MAGIC %sql DESCRIBE {catalog}.{schema}.self_test_wo_response

# COMMAND ----------

# MAGIC %sql DESCRIBE {catalog}.{schema}.self_train

# COMMAND ----------

# MAGIC %sql DESCRIBE {catalog}.{schema}.submission