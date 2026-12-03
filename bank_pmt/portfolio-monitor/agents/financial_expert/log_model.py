import os

import mlflow
from mlflow.models.resources import DatabricksServingEndpoint

from databricks.sdk import WorkspaceClient

mlflow.set_registry_uri("databricks-uc")
_user = os.getenv("DATABRICKS_USER") or WorkspaceClient().current_user.me().user_name
mlflow.set_experiment(f"/Users/{_user}/ironshore_financial_expert_agent")

input_example = {
    "messages": [
        {"role": "user", "content": "What is your assessment of Titan Aerospace Systems given interest coverage of 3.39x against a 2.5x covenant minimum?"}
    ]
}

with mlflow.start_run(run_name="financial_expert_v1"):
    model_info = mlflow.pyfunc.log_model(
        artifact_path="agent",
        python_model="agent.py",
        input_example=input_example,
        pip_requirements=[
            "mlflow>=2.21.0",
            "databricks-langchain",
            "databricks-sdk>=0.50.0",
            "langchain-core",
        ],
        resources=[
            DatabricksServingEndpoint(endpoint_name="databricks-claude-opus-4-6"),
        ],
    )
    run_id = mlflow.active_run().info.run_id
    print(f"Model logged. Run ID: {run_id}")
    print(f"Model URI: {model_info.model_uri}")

uc_model_name = "ironshore_capital_catalog.default.ironshore_financial_expert_agent"
result = mlflow.register_model(model_info.model_uri, uc_model_name)
print(f"Registered model: {uc_model_name}, version: {result.version}")
