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
# MAGIC # 📓 4b-Clustering with KMeans, HDBSCAN, and LLMs
# MAGIC
# MAGIC This notebook builds a behavioral segmentation pipeline for life insurance customers, following the methodology used in Danielle Topalsky’s blog on smarter segmentation with Databricks. We use KMeans and HDBSCAN clustering models, log experiments in MLflow, summarize segments, interpret them with LLMs as personas, reassign noise intelligently, and prepare scoring logic for new customers.
# MAGIC

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Load and Prep Data

# COMMAND ----------

# Load required tables
customers = spark.table(f"{DB}.customers_silver")
policies = spark.table(f"{DB}.policies_silver")
unstructured = spark.table(f"{DB}.unstructured_signals")

# COMMAND ----------

from pyspark.sql import functions as F

# Join customers and policies
customer_policy_summary = (
    policies.groupBy("customer_id")
    .agg(
        F.count("*").alias("num_policies"),
        F.sum("coverage_amount").alias("total_coverage"),
        F.avg("premium_paid").alias("avg_premium"),
    )
)

display(customer_policy_summary)

# COMMAND ----------

# Combine all features
features = (
    customers
    .join(customer_policy_summary, on="customer_id", how="left")
    .join(unstructured, on="customer_id", how="left")
)

# COMMAND ----------

# Cache and write features to a UC-governed Delta table
features.cache()

features.write.format("delta") \
    .mode("overwrite") \
    .option("overwriteSchema", "true") \
    .saveAsTable(f"{DB}.customer_features_full")


# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Feature Engineering and Scaling

# COMMAND ----------

# Load feature table
features = spark.table(f"{DB}.customer_features_full")
features = features.dropna()
features.display()

# COMMAND ----------

# Select features for clustering
from pyspark.ml.feature import VectorAssembler, StandardScaler
from pyspark.sql import functions as F

numeric_cols = ['age', 'income', 'num_policies', 'total_coverage', 'avg_premium',
                'call_mentions_investment', 'call_mentions_upgrade',
                'doc_mentions_term_life', 'doc_mentions_whole_life',
                'doc_mentions_indexed_ul', 'doc_mentions_rider']

assembler = VectorAssembler(inputCols=numeric_cols, outputCol='features_vector')
assembled = assembler.transform(features)

scaler = StandardScaler(inputCol='features_vector', outputCol='scaled_features')
scaled = scaler.fit(assembled).transform(assembled)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. KMeans Clustering + MLflow Logging

# COMMAND ----------

from pyspark.ml.clustering import KMeans
import mlflow

# End any active run before starting a new one
if mlflow.active_run() is not None:
    mlflow.end_run()

# COMMAND ----------

with mlflow.start_run(nested=True):
    kmeans = KMeans(
        k=5,
        seed=42,
        featuresCol='scaled_features',
        predictionCol='kmeans_cluster'
    )
    kmeans_model = kmeans.fit(scaled)
    clustered = kmeans_model.transform(scaled)

    mlflow.log_param('k', 5)
    mlflow.spark.log_model(kmeans_model, 'kmeans_model')

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. HDBSCAN Clustering + Logging

# COMMAND ----------

# Convert to pandas and run HDBSCAN
import pandas as pd
%pip install hdbscan
import hdbscan
from sklearn.metrics import silhouette_score

pdf = clustered.select(numeric_cols).toPandas().fillna(0)
hdb = hdbscan.HDBSCAN(min_cluster_size=15).fit(pdf)
pdf['hdbscan_cluster'] = hdb.labels_
mlflow.log_metric('hdbscan_silhouette', silhouette_score(pdf[numeric_cols], hdb.labels_))

# COMMAND ----------

# Add back customer_id or other join key if needed
pdf['customer_id'] = clustered.select('customer_id').toPandas()

# COMMAND ----------

# Convert HDBSCAN-labeled pandas DataFrame back to Spark
clustered_hdbscan = spark.createDataFrame(pdf)

# Now write to UC table
clustered_hdbscan.write \
    .mode("overwrite") \
    .option("overwriteSchema", "true") \
    .saveAsTable(f"{DB}.customer_segments_hdbscan")


# COMMAND ----------

clustered_hdbscan.printSchema()

# COMMAND ----------

# Create Spark DataFrame from updated pandas
from pyspark.sql import SparkSession
hdbscan_df = spark.createDataFrame(pdf[['customer_id', 'hdbscan_cluster']])

