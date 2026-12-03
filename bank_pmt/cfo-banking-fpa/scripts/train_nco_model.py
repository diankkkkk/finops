"""Train + register a credit-card NCO / Net Income forecasting model (Fix #6 — Forecast model).

- Generates ~24 months of synthetic credit-card actuals (NCO, Provision, Net Income, drivers)
- Trains an sklearn GradientBoostingRegressor on the panel to predict next-month NCO
- Logs with MLflow, registers to `fpa_demo_v2.models.nco_forecast`
- Deploys to a Model Serving endpoint `fpa-bank-nco-forecast`

Run:  DATABRICKS_CONFIG_PROFILE=<your-databricks-profile> uv run python scripts/train_nco_model.py
"""

from __future__ import annotations

import os
import sys
import time

import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import (
    EndpointCoreConfigInput,
    ServedEntityInput,
)
from mlflow.models.signature import infer_signature
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split

from _databricks_env import experiment_root, workspace_host


CATALOG = "fpa_demo_v2"
SCHEMA = "models"
MODEL_NAME = "nco_forecast"
ENDPOINT_NAME = "fpa-bank-nco-forecast"
FULL_MODEL = f"{CATALOG}.{SCHEMA}.{MODEL_NAME}"


def generate_panel(n_months: int = 24, seed: int = 42) -> pd.DataFrame:
    """Synthetic monthly credit-card panel — 1 LoB, 24 months."""
    rng = np.random.default_rng(seed)
    months = pd.date_range("2024-06-01", periods=n_months, freq="MS")
    # Macro path — unemployment slowly rising from 3.8% to 4.2%
    unemp = np.linspace(3.8, 4.2, n_months) + rng.normal(0, 0.05, n_months)
    # GDP growth oscillating around 2.2%
    gdp = 2.2 + 0.3 * np.sin(np.linspace(0, 4 * np.pi, n_months)) + rng.normal(0, 0.1, n_months)
    # COF rising on Fed-path repricing
    cof = 4.6 + np.linspace(0, 0.4, n_months) + rng.normal(0, 0.03, n_months)
    # Roll rate trending up with unemployment lag-3
    roll_rate = 1.2 + 0.05 * np.roll(unemp, 3) + rng.normal(0, 0.04, n_months)
    # Receivables growing
    balances = np.linspace(88_000_000_000, 92_500_000_000, n_months)
    # Active accounts growing
    actives = np.linspace(37_000_000, 38_300_000, n_months)
    # Synthetic NCO: function of unemp, roll_rate, balances
    nco_pct = 0.13 + 0.012 * (unemp - 3.8) + 0.05 * (roll_rate - 1.2) + rng.normal(0, 0.005, n_months)
    # NCO $ = nco_pct/100 * balances / 12 (monthly)
    nco_dollars = (nco_pct / 100.0) * balances / 12.0
    # Provision = NCO + small CECL build
    provision = nco_dollars * 0.62 + rng.normal(0, 1_500_000, n_months)
    # Net Income roughly $100-130M range
    net_income = (
        110_000_000
        + 8_000_000 * gdp
        - 6_000_000 * unemp
        - (nco_dollars - 135_000_000) * 0.6
        + rng.normal(0, 2_000_000, n_months)
    )
    return pd.DataFrame({
        "month": months,
        "unemployment_pct": unemp.round(3),
        "gdp_growth_pct": gdp.round(3),
        "cof_pct": cof.round(3),
        "roll_rate_pct": roll_rate.round(3),
        "balances_usd": balances.round(0),
        "active_accounts": actives.round(0),
        "nco_usd": nco_dollars.round(0),
        "provision_usd": provision.round(0),
        "net_income_usd": net_income.round(0),
    })


FEATURES = [
    "unemployment_pct",
    "gdp_growth_pct",
    "cof_pct",
    "roll_rate_pct",
    "balances_usd",
    "active_accounts",
]
TARGETS = ["nco_usd", "provision_usd", "net_income_usd"]


