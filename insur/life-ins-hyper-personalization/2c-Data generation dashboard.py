# Databricks notebook source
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
# MAGIC ## 🧮 Synthetic Life Insurance & Investment Dataset (Updated)
# MAGIC Generates correlated, realistic customer data for life-insurance segmentation,
# MAGIC clusters customers using K-Means, adds product recommendations, and saves results
# MAGIC into your Unity Catalog schema `{catalog}.{schema}`.

# COMMAND ----------

import numpy as np
import pandas as pd
from pyspark.sql import SparkSession
from pyspark.sql.functions import col
from sklearn.preprocessing import StandardScaler
from sklearn.cluster import KMeans

spark = SparkSession.builder.getOrCreate()
np.random.seed(42)

# COMMAND ----------
# MAGIC %md
# MAGIC ### 1. Generate correlated synthetic data

# COMMAND ----------

n = 5000

# Correlated, realistic distributions
age = np.random.normal(45, 12, n).clip(18, 85)
income = np.random.lognormal(mean=11, sigma=0.5, size=n).clip(30000, 500000)
dependents = np.random.poisson(1.5, n).clip(0, 5)
portfolio_value = (income * np.random.uniform(3, 15, n)) + np.random.normal(0, 50000, n)
portfolio_value = np.clip(portfolio_value, 10000, 12000000)

# Investment propensity skewed toward upper half
investment_propensity = np.clip(np.random.beta(5, 2, n), 0.5, 1.0)

# Core dataframe
df = pd.DataFrame({
    "customer_id": [f"CUST_{i:05d}" for i in range(1, n+1)],
    "age": age.round(0).astype(int),
    "income": income.round(0).astype(int),
    "dependents": dependents,
    "portfolio_value": portfolio_value.round(0).astype(int),
    "investment_propensity": investment_propensity,
    "occupation": np.random.choice(
        ["Engineer", "Teacher", "Lawyer", "Doctor", "Manager", "Consultant", 
         "Artist", "Entrepreneur", "Sales", "Marketing"], size=n),
    "gender": np.random.choice(["Male", "Female", "Other"], size=n, p=[0.48, 0.48, 0.04]),
    "marital_status": np.random.choice(["Single", "Married", "Divorced", "Widowed"],
                                       size=n, p=[0.3, 0.5, 0.15, 0.05]),
    "credit_score": np.random.normal(710, 80, n).clip(300, 850).astype(int),
    "years_with_company": np.random.randint(0, 30, n),
    "education": np.random.choice(["High School", "Bachelor's", "Master's", "PhD"],
                                  size=n, p=[0.2, 0.5, 0.25, 0.05])
})

# COMMAND ----------
# MAGIC %md
# MAGIC ### 2. Add encoded columns

# COMMAND ----------

df["gender_encoded"] = df["gender"].map({"Male": 0, "Female": 1, "Other": 2})
df["marital_encoded"] = df["marital_status"].map({"Single": 0, "Married": 1, "Divorced": 2, "Widowed": 3})
df["education_encoded"] = df["education"].map({"High School": 0, "Bachelor's": 1, "Master's": 2, "PhD": 3})

# COMMAND ----------
# MAGIC %md
# MAGIC ### 3. K-Means clustering (behavioral segmentation)

# COMMAND ----------

clustering_features = [
    "age", "income", "portfolio_value", "investment_propensity",
    "dependents", "credit_score", "years_with_company",
    "gender_encoded", "marital_encoded", "education_encoded"
]

scaler = StandardScaler()
scaled = scaler.fit_transform(df[clustering_features])

num_clusters = 4
kmeans = KMeans(n_clusters=num_clusters, random_state=42, n_init=10)
df["kmeans_cluster_id"] = kmeans.fit_predict(scaled)

# Compute stats and name clusters meaningfully
cluster_stats = (
    df.groupby("kmeans_cluster_id")[["portfolio_value", "income", "investment_propensity", "age"]]
      .mean().reset_index()
)
sorted_clusters = cluster_stats.sort_values("portfolio_value", ascending=False).reset_index(drop=True)

cluster_names = {}
for i, row in sorted_clusters.iterrows():
    cid = row["kmeans_cluster_id"]
    if i == 0:
        cluster_names[cid] = "Ultra High Net Worth"
    elif i == 1:
        cluster_names[cid] = "Affluent Investors"
    elif i == 2:
        cluster_names[cid] = "Pre-Retirement Wealth"
    else:
        cluster_names[cid] = "Emerging Market"

