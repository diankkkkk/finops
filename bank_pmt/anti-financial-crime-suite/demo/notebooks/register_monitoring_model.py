# Databricks notebook source
"""Train and register the relationship-level XGBoost champion on a deterministic acceptance cohort."""
import mlflow
import mlflow.xgboost
import numpy as np
import pandas as pd
import json
from mlflow import MlflowClient
from mlflow.models import infer_signature
from monitoring.model import train
from monitoring.core.scoring import CALIBRATION_FACTOR

dbutils.widgets.text("catalog", "afc_demo", "Target catalog")
dbutils.widgets.text("endpoint_name", "afc-demo-monitoring", "Serving endpoint")
dbutils.widgets.text("app_name", "afc-demo-onboarding", "Consumer app")
catalog = dbutils.widgets.get("catalog")
# --- single-schema physical layout adapter (mirrors agent_framework.schema) -------------------
dbutils.widgets.text("schema_mode", "multi", "multi | single")
dbutils.widgets.text("demo_schema", "", "single-mode physical schema")
_single = (dbutils.widgets.get("schema_mode").strip() or "multi") == "single"
_demo_schema = dbutils.widgets.get("demo_schema").strip()
import os as _os
_os.environ["SCHEMA_MODE"] = dbutils.widgets.get("schema_mode").strip() or "multi"
_os.environ["DEMO_SCHEMA"] = _demo_schema
if _single and not _demo_schema:
    raise ValueError("schema_mode=single requires demo_schema")
_PREFIX = {"silver": "silver_", "gold": "gold_", "reference": "reference_", "audit": "audit_",
           "reporting": "reporting_", "governance": "governance_", "agent_ledger": "agent_ledger_",
           "agent_ledger_pg": "pg_", "investigations_demo": "inv_", "reporting_demo": "rep_"}
def _fq(schema, table):
    """Single-mode-aware fully-qualified name (mirrors agent_framework.schema.fq)."""
    if _single:
        return f"{catalog}.{_demo_schema}.{_PREFIX[schema]}{table}"
    return f"{catalog}.{schema}.{table}"

endpoint_name = dbutils.widgets.get("endpoint_name")
app_name = dbutils.widgets.get("app_name")
model_name = f"{_fq('gold', 'tm_relationship_xgb')}"
rng = np.random.default_rng(417)
X = rng.uniform(0, 1, size=(2400, 5))
signal = 2.8*X[:,0] + 1.6*X[:,1] + 1.4*X[:,2] + X[:,3] + 1.2*X[:,4]
y = (signal + rng.normal(0, .38, len(X)) > 4.2).astype(int)
model = train(X, y)
mlflow.set_registry_uri("databricks-uc")
mlflow.set_experiment(f"/Shared/afc-demo-monitoring-{catalog}")
class MonitoringServingModel(mlflow.pyfunc.PythonModel):
    def __init__(self, booster):
        self.booster = booster

    def predict(self, context, model_input, params=None):
        matrix = model_input[[f"feature_{i}" for i in range(5)]].to_numpy(dtype=float)
        probabilities = np.clip(self.booster.predict_proba(matrix)[:, 1] * CALIBRATION_FACTOR, 0, 1)
        import shap
        shap_values = np.asarray(shap.TreeExplainer(self.booster).shap_values(matrix))
        output = []
        names = ["related_party_cycle_closure_3hop", "threshold_proximity_ratio_90d",
                 "flow_amplitude_trend_14w", "cycle_time_compression", "declared_activity_variance"]
        for probability, values in zip(probabilities, shap_values):
            normalized = np.abs(values) / np.abs(values).sum()
            attrs = {name: round(float(value), 6) for name, value in zip(names, normalized)}
            attrs[names[-1]] = round(attrs[names[-1]] + 1.0 - sum(attrs.values()), 6)
            output.append({"alert_score": round(float(probability), 4),
                           "feature_attributions": json.dumps(attrs, sort_keys=True)})
        return pd.DataFrame(output)

example = pd.DataFrame(X[:2], columns=[f"feature_{i}" for i in range(5)])
serving_model = MonitoringServingModel(model)
prediction = serving_model.predict(None, example)
client = MlflowClient()
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import (EndpointCoreConfigInput, ServedEntityInput,
    ServingEndpointAccessControlRequest, ServingEndpointPermissionLevel)
w = WorkspaceClient()
existing_endpoint = next((item for item in w.serving_endpoints.list() if item.name == endpoint_name), None)
deployed = w.serving_endpoints.get(endpoint_name) if existing_endpoint else None
deployed_entities = list(deployed.config.served_entities or []) if deployed and deployed.config else []
reusable_version = (str(deployed_entities[0].entity_version) if len(deployed_entities) == 1
                    and deployed_entities[0].entity_name == model_name else None)
if reusable_version:
    version = reusable_version
    print(f"Reusing deployed monitoring serving contract version {version}")
else:
    with mlflow.start_run(run_name="tm_relationship_xgb_acceptance"):
        mlflow.log_params({"feature_count": 5, "training_rows": len(X), "cohort": "synthetic_acceptance",
                          "probability_calibration_factor": CALIBRATION_FACTOR})
        mlflow.pyfunc.log_model(
            python_model=serving_model, name="model", registered_model_name=model_name,
            input_example=example, signature=infer_signature(example, prediction),
            pip_requirements=["mlflow>=3.11,<3.12", "xgboost>=2.1,<4", "shap>=0.46,<1", "pandas"],
        )
    versions = sorted(client.search_model_versions(f"name='{model_name}'"), key=lambda item: int(item.version))
    if not versions:
        raise RuntimeError("registered monitoring model version was not created")
    version = str(versions[-1].version)
client.set_registered_model_alias(model_name, "champion", version)
served = ServedEntityInput(entity_name=model_name, entity_version=version,
                           workload_size="Small", scale_to_zero_enabled=False)
if existing_endpoint and not reusable_version:
    w.serving_endpoints.update_config(name=endpoint_name, served_entities=[served])
elif not existing_endpoint:
    w.serving_endpoints.create(
        name=endpoint_name,
        config=EndpointCoreConfigInput(name=endpoint_name, served_entities=[served]),
    )
w.serving_endpoints.wait_get_serving_endpoint_not_updating(endpoint_name)
app_sp = w.apps.get(name=app_name).service_principal_client_id
endpoint_id = w.serving_endpoints.get(endpoint_name).id
if not endpoint_id:
    raise RuntimeError(f"Serving endpoint {endpoint_name} has no permission resource ID")
w.serving_endpoints.update_permissions(serving_endpoint_id=endpoint_id, access_control_list=[
    ServingEndpointAccessControlRequest(service_principal_name=app_sp,
        permission_level=ServingEndpointPermissionLevel.CAN_QUERY)])
print(f"Serving endpoint ready: {endpoint_name}")
