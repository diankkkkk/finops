# Databricks notebook source
# COMMAND ----------
# MAGIC %pip install databricks-langchain langgraph langchain-core mlflow>=2.21.0 databricks-sdk>=0.50.0 --quiet
# COMMAND ----------
dbutils.library.restartPython()
# COMMAND ----------
import os

_user = spark.sql("SELECT current_user()").first()[0]
os.chdir(f"/Workspace/Users/{_user}/ironshore_supervisor_agent")

import mlflow
from mlflow.models.resources import DatabricksServingEndpoint, DatabricksGenieSpace

mlflow.set_registry_uri("databricks-uc")
mlflow.set_experiment(f"/Users/{_user}/ironshore_portfolio_supervisor_agent")

input_example = {
    "messages": [
        {
            "role": "user",
            "content": "What is Titan Aerospace Systems's current covenant status and should we be concerned?",
        }
    ]
}

with mlflow.start_run(run_name="supervisor_v7_new_genie"):
    model_info = mlflow.pyfunc.log_model(
        artifact_path="agent",
        python_model="agent.py",
        input_example=input_example,
        pip_requirements=[
            "mlflow>=2.21.0",
            "databricks-langchain",
            "databricks-sdk>=0.50.0",
            "langchain-core",
            "langgraph>=0.3.4",
        ],
        resources=[
            DatabricksServingEndpoint(endpoint_name="databricks-claude-opus-4-6"),
            DatabricksGenieSpace(genie_space_id="01f144a4592d1feb825f5e6e5d281da3"),
        ],
    )
    run_id = mlflow.active_run().info.run_id
    print(f"Model logged. Run ID: {run_id}")
    print(f"Model URI: {model_info.model_uri}")

uc_model_name = "ironshore_capital_catalog.default.ironshore_portfolio_supervisor_agent"
result = mlflow.register_model(model_info.model_uri, uc_model_name)
print(f"Registered model: {uc_model_name}, version: {result.version}")
print(f"Status: {result.status}")
