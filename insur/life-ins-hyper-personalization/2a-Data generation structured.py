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
#Setup
!pip install faker

# COMMAND ----------

##Data Generation Script (Customer, Policy, Transactions, Labels)

#Import libraries
from faker import Faker
import pandas as pd
import random
import numpy as np
from datetime import datetime, timedelta

# COMMAND ----------

#Set seed variable for faker library
fake = Faker()
Faker.seed(42)
random.seed(42)
np.random.seed(42)

# COMMAND ----------

#Set variables for number of customers and policy types
NUM_CUSTOMERS = 1000
POLICY_TYPES = ['Term', 'Whole Life', 'Indexed UL', 'None']

# COMMAND ----------

#Create Customer table
customers = []

for i in range(NUM_CUSTOMERS):
    age = random.randint(25, 70)
    income = round(np.random.normal(120000, 40000), -3)
    occupation = random.choice(['Engineer', 'Doctor', 'Teacher', 'Lawyer', 'Entrepreneur', 'Consultant', 'Artist', 'Other'])
    dependents = random.choices([0, 1, 2, 3], weights=[0.2, 0.3, 0.3, 0.2])[0]
    
    customers.append({
        'customer_id': f"CUST{i:04}",
        'name': fake.name(),
        'email': fake.email(),
        'phone': fake.phone_number(),
        'age': age,
        'gender': random.choice(['M', 'F']),
        'marital_status': random.choice(['Single', 'Married', 'Divorced']),
        'dependents': dependents,
        'income': max(income, 30000),
        'occupation': occupation
    })

customers_df = pd.DataFrame(customers)

# Display a sample in the notebook. Data is persisted to Unity Catalog tables
# elsewhere in the pipeline (saveAsTable), not to local files or DBFS.
display(customers_df.head())


# COMMAND ----------

#Create Policy table
policies = []

for cust in customers_df.itertuples():
    num_policies = random.choices([0, 1, 2], weights=[0.2, 0.6, 0.2])[0]
    if num_policies == 0:
        policies.append({
            'customer_id': cust.customer_id,
            'policy_id': None,
            'product_type': 'None',
            'coverage_amount': 0,
            'premium_paid': 0,
            'start_date': None
        })
    else:
        for p in range(num_policies):
            product = random.choice(['Term', 'Whole Life', 'Indexed UL'])
            coverage = random.randint(100_000, 1_000_000)
            premium = int(coverage * random.uniform(0.005, 0.02))
            start = fake.date_between(start_date='-10y', end_date='-30d')
            policies.append({
                'customer_id': cust.customer_id,
                'policy_id': f"POL{cust.customer_id[-4:]}_{p+1}",
                'product_type': product,
                'coverage_amount': coverage,
                'premium_paid': premium,
                'start_date': start
            })

policies_df = pd.DataFrame(policies)

# Display in notebook
display(policies_df.head())


# COMMAND ----------

#Create Transactions Table
transactions = []

for policy in policies_df.itertuples():
    if pd.isnull(policy.policy_id):
        continue
    for i in range(random.randint(6, 24)):  # months of payments
        tx_date = policy.start_date + timedelta(days=30 * i)
        transactions.append({
            'customer_id': policy.customer_id,
            'policy_id': policy.policy_id,
            'payment_date': tx_date,
            'premium_paid': policy.premium_paid,
            'payment_status': random.choices(['On-time', 'Late', 'Missed'], weights=[0.85, 0.1, 0.05])[0]
        })

transactions_df = pd.DataFrame(transactions)

# Display in notebook
display(transactions_df.head())

# COMMAND ----------

#Create Labels table(Did they buy another product?)
def label_cross_sell(row):
    # Simple logic: higher income and already has term coverage → likely upsell
    if row['income'] > 150_000 and row['dependents'] > 0 and row['product_type'] == 'Term':
        return 1
    else:
        return random.choices([0, 1], weights=[0.85, 0.15])[0]

merged = pd.merge(customers_df, policies_df[policies_df['product_type'] != 'None'], on='customer_id', how='left')
merged['label_cross_sell'] = merged.apply(label_cross_sell, axis=1)
labels_df = merged[['customer_id', 'label_cross_sell']].drop_duplicates()

# Display in notebook
display(labels_df.head())

# COMMAND ----------

##Store tables in UC

#Set Catalog and Schema
spark.sql(f"USE CATALOG {CATALOG}")
spark.sql(f"USE SCHEMA {SCHEMA}")

# COMMAND ----------

# Convert Pandas DataFrames to Spark DataFrames
customers_sdf = spark.createDataFrame(customers_df)
policies_sdf = spark.createDataFrame(policies_df)
transactions_sdf = spark.createDataFrame(transactions_df)
labels_sdf = spark.createDataFrame(labels_df)

# COMMAND ----------

# Write tables
customers_sdf.write.mode("overwrite").saveAsTable("customers")
policies_sdf.write.mode("overwrite").saveAsTable("policies")
transactions_sdf.write.mode("overwrite").saveAsTable("transactions")
labels_sdf.write.mode("overwrite").saveAsTable("labels_cross_sell")

# COMMAND ----------

# Save as Managed Delta Tables
customers_sdf.write.mode("overwrite").saveAsTable("customers")
policies_sdf.write.mode("overwrite").saveAsTable("policies")
transactions_sdf.write.mode("overwrite").saveAsTable("transactions")
labels_sdf.write.mode("overwrite").saveAsTable("labels_cross_sell")

# COMMAND ----------

# MAGIC %sql SHOW TABLES IN {catalog}.{schema}