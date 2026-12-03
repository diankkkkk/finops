"""
Register the Monte Carlo Risk Model in Databricks MLflow / Unity Catalog.

Run this as a serverless Databricks job:
  databricks jobs create --json @06_risk_engine/register_mc_job.json --profile fevm-suresh
  databricks jobs run-now --job-id <id> --profile fevm-suresh

What it does:
  1. Queries var_history Delta table to calibrate EWMA volatilities
  2. Defines a pyfunc MLflow model with the calibrated parameters
  3. Logs experiment run with params + metrics
  4. Registers model in UC: serverless_stable_suresh_catalog.global_risk_cockpit.monte_carlo_risk_model
  5. Prints the run_id and model version (captured as job output)
"""
import os
import json
import tempfile

import mlflow
import mlflow.pyfunc
import numpy as np
import pandas as pd
import requests

# ── Databricks connection ──────────────────────────────────────────────────────
HOST  = os.environ.get("DATABRICKS_HOST", "")
if not HOST.startswith("http"):
    HOST = "https://" + HOST

TOKEN = os.environ.get("DATABRICKS_TOKEN", "")

WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "cf2f0bfeff1b2c61")
CATALOG      = "serverless_stable_suresh_catalog"
SCHEMA       = "global_risk_cockpit"
MODEL_NAME   = f"{CATALOG}.{SCHEMA}.monte_carlo_risk_model"
_WS_USER     = os.environ.get("WORKSPACE_USER", "suresh.sethuramaswamy@databricks.com")
EXPERIMENT   = f"/Users/{_WS_USER}/global-risk-cockpit/monte_carlo_v1"


def _sql(query: str) -> list[dict]:
    """Execute SQL via Statement Execution API."""
    resp = requests.post(
        f"{HOST}/api/2.0/sql/statements/",
        headers={"Authorization": f"Bearer {TOKEN}"},
        json={
            "statement": query,
            "warehouse_id": WAREHOUSE_ID,
            "catalog": CATALOG,
            "schema": SCHEMA,
            "wait_timeout": "30s",
            "format": "JSON_ARRAY",
        },
        timeout=60,
    )
    data = resp.json()
    schema_cols = data.get("manifest", {}).get("schema", {}).get("columns", [])
    col_names = [c["name"] for c in schema_cols]
    rows = data.get("result", {}).get("data_array", [])
    return [dict(zip(col_names, row)) for row in rows]


# ── 1. Calibrate volatilities from VaR history ─────────────────────────────────
print("Fetching VaR history from Delta Lake…")
try:
    var_hist = _sql("""
        SELECT calc_date, CAST(var_95 AS DOUBLE) AS var_95, CAST(nav AS DOUBLE) AS nav
        FROM var_history
        WHERE fund_id = 'GLOBAL_ALPHA'
          AND var_95 IS NOT NULL
        ORDER BY calc_date DESC
        LIMIT 252
    """)
    print(f"  Loaded {len(var_hist)} VaR observations")
except Exception as e:
    print(f"  VaR history load failed ({e}), using prior estimates")
    var_hist = []

# EWMA with RiskMetrics λ=0.94
LAMBDA = 0.94
ASSET_CLASSES = ["Equity", "Fixed Income", "FX", "Commodity", "Derivatives"]
BASE_VOLS = {
    "Equity": 0.18, "Fixed Income": 0.04,
    "FX": 0.09,     "Commodity": 0.22, "Derivatives": 0.28,
}
BASE_PORTFOLIO_VOL = 0.143  # 14.3% annualised as prior

if var_hist:
    var_vals  = np.array([float(r["var_95"]) for r in var_hist])
    nav_vals  = np.array([float(r["nav"]) for r in var_hist])
    # Implied daily vol as fraction of NAV (VaR_95% ≈ 1.645 * σ_daily * NAV)
    daily_vols = var_vals / (1.645 * nav_vals)
    # EWMA weights (most recent = index 0)
    w = np.array([(1 - LAMBDA) * LAMBDA**i for i in range(len(daily_vols))])
    w /= w.sum()
    ewma_daily_vol   = float(np.dot(w, daily_vols))
    implied_ann_vol  = ewma_daily_vol * np.sqrt(252)
    scale_factor     = implied_ann_vol / BASE_PORTFOLIO_VOL
    calibration_days = len(var_hist)
    ewma_var95_m     = float(np.dot(w, var_vals)) / 1e6
