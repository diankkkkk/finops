"""Shared train + UC-register + serving-endpoint deploy for specialty forecast models.

Each of the 4 train scripts (train_{nim,acquisition,spend,rewards}_model.py) imports
`train_and_deploy()` and passes its FEATURES, TARGETS, and model name.
"""

from __future__ import annotations

import sys

import mlflow
import mlflow.sklearn
import pandas as pd
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import EndpointCoreConfigInput, ServedEntityInput
from mlflow import MlflowClient
from mlflow.models.signature import infer_signature
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split
from sklearn.multioutput import MultiOutputRegressor

from _databricks_env import experiment_root, workspace_host

CATALOG = "fpa_demo_v2"
SCHEMA = "models"


def train_and_deploy(
    *,
    panel: pd.DataFrame,
    features: list[str],
    targets: list[str],
    model_name: str,        # UC model name, e.g. "nim_forecast"
    endpoint_name: str,     # serving endpoint name, e.g. "fpa-bank-nim-forecast"
    run_name: str | None = None,
) -> None:
    full_model = f"{CATALOG}.{SCHEMA}.{model_name}"
    run_name = run_name or f"{model_name}_train"

    print(f"=== Train + register {full_model} ===", flush=True)
    print(f"  features: {features}")
    print(f"  targets:  {targets}")
    print(f"  panel:    {len(panel)} rows, {panel['month'].min().date()} → {panel['month'].max().date()}")

    X = panel[features]
    y = panel[targets]

    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=7)

    model = MultiOutputRegressor(
        GradientBoostingRegressor(n_estimators=200, max_depth=3, learning_rate=0.05, random_state=42)
    )

    ws = WorkspaceClient()
    mlflow.set_registry_uri("databricks-uc")
    mlflow.set_tracking_uri("databricks")
    mlflow.set_experiment(f"{experiment_root(ws)}/fpa-bank-demo-v2-{model_name.replace('_', '-')}")

    with mlflow.start_run(run_name=run_name) as run:
        model.fit(X_tr, y_tr)
        pred = model.predict(X_te)
        for i, tgt in enumerate(targets):
            mae = mean_absolute_error(y_te[tgt], pred[:, i])
            r2 = r2_score(y_te[tgt], pred[:, i])
            mlflow.log_metric(f"mae_{tgt}", float(mae))
            mlflow.log_metric(f"r2_{tgt}", float(r2))
            print(f"  {tgt}:  MAE={mae:,.2f}   R²={r2:.3f}")

        sig = infer_signature(X_tr, model.predict(X_tr))
        mlflow.sklearn.log_model(
            sk_model=model,
            artifact_path="model",
            signature=sig,
            input_example=X_tr.head(3),
            registered_model_name=full_model,
        )
        print(f"Logged run: {run.info.run_id}")

    # Look up latest version + tag with `prod` alias.
    client = MlflowClient(registry_uri="databricks-uc")
    versions = client.search_model_versions(f"name='{full_model}'")
    if not versions:
        print(f"ERROR: no model version found for {full_model}", file=sys.stderr)
        sys.exit(1)
    latest = max(versions, key=lambda v: int(v.version))
    print(f"Registered: {full_model} version {latest.version}")
    try:
        client.set_registered_model_alias(name=full_model, alias="prod", version=latest.version)
        print(f"Aliased version {latest.version} → 'prod'")
    except Exception as e:
        print(f"Alias step skipped: {e}")

    # Create / update serving endpoint.
    served = ServedEntityInput(
        entity_name=full_model,
        entity_version=latest.version,
        workload_size="Small",
        scale_to_zero_enabled=True,
    )
    cfg = EndpointCoreConfigInput(name=endpoint_name, served_entities=[served])

    try:
        ws.serving_endpoints.get(name=endpoint_name)
        print(f"Updating existing endpoint {endpoint_name} ...")
        ws.serving_endpoints.update_config(name=endpoint_name, served_entities=[served])
    except Exception:
        print(f"Creating new endpoint {endpoint_name} ...")
        ws.serving_endpoints.create(name=endpoint_name, config=cfg)

    host = workspace_host(ws)
    print(
        f"\n✓ Done. Endpoint provisioning asynchronously.\n"
        f"  Endpoint: {host}/ml/endpoints/{endpoint_name}\n"
        f"  Model:    {host}/explore/data/{CATALOG}/{SCHEMA}/{model_name}\n"
    )
