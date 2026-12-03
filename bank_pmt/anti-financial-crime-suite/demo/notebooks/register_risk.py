# Databricks notebook source
# MAGIC %md
# MAGIC # AFC Demo — register the existing deterministic Risk Engine on a demo-only endpoint

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_demo", "Demo catalog")
dbutils.widgets.text("model_schema", "gold", "Model schema")
dbutils.widgets.text("endpoint_name", "afc-demo-risk-engine", "Demo endpoint")
dbutils.widgets.text("challenger_endpoint_name", "afc-demo-risk-engine-challenger", "Challenger endpoint")
catalog = dbutils.widgets.get("catalog").strip()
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

model_schema = dbutils.widgets.get("model_schema").strip()
endpoint_name = dbutils.widgets.get("endpoint_name").strip()
challenger_endpoint_name = dbutils.widgets.get("challenger_endpoint_name").strip()
if (not catalog or not model_schema or not endpoint_name.startswith("afc-demo-")
        or not challenger_endpoint_name.startswith("afc-demo-")):
    raise RuntimeError("A demo catalog/schema and an afc-demo-* endpoint are required")

# COMMAND ----------
import os
import mlflow
from mlflow.models import infer_signature
import agent_framework
import risk_engine
from risk_engine.reference_config import load_config
from risk_engine.scorers.deterministic import DeterministicWeightedScorer
from risk_engine.serving_model import RiskScorerServingModel

cfg = load_config(spark, catalog)
scorer = DeterministicWeightedScorer(
    cfg.factors_by_segment,
    cfg.category_weights_by_segment,
    risk_factors_version=cfg.risk_factors_version,
)
model = RiskScorerServingModel(
    scorer,
    risk_factors_version=cfg.risk_factors_version,
    risk_category_weights_version=cfg.risk_category_weights_version,
    controls_quality=cfg.controls_quality,
    controls_quality_version=cfg.controls_quality_version,
    controls_quality_components=cfg.controls_quality_components,
)
example = [{
    "customer_id": "DEMO-EXAMPLE", "segment": "retail_sme",
    "country_of_residence": "US", "country_risk_level": "low", "country_risk_id": "CR-DEMO-US",
    "nationalities": ["US"], "transaction_geography_level": None,
    "pep_status": "none", "adverse_media_count": 0, "sanctions_proximity": False,
    "has_nominees": None, "has_indirect_control": None, "bo_count": None,
    "product_risk_input": 1.25, "cash_intensity": 0.05,
    "correspondent_banking": False, "trade_finance": False,
    "non_face_to_face": True, "third_party_introduced": False,
    "structuring_pattern_score": None, "source_of_funds_variance_ratio": None,
    "related_party_round_tripping": None, "confirmed_alias": None,
    "undisclosed_beneficial_owner": None,
}]
prediction = model.predict(None, example)
signature = infer_signature(example, prediction)

mlflow.set_registry_uri("databricks-uc")
registered_name = f"{_fq(model_schema, 'afc_demo_risk_engine')}"
with mlflow.start_run(run_name="afc-demo-risk-champion"):
    mlflow.pyfunc.log_model(
        name="model",
        python_model=model,
        code_paths=[os.path.dirname(risk_engine.__file__), os.path.dirname(agent_framework.__file__)],
        signature=signature,
        input_example=example,
        registered_model_name=registered_name,
        pip_requirements=["mlflow", "pydantic>=2.10.0"],
    )
client = mlflow.tracking.MlflowClient()
version = str(max(int(item.version) for item in client.search_model_versions(f"name='{registered_name}'")))
client.set_registered_model_alias(registered_name, "champion", version)
print(f"Registered {registered_name} version {version}; example={prediction[0]}")

# COMMAND ----------
from risk_engine.training.dataset import synthetic_rehearsal_frame
from risk_engine.training.train import train_scorer

# A genuine alternative learned model for the demo comparison. The training population is synthetic,
# so this remains a challenger and is never presented or promoted as production validated.
challenger_scorer = train_scorer(
    synthetic_rehearsal_frame(), scoring_model_version="learned-synthetic-challenger-v1",
)
challenger_model = RiskScorerServingModel(
    challenger_scorer,
    risk_factors_version=cfg.risk_factors_version,
    risk_category_weights_version=cfg.risk_category_weights_version,
    controls_quality=cfg.controls_quality,
    controls_quality_version=cfg.controls_quality_version,
    controls_quality_components=cfg.controls_quality_components,
)
challenger_prediction = challenger_model.predict(None, example)
challenger_signature = infer_signature(example, challenger_prediction)
with mlflow.start_run(run_name="afc-demo-risk-challenger-synthetic"):
    mlflow.pyfunc.log_model(
        name="model", python_model=challenger_model,
        code_paths=[os.path.dirname(risk_engine.__file__), os.path.dirname(agent_framework.__file__)],
        signature=challenger_signature, input_example=example,
        registered_model_name=registered_name,
        pip_requirements=["mlflow", "pydantic>=2.10.0"],
        metadata={"validation_status": "synthetic_rehearsal_only", "scoring_role": "challenger"},
    )
challenger_version = str(max(
    int(item.version) for item in client.search_model_versions(f"name='{registered_name}'")))
client.set_registered_model_alias(registered_name, "challenger", challenger_version)
print(f"Registered challenger version {challenger_version}; example={challenger_prediction[0]}")

# COMMAND ----------
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import EndpointCoreConfigInput, ServedEntityInput

w = WorkspaceClient()
served = ServedEntityInput(
    entity_name=registered_name,
    entity_version=version,
    workload_size="Small",
    scale_to_zero_enabled=False,
)
existing = next((endpoint for endpoint in w.serving_endpoints.list() if endpoint.name == endpoint_name), None)
if existing:
    w.serving_endpoints.update_config(name=endpoint_name, served_entities=[served])
else:
    w.serving_endpoints.create(
        name=endpoint_name,
        config=EndpointCoreConfigInput(served_entities=[served]),
    )
w.serving_endpoints.wait_get_serving_endpoint_not_updating(endpoint_name)
ready = w.serving_endpoints.get(endpoint_name)
if not ready.state or getattr(ready.state.ready, "value", ready.state.ready) != "READY":
    raise RuntimeError(f"Endpoint {endpoint_name} did not become ready: {ready.state}")
print(f"AFC Demo risk endpoint ready: {endpoint_name}")

challenger_served = ServedEntityInput(
    entity_name=registered_name, entity_version=challenger_version,
    workload_size="Small", scale_to_zero_enabled=False,
)
challenger_existing = next(
    (endpoint for endpoint in w.serving_endpoints.list() if endpoint.name == challenger_endpoint_name), None)
if challenger_existing:
    w.serving_endpoints.update_config(name=challenger_endpoint_name, served_entities=[challenger_served])
else:
    w.serving_endpoints.create(
        name=challenger_endpoint_name,
        config=EndpointCoreConfigInput(served_entities=[challenger_served]),
    )
w.serving_endpoints.wait_get_serving_endpoint_not_updating(challenger_endpoint_name)
challenger_ready = w.serving_endpoints.get(challenger_endpoint_name)
if (not challenger_ready.state
        or getattr(challenger_ready.state.ready, "value", challenger_ready.state.ready) != "READY"):
    raise RuntimeError(f"Endpoint {challenger_endpoint_name} did not become ready: {challenger_ready.state}")
print(f"AFC Demo challenger endpoint ready: {challenger_endpoint_name}")