else:
    implied_ann_vol  = BASE_PORTFOLIO_VOL
    scale_factor     = 1.0
    calibration_days = 0
    ewma_var95_m     = 0.0

# Clip scale to reasonable range [0.5, 2.0]
scale_factor = max(0.5, min(2.0, scale_factor))
calibrated_vols = {k: round(min(v * scale_factor, 0.65), 4) for k, v in BASE_VOLS.items()}

print(f"  EWMA λ={LAMBDA}  window={calibration_days}d  "
      f"implied vol={implied_ann_vol*100:.2f}%  scale={scale_factor:.3f}")
print(f"  Calibrated vols: {calibrated_vols}")

# Correlation matrix (historically estimated for institutional multi-asset portfolio)
CORR_MATRIX = [
    [1.00, -0.28,  0.12,  0.30,  0.78],   # Equity
    [-0.28,  1.00, -0.08, -0.12, -0.22],  # Fixed Income
    [ 0.12, -0.08,  1.00,  0.18,  0.12],  # FX
    [ 0.30, -0.12,  0.18,  1.00,  0.24],  # Commodity
    [ 0.78, -0.22,  0.12,  0.24,  1.00],  # Derivatives
]

MODEL_PARAMS = {
    "asset_vol":             calibrated_vols,
    "corr":                  CORR_MATRIX,
    "asset_classes":         ASSET_CLASSES,
    "lambda_ewma":           LAMBDA,
    "calibration_window_d":  calibration_days,
    "implied_ann_vol":       round(implied_ann_vol, 6),
    "scale_factor":          round(scale_factor, 4),
}


# ── 2. pyfunc model class ──────────────────────────────────────────────────────
class MonteCarloRiskModel(mlflow.pyfunc.PythonModel):
    """
    Portfolio Monte Carlo stress-test model.

    Input DataFrame columns:
      positions_json  : JSON-serialised list[{asset_class, market_value}]
      shocks_json     : JSON-serialised {asset_class: shock_fraction}
      current_nav     : float (fund NAV in currency units)
      n_sims          : int   (number of simulation paths, default 10 000)

    Returns DataFrame with single column `result_json` containing the
    Monte Carlo statistics as a JSON string.
    """

    def load_context(self, context):
        import json
        with open(context.artifacts["params_file"]) as f:
            p = json.load(f)
        self.asset_vol    = p["asset_vol"]
        self.corr         = np.array(p["corr"])
        self.asset_classes = p["asset_classes"]

    def predict(self, context, model_input: pd.DataFrame, params=None):
        import json
        row = model_input.iloc[0]

        positions   = json.loads(str(row["positions_json"]))
        shocks      = json.loads(str(row["shocks_json"]))
        current_nav = float(row["current_nav"])
        n_sims      = int(row.get("n_sims", 10_000))

        result = self._run(positions, shocks, current_nav, n_sims)
        return pd.DataFrame([{"result_json": json.dumps(result)}])

    def _run(self, positions, shocks, current_nav, n_sims):
        mv_by_class: dict = {}
        for p in positions:
            cls = p.get("asset_class", "")
            mv  = float(p.get("market_value", 0))
            mv_by_class[cls] = mv_by_class.get(cls, 0.0) + mv

        present = [c for c in self.asset_classes if c in mv_by_class]
        if not present:
            return {"error": "no matching asset classes"}

        idx   = [self.asset_classes.index(c) for c in present]
        scale = np.sqrt(1 / 252)                          # 1-day horizon
        vols  = np.array([self.asset_vol.get(c, 0.15) * scale for c in present])

        sub_corr = self.corr[np.ix_(idx, idx)]
        cov      = np.diag(vols) @ sub_corr @ np.diag(vols)
        means    = np.array([shocks.get(c, 0.0) for c in present])
        mvs      = np.array([mv_by_class[c] for c in present])

        rng         = np.random.default_rng()
        sim_returns = rng.multivariate_normal(means, cov, size=n_sims)
        pnl         = sim_returns @ mvs

        var_95  = float(np.percentile(pnl, 5))
        var_99  = float(np.percentile(pnl, 1))
        cvar_95 = float(pnl[pnl <= var_95].mean()) if (pnl <= var_95).any() else var_95
        cvar_99 = float(pnl[pnl <= var_99].mean()) if (pnl <= var_99).any() else var_99

        counts, edges = np.histogram(pnl, bins=50)
        distribution  = [
            {"bucket_mid": float((edges[i]+edges[i+1])/2),
             "count": int(counts[i]),
             "is_loss": float((edges[i]+edges[i+1])/2) < 0}
            for i in range(len(counts))
        ]

        percentiles = {f"p{p}": float(np.percentile(pnl, p))
                       for p in [1, 5, 10, 25, 50, 75, 90, 95, 99]}

        mean_impact   = float(pnl.mean())
        mean_by_class = {
            present[j]: float(sim_returns.mean(axis=0)[j] * mvs[j])
            for j in range(len(present))
        }

        return {
            "simulations":              n_sims,
            "horizon_days":             1,
            "mean_impact":              mean_impact,
            "mean_impact_pct":          (mean_impact / current_nav * 100) if current_nav else 0,
            "var_95":                   var_95,
            "var_95_pct":               (var_95 / current_nav * 100) if current_nav else 0,
            "var_99":                   var_99,
            "var_99_pct":               (var_99 / current_nav * 100) if current_nav else 0,
            "cvar_95":                  cvar_95,
            "cvar_99":                  cvar_99,
            "best_case":                float(np.percentile(pnl, 97.5)),
            "worst_case":               float(np.percentile(pnl, 2.5)),
            "std_dev":                  float(pnl.std()),
            "distribution":             distribution,
            "percentiles":              percentiles,
            "mean_impact_by_asset_class": mean_by_class,
        }


