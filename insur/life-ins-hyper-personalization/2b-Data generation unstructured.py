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
# MAGIC %md
# MAGIC

# COMMAND ----------

# MAGIC %md
# MAGIC # 🧾 Guidance for Unstructured Data
# MAGIC # 
# MAGIC ## 📁 How customers would use it in production:
# MAGIC In a real implementation, unstructured data like call transcripts or policy documents would typically be uploaded to Unity Catalog Volumes (e.g., PDF, DOCX, or TXT files stored in cloud object storage). From there, it can be processed using Spark NLP, OCR, or document parsing pipelines.
# MAGIC
# MAGIC ## 🔄 How this demo works:
# MAGIC For demo purposes, we’ve simulated unstructured data (call transcripts and policy documents) as small, textual rows and stored them in Delta tables:
# MAGIC
# MAGIC - {catalog}.{schema}.call_transcripts
# MAGIC - {catalog}.{schema}.policy_documents
# MAGIC
# MAGIC This allows us to run end-to-end NLP and modeling in a reproducible and lightweight way — while showing the same structure you'd expect from real parsed documents.

# COMMAND ----------

# MAGIC %md
# MAGIC ### 📥 How to Upload Real Unstructured Data
# MAGIC
# MAGIC To use your own PDFs, DOCX, or TXT files:
# MAGIC 1. Create a Unity Catalog volume (e.g., `main.raw.documents`)
# MAGIC 2. Upload files via UI or CLI:
# MAGIC    - UI: Catalog → Volumes → Upload
# MAGIC    - CLI: Use `dbx`, `databricks fs cp`, or `dbutils.fs.cp`
# MAGIC 3. Read into Spark using `spark.read.text()` or appropriate document reader
# MAGIC

# COMMAND ----------

# libraries import
%pip install faker
from faker import Faker
import pandas as pd
import random
from datetime import datetime
fake = Faker()
random.seed(42)

# COMMAND ----------

# Simulate call transcripts
num_calls = 1000
call_transcripts = []

for i in range(num_calls):
    cust_id = f"CUST{random.randint(0, 999):04}"
    content = random.choice([
        "Customer asked about investment options.",
        "Interested in upgrading their current policy.",
        "Had questions about Whole Life vs Term insurance.",
        "Mentioned recent family changes and dependents.",
        "Not interested at this time.",
        "Requested a callback after reviewing policy documents.",
        "Needs help understanding Indexed UL product.",
        "Inquired about adding riders for spouse."
    ])
    call_transcripts.append({
        "customer_id": cust_id,
        "call_id": f"CALL{i:04}",
        "timestamp": fake.date_time_this_year(),
        "transcript": content
    })

# COMMAND ----------

# Create dataframe and write to it
call_df = pd.DataFrame(call_transcripts)
call_sdf = spark.createDataFrame(call_df)

call_sdf.write.mode("overwrite").saveAsTable(f"{DB}.call_transcripts")

# COMMAND ----------

# Simulate policy documents
policy_docs = []

for i in range(1000):
    cust_id = f"CUST{random.randint(0, 999):04}"
    text = random.choice([
        "This Term Life policy covers the insured for 20 years with a $500,000 death benefit.",
        "Whole Life coverage includes investment growth and lifetime protection.",
        "This Indexed UL policy links cash value growth to S&P 500 performance.",
        "Policy includes critical illness rider and child term rider.",
        "Standard Term policy with renewable option.",
        "Customer has converted from Term to Whole Life coverage.",
        "Rider added for accidental death coverage."
    ])
    policy_docs.append({
        "customer_id": cust_id,
        "document_id": f"POL_DOC{i:04}",
        "upload_date": fake.date_this_year(),
        "document_text": text
    })

# COMMAND ----------


policy_df = pd.DataFrame(policy_docs)
policy_sdf = spark.createDataFrame(policy_df)

policy_sdf.write.mode("overwrite").saveAsTable(f"{DB}.policy_documents")