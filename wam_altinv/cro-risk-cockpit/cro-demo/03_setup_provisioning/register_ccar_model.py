"""register_ccar_model.py — Register the CCAR projection model in UC.

Logs the model class once to an MLflow run + registers it in the Unity
Catalog Model Registry under
`serverless_stable_suresh_catalog.global_risk_cockpit.ccar_projection_model`.

Subsequent /api/ccar/rerun calls reference this registered model name +
version. Validators can load it from a notebook with one line:

    mlflow.pyfunc.load_model("models:/<full_name>/<version>")

Idempotent: re-running creates a new MODEL VERSION but does NOT replace
the registered model. The latest version is always promoted to the
`Production` alias.

Usage:
  python register_ccar_model.py
"""
from __future__ import annotations
import os
import sys
from pathlib import Path

# Allow `from server.ml_models.ccar_model import ...`.
# `__file__` is undefined when run inside an ipykernel — fall back to a known workspace path.
try:
    _here = Path(__file__).parent.parent  # repo root (server/ lives one level up)
except NameError:
    _here = Path(os.environ.get("WORKSPACE_BASE", "/Workspace/Users/suresh.sethuramaswamy@databricks.com/global-risk-cockpit"))
sys.path.insert(0, str(_here))

import mlflow
from mlflow.models.signature import ModelSignature
from mlflow.types.schema import Schema, ColSpec
import pandas as pd

from server.ml_models.ccar_model import CCARProjectionModel

MODEL_UC_NAME = "serverless_stable_suresh_catalog.global_risk_cockpit.ccar_projection_model"
_WS_USER = os.environ.get("WORKSPACE_USER", "suresh.sethuramaswamy@databricks.com")
EXPERIMENT_NAME = f"/Users/{_WS_USER}/grc_ccar_runs"


def main() -> None:
    # Use UC-based Model Registry (Databricks default for managed workspaces)
    mlflow.set_registry_uri("databricks-uc")
    mlflow.set_tracking_uri("databricks")

    mlflow.set_experiment(EXPERIMENT_NAME)

    # Build input + output signature for the registered model
    input_schema = Schema([
        ColSpec("double", "initial_cet1_usd"),
        ColSpec("double", "total_rwa_usd"),
        ColSpec("integer", "cycle_year"),
    ])
    output_schema = Schema([
        ColSpec("string",  "scenario_id"),
        ColSpec("integer", "cycle_year"),
        ColSpec("string",  "business_line"),
        ColSpec("integer", "q_index"),
        ColSpec("string",  "q_label"),
        ColSpec("double",  "ppnr_usd"),
        ColSpec("double",  "credit_losses_usd"),
        ColSpec("double",  "market_losses_usd"),
        ColSpec("double",  "op_losses_usd"),
        ColSpec("double",  "pre_tax_net_income_usd"),
        ColSpec("double",  "rwa_usd"),
        ColSpec("double",  "cet1_usd"),
        ColSpec("double",  "cet1_ratio"),
        ColSpec("double",  "cet1_min_requirement"),
        ColSpec("double",  "buffer_headroom_pct"),
        ColSpec("boolean", "breach_min"),
    ])
    sig = ModelSignature(inputs=input_schema, outputs=output_schema)

    import numpy as np
    input_example = pd.DataFrame([{
        "initial_cet1_usd": 9_800_000_000.0,
        "total_rwa_usd":    54_800_000_000.0,
        "cycle_year":       np.int32(2026),
    }])

    with mlflow.start_run(run_name="ccar_register"):
        mlflow.log_param("regulator",     "US Federal Reserve")
        mlflow.log_param("cycle_year",    2026)
        mlflow.log_param("scenarios",     "BASELINE,ADVERSE,SEVERELY_ADVERSE")
        mlflow.log_param("business_lines",6)
        mlflow.log_param("projection_horizon_quarters", 9)
        mlflow.set_tag("intent",          "registration")
        mlflow.set_tag("model_family",    "CCAR projection")
        mlflow.set_tag("sr11_7_governed", "true")

        model_info = mlflow.pyfunc.log_model(
            artifact_path="ccar_model",
            python_model=CCARProjectionModel(),
            signature=sig,
            input_example=input_example,
            registered_model_name=MODEL_UC_NAME,
        )
        print(f"  ✓ Model logged + registered: {model_info.model_uri}")
        print(f"    Run ID:  {mlflow.active_run().info.run_id}")
        print(f"    UC name: {MODEL_UC_NAME}")


if __name__ == "__main__":
    main()