# ── 3. Log experiment run and register model ───────────────────────────────────
print("\nSetting up MLflow…")
mlflow.set_tracking_uri("databricks")
mlflow.set_registry_uri("databricks-uc")
mlflow.set_experiment(EXPERIMENT)

with tempfile.TemporaryDirectory() as tmp:
    params_path = os.path.join(tmp, "params.json")
    with open(params_path, "w") as f:
        json.dump(MODEL_PARAMS, f, indent=2)

    print("Logging MLflow run…")
    with mlflow.start_run(run_name="monte_carlo_ewma_calibrated") as run:
        mlflow.log_params({
            "lambda_ewma":              LAMBDA,
            "calibration_window_days":  calibration_days,
            "implied_ann_vol_pct":      round(implied_ann_vol * 100, 3),
            "scale_factor":             round(scale_factor, 4),
            "model_type":               "multivariate_normal_cholesky",
            "horizon_days":             1,
        })
        mlflow.log_metrics({
            "ewma_var95_m":             ewma_var95_m,
            "calibrated_equity_vol":    calibrated_vols["Equity"],
            "calibrated_deriv_vol":     calibrated_vols["Derivatives"],
            "implied_portfolio_vol_pct": round(implied_ann_vol * 100, 3),
        })
        mlflow.log_artifact(params_path, "calibration")

        print("Logging and registering pyfunc model…")
        mlflow.pyfunc.log_model(
            artifact_path       = "model",
            python_model        = MonteCarloRiskModel(),
            artifacts           = {"params_file": params_path},
            pip_requirements    = ["numpy>=1.26.0", "pandas>=2.0.0"],
            registered_model_name = MODEL_NAME,
        )

        run_id = run.info.run_id
        print(f"\n✓ Run ID     : {run_id}")
        print(f"✓ Experiment : {EXPERIMENT}")
        print(f"✓ Model      : {MODEL_NAME}")

# ── 4. Get the latest version number ──────────────────────────────────────────
from mlflow import MlflowClient
client   = MlflowClient()
versions = client.search_model_versions(f"name='{MODEL_NAME}'")
latest   = max(versions, key=lambda v: int(v.version))
print(f"✓ Version    : {latest.version}  status={latest.status}")
print(f"\nMODEL_VERSION={latest.version}")
print(f"RUN_ID={run_id}")