# COMMAND ----------

# Join HDBSCAN cluster labels with original clustered DataFrame
clustered = clustered.join(hdbscan_df, on='customer_id', how='left')

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Summarize Clusters and Call LLMs for Labels

# COMMAND ----------

import numpy as np

# Summarize by HDBSCAN cluster
summary_pdf = (
    pdf.groupby("hdbscan_cluster")
    .agg({col: "mean" for col in numeric_cols})
    .assign(n_customers=pdf.groupby("hdbscan_cluster").size())
    .reset_index()
)

summary_pdf = summary_pdf.fillna(0)


# COMMAND ----------

for row in summary_pdf.to_dict(orient="records"):
    cluster_id = row.get("hdbscan_cluster", "Unknown")

    prompt = f"""
You are a customer segmentation expert working with a life insurance company.

Here are the average statistics for **Cluster {cluster_id}**:

- Number of customers: {int(row.get("n_customers", 0))}
- Average age: {round(row.get("age", 0), 1)}
- Average income: ${round(row.get("income", 0), 0):,}
- Average number of policies: {round(row.get("num_policies", 0), 1)}
- Average total coverage: ${round(row.get("total_coverage", 0), 0):,}
- Average monthly premium: ${round(row.get("avg_premium", 0), 0):,}
- % who mentioned investment in calls: {round(row.get("call_mentions_investment", 0) * 100)}%
- % who mentioned upgrading in calls: {round(row.get("call_mentions_upgrade", 0) * 100)}%
- % who mentioned term life in documents: {round(row.get("doc_mentions_term_life", 0) * 100)}%
- % who mentioned whole life in documents: {round(row.get("doc_mentions_whole_life", 0) * 100)}%
- % who mentioned indexed UL in documents: {round(row.get("doc_mentions_indexed_ul", 0) * 100)}%
- % who mentioned riders in documents: {round(row.get("doc_mentions_rider", 0) * 100)}%

Please do the following:
1. Assign a **concise segment name** (2–5 words).
2. Write a **1–2 sentence persona summary** describing this group and what life insurance product might resonate with them.
"""

    print("=" * 100)
    print(prompt)
    print("=" * 100)


# COMMAND ----------

from pyspark.sql import SparkSession

# Define cluster personas
personas = [
    {
        "cluster_id": -1,
        "segment_name": "Midlife Wealth Builders",
        "persona_summary": "Customers with moderate-to-high income and strong coverage. Likely open to supplemental riders or Indexed UL to round out protection.",
        "n_customers": 291,
        "avg_age": 48.3,
        "avg_income": 122440.0,
        "avg_num_policies": 1.4,
        "avg_total_coverage": 803011.0,
        "avg_premium": 7163.0,
        "pct_mentions_investment": 13,
        "pct_mentions_upgrade": 0,
        "pct_mentions_term_life": 13,
        "pct_mentions_whole_life": 33,
        "pct_mentions_indexed_ul": 13,
        "pct_mentions_rider": 27
    },
    {
        "cluster_id": 0,
        "segment_name": "Cost-Conscious Policyholders",
        "persona_summary": "Basic coverage customers with modest premiums who may benefit from Whole Life or Indexed UL education.",
        "n_customers": 189,
        "avg_age": 48.5,
        "avg_income": 122815.0,
        "avg_num_policies": 1.0,
        "avg_total_coverage": 336804.0,
        "avg_premium": 4129.0,
        "pct_mentions_investment": 19,
        "pct_mentions_upgrade": 0,
        "pct_mentions_term_life": 13,
        "pct_mentions_whole_life": 25,
        "pct_mentions_indexed_ul": 16,
        "pct_mentions_rider": 28
    },
    {
        "cluster_id": 1,
        "segment_name": "Affluent Strategists",
        "persona_summary": "High-premium, well-insured customers who might value legacy planning options like Whole Life with riders.",
        "n_customers": 91,
        "avg_age": 48.3,
        "avg_income": 125363.0,
        "avg_num_policies": 1.2,
        "avg_total_coverage": 890851.0,
        "avg_premium": 10350.0,
        "pct_mentions_investment": 14,
        "pct_mentions_upgrade": 0,
        "pct_mentions_term_life": 23,
        "pct_mentions_whole_life": 33,
        "pct_mentions_indexed_ul": 16,
        "pct_mentions_rider": 33
    },
    {
        "cluster_id": 2,
        "segment_name": "Conservative Planners",
        "persona_summary": "Older, stable income customers with average coverage and moderate premium. May consider policy add-ons or Indexed ULs.",
        "n_customers": 90,
        "avg_age": 48.4,
        "avg_income": 116100.0,
        "avg_num_policies": 1.2,
        "avg_total_coverage": 685625.0,
        "avg_premium": 8137.0,
        "pct_mentions_investment": 9,
        "pct_mentions_upgrade": 0,
        "pct_mentions_term_life": 16,
        "pct_mentions_whole_life": 29,
        "pct_mentions_indexed_ul": 13,
        "pct_mentions_rider": 32
    }
]