df["kmeans_dynamic_clusters"] = df["kmeans_cluster_id"].map(cluster_names)

# COMMAND ----------
# MAGIC %md
# MAGIC ### 4. Product recommendations & opportunity types

# COMMAND ----------

def get_recommended_products(row):
    if row["portfolio_value"] > 5_000_000 and row["investment_propensity"] > 0.8:
        return np.random.choice(["Private Equity Fund", "Hedge Fund Portfolio", "Universal Life Insurance", "Premium Riders"])
    elif row["portfolio_value"] > 2_000_000 and row["investment_propensity"] > 0.7:
        return np.random.choice(["Managed Portfolio", "Whole Life Insurance", "Variable Life Insurance", "Private Equity Fund"])
    elif row["income"] > 200_000 and row["age"] < 45:
        return np.random.choice(["Growth Mutual Funds", "Managed Portfolio", "Term Life Insurance", "Disability Rider"])
    elif row["age"] > 55:
        return np.random.choice(["Conservative Bond Fund", "Whole Life Insurance", "Premium Riders", "Balanced Fund"])
    else:
        return np.random.choice(["Balanced Fund", "Term Life Insurance", "Growth Mutual Funds", "Disability Rider"])

def get_opportunity_type(product):
    investment = [
        "Private Equity Fund", "Hedge Fund Portfolio", "Managed Portfolio",
        "Growth Mutual Funds", "Conservative Bond Fund", "Balanced Fund"
    ]
    insurance = [
        "Whole Life Insurance", "Universal Life Insurance", "Variable Life Insurance",
        "Premium Riders", "Disability Rider"
    ]
    if product in investment:
        return "Cross-Sell"
    elif product in insurance:
        return "Upsell"
    else:
        return "Base Product"

df["recommended_product"] = df.apply(get_recommended_products, axis=1)
df["opportunity_type"] = df["recommended_product"].apply(get_opportunity_type)
df["potential_commission"] = (df["portfolio_value"] * df["investment_propensity"] * 0.02).round(0)

# COMMAND ----------
# MAGIC %md
# MAGIC ### 5. Add segment flags

# COMMAND ----------

df["segment_lead_high_propensity"] = np.where(df["investment_propensity"] > 0.8, 1, 0)
df["segment_high_net_worth"] = np.where(df["income"] > 200_000, 1, 0)
df["segment_professional"] = np.where(df["occupation"].isin(["Doctor", "Lawyer", "Entrepreneur"]), 1, 0)
df["segment_uninsured_dependents"] = np.where((df["dependents"] > 0) & (df["portfolio_value"] < 500_000), 1, 0)

# COMMAND ----------
# MAGIC %md
# MAGIC ### 6. Save all tables to Unity Catalog

# COMMAND ----------

spark_df = spark.createDataFrame(df)

# Full synthetic dataset
spark_df.write.mode("overwrite").saveAsTable(f"{DB}.synthetic_customers")

# Segmented customer dataset
spark_df.select(
    "customer_id", "age", "income", "occupation", "portfolio_value",
    "investment_propensity", "recommended_product", "opportunity_type",
    "kmeans_dynamic_clusters", "segment_lead_high_propensity",
    "segment_high_net_worth", "segment_professional",
    "segment_uninsured_dependents", "potential_commission"
).write.mode("overwrite").saveAsTable(f"{DB}.segmented_customers")

# Cluster summary stats
cluster_summary = (
    spark_df.groupBy("kmeans_dynamic_clusters")
    .agg(
        {"income": "avg", "portfolio_value": "avg", "investment_propensity": "avg"}
    )
    .withColumnRenamed("avg(income)", "avg_income")
    .withColumnRenamed("avg(portfolio_value)", "avg_portfolio_value")
    .withColumnRenamed("avg(investment_propensity)", "avg_propensity")
)
cluster_summary.write.mode("overwrite").saveAsTable(f"{DB}.cluster_summary")

# COMMAND ----------
# MAGIC %md
# MAGIC ✅ **Done!**
# MAGIC Created tables:
# MAGIC - `{catalog}.{schema}.synthetic_customers`
# MAGIC - `{catalog}.{schema}.segmented_customers`
# MAGIC - `{catalog}.{schema}.cluster_summary`
# MAGIC 
# MAGIC These will now show meaningful segment separation in your Databricks AI/BI scatter plots and dashboards.
