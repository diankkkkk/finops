"""
Monte Carlo simulation engine.

Primary path: calls the Databricks Model Serving endpoint
  `global-risk-cockpit-mc` which hosts the MLflow-registered
  MonteCarloRiskModel (EWMA-calibrated volatilities, correlated MVN).

Fallback: runs the identical simulation locally using the same
  statistical model when the endpoint is unavailable.
"""
import json
import os
import time
from typing import Any, Dict, List, Optional

import numpy as np
import requests

# ── Endpoint config ────────────────────────────────────────────────────────────
ENDPOINT_NAME   = "global-risk-cockpit-mc"
MODEL_NAME      = "serverless_stable_suresh_catalog.global_risk_cockpit.monte_carlo_risk_model"
ENDPOINT_TIMEOUT = 200         # seconds — allow for scale-to-zero cold start (~100s)

ASSET_CLASSES = ["Equity", "Fixed Income", "FX", "Commodity", "Derivatives"]

# Fallback parameters (used when endpoint is unavailable)
_FALLBACK_VOLS: Dict[str, float] = {
    "Equity": 0.18, "Fixed Income": 0.04,
    "FX": 0.09,     "Commodity": 0.22, "Derivatives": 0.28,
}
_FALLBACK_CORR = np.array([
    [1.00, -0.28,  0.12,  0.30,  0.78],
    [-0.28,  1.00, -0.08, -0.12, -0.22],
    [ 0.12, -0.08,  1.00,  0.18,  0.12],
    [ 0.30, -0.12,  0.18,  1.00,  0.24],
    [ 0.78, -0.22,  0.12,  0.24,  1.00],
], dtype=float)


# ── Token helper ───────────────────────────────────────────────────────────────
def _get_token() -> str:
    """Return a bearer token for Databricks API calls."""
    # First check if db module already has a cached token
    try:
        from server import db as _db
        return _db._get_token()
    except Exception:
        pass
    # PAT fallback (local dev)
    return os.environ.get("DATABRICKS_TOKEN", "")


def _get_host() -> str:
    host = os.environ.get("DATABRICKS_HOST", "")
    if not host.startswith("http"):
        host = "https://" + host
    return host


# ── Endpoint invocation ────────────────────────────────────────────────────────
def _call_endpoint(
    positions: List[Dict],
    shocks: Dict[str, float],
    current_nav: float,
    n_sims: int,
    token: str,
    host: str,
) -> Optional[Dict]:
    """
    Call the Databricks Model Serving endpoint.
    Returns the MC result dict, or None on any failure.
    """
    url = f"{host}/serving-endpoints/{ENDPOINT_NAME}/invocations"
    payload = {
        "dataframe_records": [{
            "positions_json": json.dumps(positions),
            "shocks_json":    json.dumps(shocks),
            "current_nav":    current_nav,
            "n_sims":         n_sims,
        }]
    }
    try:
        t0 = time.time()
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {token}",
                     "Content-Type": "application/json"},
            json=payload,
            timeout=ENDPOINT_TIMEOUT,
        )
        latency_ms = int((time.time() - t0) * 1000)
        if resp.status_code != 200:
            print(f"[monte_carlo] endpoint returned {resp.status_code}: {resp.text[:300]}")
            return None

        body = resp.json()
        # Model Serving wraps pyfunc output as {"predictions": [...]}
        predictions = body.get("predictions", [])
        if not predictions:
            return None

        result_json = predictions[0].get("result_json", "")
        result = json.loads(result_json)
        result["_source"]     = "mlflow_endpoint"
        result["_endpoint"]   = ENDPOINT_NAME
        result["_latency_ms"] = latency_ms
        return result

    except requests.exceptions.Timeout:
        print(f"[monte_carlo] endpoint timed out after {ENDPOINT_TIMEOUT}s")
        return None
    except Exception as e:
        print(f"[monte_carlo] endpoint call failed: {e}")
        return None


# ── Local fallback simulation ──────────────────────────────────────────────────
def _run_local(
    positions: List[Dict[str, Any]],
    shocks: Dict[str, float],
    current_nav: float,
    n_sims: int = 10_000,
    vols: Optional[Dict[str, float]] = None,
    corr: Optional[np.ndarray] = None,
) -> Dict[str, Any]:
    """Identical statistical model, runs in-process."""
    vols = vols or _FALLBACK_VOLS
    corr = corr if corr is not None else _FALLBACK_CORR

    mv_by_class: Dict[str, float] = {}
    for p in positions:
        cls = p["asset_class"]
        mv_by_class[cls] = mv_by_class.get(cls, 0.0) + float(p["market_value"])

    present = [c for c in ASSET_CLASSES if c in mv_by_class]
    if not present:
        return _empty_result(n_sims)

    idx   = [ASSET_CLASSES.index(c) for c in present]
    scale = np.sqrt(1 / 252)
    v     = np.array([vols.get(c, 0.15) * scale for c in present])
    sub   = corr[np.ix_(idx, idx)]
    cov   = np.diag(v) @ sub @ np.diag(v)
    means = np.array([shocks.get(c, 0.0) for c in present])
    mvs   = np.array([mv_by_class[c] for c in present])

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
    mean_by_class = {present[j]: float(sim_returns.mean(axis=0)[j] * mvs[j])
                     for j in range(len(present))}

    return {
        "simulations":               n_sims,
        "horizon_days":              1,
        "mean_impact":               mean_impact,
        "mean_impact_pct":           (mean_impact / current_nav * 100) if current_nav else 0,
        "var_95":                    var_95,
        "var_95_pct":                (var_95 / current_nav * 100) if current_nav else 0,
        "var_99":                    var_99,
        "var_99_pct":                (var_99 / current_nav * 100) if current_nav else 0,
        "cvar_95":                   cvar_95,
        "cvar_99":                   cvar_99,
        "best_case":                 float(np.percentile(pnl, 97.5)),
        "worst_case":                float(np.percentile(pnl, 2.5)),
        "std_dev":                   float(pnl.std()),
        "distribution":              distribution,
        "percentiles":               percentiles,
        "mean_impact_by_asset_class": mean_by_class,
        "_source":                   "local_fallback",
    }


# ── Public API ─────────────────────────────────────────────────────────────────
def run_monte_carlo(
    positions: List[Dict[str, Any]],
    shocks: Dict[str, float],
    current_nav: float,
    n_sims: int = 10_000,
    horizon_days: int = 1,
) -> Dict[str, Any]:
    """
    Run Monte Carlo stress test.
    Tries the Databricks Model Serving endpoint first; falls back to local.
    """
    token = _get_token()
    host  = _get_host()

    result = None
    if token and host:
        result = _call_endpoint(positions, shocks, current_nav, n_sims, token, host)

    if result is None:
        print("[monte_carlo] using local fallback simulation")
        result = _run_local(positions, shocks, current_nav, n_sims)

    return result


def _empty_result(n_sims: int) -> Dict[str, Any]:
    return {
        "simulations": n_sims, "horizon_days": 1,
        "mean_impact": 0.0, "mean_impact_pct": 0.0,
        "var_95": 0.0, "var_95_pct": 0.0,
        "var_99": 0.0, "var_99_pct": 0.0,
        "cvar_95": 0.0, "cvar_99": 0.0,
        "best_case": 0.0, "worst_case": 0.0, "std_dev": 0.0,
        "distribution": [], "percentiles": {},
        "mean_impact_by_asset_class": {},
        "_source": "empty",
    }
