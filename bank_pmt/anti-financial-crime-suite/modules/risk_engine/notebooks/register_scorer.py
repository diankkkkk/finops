# Databricks notebook source
# MAGIC %md
# MAGIC # Risk Engine — register scorer + serve
# MAGIC Logs the v0 deterministic champion as an MLflow pyfunc, registers it to Unity Catalog, and
# MAGIC creates/updates ONE warm Model Serving endpoint. The v0 champion is segment-agnostic
# MAGIC (segment is just a feature, and segment differences are which features are present, handled by
# MAGIC renormalization), so a single endpoint scores every lane — three identical endpoints would be
# MAGIC 3× standing cost for zero functional difference. The `risk-scoring (per segment)` topology
# MAGIC arrives when a genuinely segment-specific ML challenger does: it trains on each lane's own
# MAGIC population + outcomes and is served on its own endpoint then. Warm (`scale_to_zero=False`) for
# MAGIC onboarding-turn latency.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
dbutils.widgets.text("model_schema", "gold", "UC schema for the registered model")
catalog = dbutils.widgets.get("catalog")
model_schema = dbutils.widgets.get("model_schema")

import os

import mlflow
from mlflow.models import infer_signature

# `risk_engine` + `agent_framework` are provided by the afc-risk-engine wheel installed on this
# job's serverless environment (see risk_engine_register_job.yml environments.dependencies) — no
# repo-root sys.path shim needed.
import agent_framework
import risk_engine
from risk_engine.reference_config import load_config
from risk_engine.scorers.deterministic import DeterministicWeightedScorer
from risk_engine.serving_model import RiskScorerServingModel

# COMMAND ----------
# Load the shipped/calibrated config so the champion's version label matches what it will score with.
cfg = load_config(spark, catalog)
print("risk_factors_version:", cfg.risk_factors_version,
      "| segments:", list(cfg.category_weights_by_segment),
      "| controls_quality:", cfg.controls_quality, cfg.controls_quality_version)

scorer = DeterministicWeightedScorer(
    cfg.factors_by_segment, cfg.category_weights_by_segment, risk_factors_version=cfg.risk_factors_version)

# the online input contract is the FEATURE VECTOR ONLY — the scoring config (versions +
# controls-quality) is baked into the served model below, not passed per call.
#
# The affirmative product/channel risk flags (correspondent_banking, trade_finance, non_face_to_face,
# third_party_introduced) are OPTIONAL in the contract, matching RiskFeatures' documented shape:
# None = "not assessed" (the scorer renormalizes over present factors), and False is a real
# observed-negative — the two are distinct. A caller (batch re-score, or an online caller that cannot
# assess a given flag) must be able to send None rather than fabricate a False, which would be
# fail-OPEN (claiming observed-low when nothing was assessed). We therefore log the example with these
# flags as None so infer_signature marks them optional; the pyfunc already accepts None (the dataclass
# default) and renormalizes. An online caller that DOES assess a flag (e.g. KYC knows the onboarding
# channel → non_face_to_face) sends the real boolean.
example = [{
    "customer_id": "EXAMPLE", "segment": "retail_sme",
    "country_of_residence": "NL", "country_risk_level": "low", "country_risk_id": "CR-NL",
    "nationalities": ["NL"], "transaction_geography_level": None,
    "pep_status": "none", "adverse_media_count": 0, "sanctions_proximity": False,
    "has_nominees": None, "has_indirect_control": None, "bo_count": None,
    "product_risk_input": None, "cash_intensity": None,
    "correspondent_banking": None, "trade_finance": None,
    "non_face_to_face": None, "third_party_introduced": None,
}]
# bake the current config into the served model (a served version IS a pinned config)
py_model = RiskScorerServingModel(
    scorer,
    risk_factors_version=cfg.risk_factors_version,
    risk_category_weights_version=cfg.risk_category_weights_version,
    controls_quality=cfg.controls_quality,
    controls_quality_version=cfg.controls_quality_version,
    controls_quality_components=cfg.controls_quality_components,
)
preds = py_model.predict(None, example)
signature = infer_signature(example, preds)
print("example prediction:", preds[0]["residual_risk"], preds[0]["risk_classification"])