# Create Spark DataFrame and save to Unity Catalog
df_personas = spark.createDataFrame(personas)

df_personas.write.mode("overwrite").saveAsTable(f"{DB}.cluster_personas")


# COMMAND ----------

# Step 1: Select all columns except hdbscan_cluster
cols_to_keep = [c for c in clustered_hdbscan.columns if not c.startswith('hdbscan_cluster')]

# Step 2: Add exactly one clean instance of hdbscan_cluster by SQL expression
final_clustered = clustered_hdbscan.selectExpr(
    *cols_to_keep,
    "hdbscan_cluster as hdbscan_cluster"
)

# Step 3: Confirm clean schema
final_clustered.printSchema()


# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Reassign Noise Points Using LLM Similarity

# COMMAND ----------

# Reassign cluster -1 points based on LLM similarity
# Could use embedding vector or rule-based mapping

# COMMAND ----------

# Convert pdf (with hdbscan labels) back to Spark and add index
pdf['row_id'] = range(len(pdf))
clustered_spark = clustered.withColumn("row_id", F.monotonically_increasing_id())

# COMMAND ----------

print(pdf.columns)

# COMMAND ----------

# Convert PDF with labels to Spark
hdbscan_labels_sdf = spark.createDataFrame(pdf[['row_id', 'hdbscan_cluster']])

# COMMAND ----------

hdbscan_labels_sdf = hdbscan_labels_sdf.withColumnRenamed('hdbscan_cluster', 'hdbscan_cluster_new')

final_clustered = (
    clustered_spark
    .join(hdbscan_labels_sdf, on='row_id', how='inner')
    .drop('row_id')
)


# COMMAND ----------

final_clustered.printSchema()

# COMMAND ----------

feature_df = final_clustered.select(numeric_cols + ['hdbscan_cluster']).toPandas().fillna(0)


# COMMAND ----------

# Join HDBSCAN cluster labels with original clustered DataFrame
hdbscan_df = hdbscan_df.withColumnRenamed('hdbscan_cluster', 'hdbscan_cluster_new')

clustered = clustered.join(hdbscan_df, on='customer_id', how='left')

# COMMAND ----------

from sklearn.metrics.pairwise import euclidean_distances

# Only use numeric features
feature_df = clustered.select(numeric_cols + ['hdbscan_cluster_new']).toPandas().fillna(0)


# COMMAND ----------

# Separate noise points and real clusters
noise_points = feature_df[feature_df['hdbscan_cluster_new'] == -1]
real_points = feature_df[feature_df['hdbscan_cluster_new'] != -1]

# COMMAND ----------

# Compute centroids of real clusters
centroids = real_points.groupby('hdbscan_cluster_new')[numeric_cols].mean()

# COMMAND ----------

# Compute closest cluster for each noise point
distances = euclidean_distances(noise_points[numeric_cols], centroids)
closest_clusters = distances.argmin(axis=1)

# COMMAND ----------

# Reassign noise points to nearest cluster
noise_points['reassigned_cluster'] = centroids.index[closest_clusters].values
real_points['reassigned_cluster'] = real_points['hdbscan_cluster_new']

# COMMAND ----------

# Combine
final_df = pd.concat([real_points, noise_points], ignore_index=True)

# COMMAND ----------

final_clustered.write.mode("overwrite").saveAsTable(f"{DB}.final_clustered")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 7. SQL-Based Scoring of New Customers

# COMMAND ----------

# Save summaries as UDFs or UC lookup
# Implement logic to assign cluster to new customers using SQL functions

# COMMAND ----------

# MAGIC %md
# MAGIC ## 8. Visualize Clusters with Named Personas

# COMMAND ----------

# Use PCA or UMAP for plotting
# Plot with meaningful cluster names using plotly