def main() -> None:
    print("=== Train + register fpa_demo_v2.models.nco_forecast ===", flush=True)

    df = generate_panel()
    print(f"Synthetic panel: {len(df)} months, {df['month'].min().date()} → {df['month'].max().date()}")

    X = df[FEATURES]
    y = df[TARGETS]

    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=7)

    # Multi-output (NCO + Provision + Net Income) via separate booster per target.
    from sklearn.multioutput import MultiOutputRegressor

    model = MultiOutputRegressor(GradientBoostingRegressor(n_estimators=200, max_depth=3, learning_rate=0.05, random_state=42))

    ws = WorkspaceClient()
    mlflow.set_registry_uri("databricks-uc")
    mlflow.set_tracking_uri("databricks")
    mlflow.set_experiment(f"{experiment_root(ws)}/fpa-bank-demo-v2-nco-forecast")

    with mlflow.start_run(run_name="nco_forecast_train") as run:
        model.fit(X_tr, y_tr)
        pred = model.predict(X_te)
        for i, tgt in enumerate(TARGETS):
            mae = mean_absolute_error(y_te[tgt], pred[:, i])
            r2 = r2_score(y_te[tgt], pred[:, i])
            mlflow.log_metric(f"mae_{tgt}", float(mae))
            mlflow.log_metric(f"r2_{tgt}", float(r2))
            print(f"  {tgt}:  MAE=${mae:,.0f}   R²={r2:.3f}")

        sig = infer_signature(X_tr, model.predict(X_tr))
        mlflow.sklearn.log_model(
            sk_model=model,
            artifact_path="model",
            signature=sig,
            input_example=X_tr.head(3),
            registered_model_name=FULL_MODEL,
        )
        print(f"Logged run: {run.info.run_id}")

    # Find the latest version of the registered model
    from mlflow import MlflowClient

    client = MlflowClient(registry_uri="databricks-uc")
    versions = client.search_model_versions(f"name='{FULL_MODEL}'")
    if not versions:
        print("ERROR: no model version found in UC registry", file=sys.stderr)
        sys.exit(1)
    latest = max(versions, key=lambda v: int(v.version))
    print(f"Registered: {FULL_MODEL} version {latest.version}")

    # Alias for serving endpoint to follow ('Production')
    try:
        client.set_registered_model_alias(name=FULL_MODEL, alias="Production", version=latest.version)
        print(f"Aliased version {latest.version} → 'Production'")
    except Exception as e:
        print(f"Alias step skipped: {e}")

    # Deploy / update serving endpoint
    print(f"\nDeploying endpoint: {ENDPOINT_NAME} ...")
    served = ServedEntityInput(
        entity_name=FULL_MODEL,
        entity_version=latest.version,
        workload_size="Small",
        scale_to_zero_enabled=True,
    )
    cfg = EndpointCoreConfigInput(name=ENDPOINT_NAME, served_entities=[served])

    try:
        existing = ws.serving_endpoints.get(name=ENDPOINT_NAME)
        if existing:
            print(f"Updating existing endpoint {ENDPOINT_NAME} ...")
            ws.serving_endpoints.update_config(name=ENDPOINT_NAME, served_entities=[served])
    except Exception:
        print(f"Creating new endpoint {ENDPOINT_NAME} ...")
        ws.serving_endpoints.create(name=ENDPOINT_NAME, config=cfg)

    # Don't wait for endpoint READY here — provisioning is async (cold start ~5-10 min).
    # The pill will deep-link to the workspace endpoint page where the customer can see status.
    host = workspace_host(ws)
    print(f"\n✓ Done. Endpoint will provision asynchronously.\n"
          f"  Endpoint page: {host}/ml/endpoints/{ENDPOINT_NAME}\n"
          f"  Model in UC:   {host}/explore/data/{CATALOG}/{SCHEMA}/{MODEL_NAME}")


if __name__ == "__main__":
    main()