# COMMAND ----------
mlflow.set_registry_uri("databricks-uc")
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import EndpointCoreConfigInput, ServedEntityInput

w = WorkspaceClient()
# Bundle the scorer's source into the model artifact from the INSTALLED package locations (the
# afc-risk-engine + afc-agent-framework wheels), so the served endpoint can import risk_engine +
# agent_framework without the wheels being on its environment. The served pyfunc is pure Python
# (decimal math + pydantic), so it needs only mlflow + pydantic at serve time (not pyspark).
code_paths = [os.path.dirname(risk_engine.__file__), os.path.dirname(agent_framework.__file__)]
pip_reqs = ["mlflow", "pydantic>=2.10.0"]

model_name = f"{catalog}.{model_schema}.risk_scorer"
with mlflow.start_run(run_name="risk_scorer"):
    mlflow.pyfunc.log_model(
        artifact_path="model",
        python_model=py_model,   # same instance, config already baked in
        code_paths=code_paths,
        signature=signature,
        input_example=example,
        registered_model_name=model_name,
        pip_requirements=pip_reqs,
    )
client = mlflow.tracking.MlflowClient()
version = max(int(m.version) for m in client.search_model_versions(f"name='{model_name}'"))
client.set_registered_model_alias(model_name, "champion", version)
print(f"registered {model_name} v{version} @champion")

endpoint_name = "afc-risk-engine"
served = ServedEntityInput(
    entity_name=model_name, entity_version=str(version),
    workload_size="Small", scale_to_zero_enabled=False,   # warm (onboarding-turn latency)
)
existing = next((e for e in w.serving_endpoints.list() if e.name == endpoint_name), None)
if existing:
    w.serving_endpoints.update_config(name=endpoint_name, served_entities=[served])
    print(f"requested update {endpoint_name} -> v{version}")
else:
    w.serving_endpoints.create(
        name=endpoint_name, config=EndpointCoreConfigInput(served_entities=[served]))
    print(f"requested create {endpoint_name} -> v{version}")

# COMMAND ----------
# MAGIC %md ### Wait for the endpoint to be READY — fail loud if provisioning fails
# MAGIC create()/update_config() are fire-and-forget: they return once Databricks ACCEPTS the request,
# MAGIC not once the endpoint serves. The endpoint then builds an image and can still land in FAILED
# MAGIC (bad dependency, model-load error). A job that reported SUCCESS on "requested" would leave a
# MAGIC broken endpoint behind a green run — the swallowed-failure trap. So we poll to a terminal state
# MAGIC and RAISE unless it is actually serving.

# COMMAND ----------
import time

DEADLINE_MIN = 30
deadline = None  # set from a passed-in timestamp base to stay resume-safe; here we bound by iterations
poll_every_s = 20
max_polls = (DEADLINE_MIN * 60) // poll_every_s
ready = False
last = None
for _ in range(int(max_polls)):
    ep = w.serving_endpoints.get(endpoint_name)
    state = ep.state
    ready_state = getattr(state, "ready", None)
    update_state = getattr(state, "config_update", None)
    last = f"ready={ready_state} config_update={update_state}"
    rs = str(ready_state)
    us = str(update_state)
    if "READY" in rs and "IN_PROGRESS" not in us:
        ready = True
        break
    if "UPDATE_FAILED" in us or "FAILED" in us:
        raise Exception(
            f"Serving endpoint {endpoint_name} FAILED to provision ({last}). The register job fails "
            f"loud rather than leave a broken endpoint behind a green run. Inspect the endpoint's "
            f"build/events logs, fix, and re-run.")
    time.sleep(poll_every_s)

if not ready:
    raise Exception(
        f"Serving endpoint {endpoint_name} did not reach READY within {DEADLINE_MIN} min ({last}). "
        f"Failing loud — do not treat this run as a successful deploy.")

print(f"endpoint {endpoint_name} is READY ({last})")
print("REGISTER + SERVE COMPLETE (single endpoint; segment-agnostic v0 champion)")
