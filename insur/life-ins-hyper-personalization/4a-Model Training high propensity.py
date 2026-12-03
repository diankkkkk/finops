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
## Model Training Steps in this notebook for ML Layer
# Classify customers using rule-based segmentation (e.g., high-income, professionals, insured)
# Train an ML model (XGBoost) to predict cross-sell propensity
# Use MLflow to track your model

# COMMAND ----------

## Feature Join for Modeling
# Load cleaned silver tables
customers = spark.table(f"{DB}.customers_silver")
policies = spark.table(f"{DB}.policies_silver")
labels = spark.table(f"{DB}.labels_cross_sell")

# COMMAND ----------

# Aggregate policy info
from pyspark.sql.functions import count, sum, avg

# COMMAND ----------

policy_agg = policies.groupBy("customer_id").agg(
    count("policy_id").alias("num_policies"),
    sum("coverage_amount").alias("total_coverage"),
    avg("premium_paid").alias("avg_premium")
)

# COMMAND ----------

# Join everything together
features = customers.join(policy_agg, "customer_id", "left").join(labels, "customer_id", "left")
features = features.fillna({'num_policies': 0, 'total_coverage': 0, 'avg_premium': 0})

# COMMAND ----------

# Cache for speed
features.cache().count()
display(features.limit(5))

# COMMAND ----------

## Rule-Based High Propensity Classification
from pyspark.sql.functions import when

# COMMAND ----------

# Add a simple rule-based flag: high income & has at least 1 policy
features = features.withColumn(
    "rule_based_high_propensity",
    when((features.income > 150000) & (features.num_policies >= 1), 1).otherwise(0)
)

display(features.select("customer_id", "income", "occupation", "num_policies", "rule_based_high_propensity"))


# COMMAND ----------

## Prepare for ML: Convert to Pandas

# Select relevant features and convert to Pandas
ml_df = features.select(
    "income", "age", "dependents", "num_policies", "total_coverage", "avg_premium", "label_cross_sell"
).dropna().toPandas()

X = ml_df.drop(columns=["label_cross_sell"])
y = ml_df["label_cross_sell"]

# COMMAND ----------

## Train XGBoost Model + Track with MLflow
import mlflow
import mlflow.xgboost
import xgboost as xgb
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score

# COMMAND ----------

# Model training and tracking
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.3)

with mlflow.start_run(run_name="xgboost-cross-sell"):
    model = xgb.XGBClassifier(objective="binary:logistic", eval_metric="logloss")
    model.fit(X_train, y_train)

    preds = model.predict(X_test)
    acc = accuracy_score(y_test, preds)

    mlflow.log_metric("accuracy", acc)
    mlflow.xgboost.log_model(model, "model")

    print(f"Model accuracy: {acc:.3f}")

# COMMAND ----------

import pandas as pd

# Get full dataset with predictions
all_preds = model.predict(X)
X["predicted_label"] = all_preds
X["customer_id"] = features.select("customer_id").toPandas()["customer_id"]
X["actual_label"] = y

# Save back to Spark
predictions_sdf = spark.createDataFrame(X)
predictions_sdf.write.mode("overwrite").saveAsTable(f"{DB}.cross_sell_predictions")