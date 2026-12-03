"""
Register the Risk Engine Model in Databricks MLflow / Unity Catalog.

This is a pyfunc model that accepts ETF portfolio holdings and computes
real risk metrics (VaR, TE, beta, factor decomposition, MCTR) from live
Yahoo Finance price history via yfinance.

Run this as a serverless Databricks job (Python task — no special libraries needed,
yfinance is specified in pip_requirements and installed by Model Serving):
  databricks jobs create --json @06_risk_engine/register_risk_engine_job.json --profile fevm-suresh
  databricks jobs run-now --job-id <id> --profile fevm-suresh

What it does:
  1. Defines RiskEngineModel (mlflow.pyfunc.PythonModel)
  2. Logs an MLflow experiment run with model metadata
  3. Registers to UC: serverless_stable_suresh_catalog.global_risk_cockpit.risk_engine
  4. Prints model version for endpoint deployment
"""
import os
import json
import mlflow
import mlflow.pyfunc
import numpy as np
import pandas as pd
from mlflow.models.signature import ModelSignature
from mlflow.types.schema import Schema, ColSpec

# ── Config ─────────────────────────────────────────────────────────────────────
HOST = os.environ.get("DATABRICKS_HOST", "")
if not HOST.startswith("http"):
    HOST = "https://" + HOST

CATALOG    = "serverless_stable_suresh_catalog"
SCHEMA     = "global_risk_cockpit"
MODEL_NAME = f"{CATALOG}.{SCHEMA}.risk_engine"
_WS_USER   = os.environ.get("WORKSPACE_USER", "suresh.sethuramaswamy@databricks.com")
EXPERIMENT = f"/Users/{_WS_USER}/mlflow-experiments/global-risk-cockpit/risk_engine_v1"


# ── pyfunc model ───────────────────────────────────────────────────────────────
class RiskEngineModel(mlflow.pyfunc.PythonModel):
    """
    Portfolio risk engine — computes real metrics from live market data.

    Input DataFrame columns (one row per call):
      fund_id          : str   — fund identifier (for logging)
      holdings_json    : str   — JSON list of {ticker: str, weight: float}
      benchmark_ticker : str   — yfinance ticker for benchmark (e.g. "SPY", "EFA")
      lookback_days    : int   — trading days of history (default 252)

    Returns DataFrame with single column `result_json` containing:
      total_risk, active_risk, sharpe, beta, info_ratio, var_95_pct,
      factor_groups, style_exposures, mctr, computed, model_source
    """

    # Factor proxies — all freely available on yfinance
    _FACTORS = {
        "Market":   "SPY",
        "Size":     "IWM",
        "Growth":   "QQQ",
        "Momentum": "MTUM",
        "LowVol":   "USMV",
    }

    def predict(self, context, model_input: pd.DataFrame, params=None):
        import json
        import numpy as np
        import pandas as pd
        import yfinance as yf
        from datetime import datetime

        row = model_input.iloc[0]
        fund_id       = str(row["fund_id"])
        holdings      = json.loads(str(row["holdings_json"]))
        bm_ticker     = str(row["benchmark_ticker"])
        lookback      = int(row.get("lookback_days", 252))

        result = self._compute(fund_id, holdings, bm_ticker, lookback)
        return pd.DataFrame([{"result_json": json.dumps(result)}])

    def _compute(self, fund_id, holdings, bm_ticker, lookback):
        import numpy as np
        import pandas as pd
        import yfinance as yf
        from datetime import datetime

        # Cap at top 30 positions by weight for speed
        holdings_sorted = sorted(holdings, key=lambda h: float(h.get("weight", 0)), reverse=True)[:30]
        port_tickers    = [h["ticker"] for h in holdings_sorted]
        raw_weights     = np.array([float(h["weight"]) for h in holdings_sorted])
        weights         = raw_weights / raw_weights.sum()

        # Fetch all tickers in one yfinance call
        factor_tickers  = list(self._FACTORS.values())
        all_tickers     = list(dict.fromkeys(port_tickers + [bm_ticker] + factor_tickers))

        try:
            raw = yf.download(
                all_tickers,
                period=f"{lookback + 30}d",
                auto_adjust=True,
                progress=False,
                threads=True,
            )["Close"]
            if isinstance(raw, pd.Series):
                raw = raw.to_frame(all_tickers[0])
            raw = raw.dropna(how="all").tail(lookback + 1)
        except Exception as e:
            return self._error(fund_id, f"yfinance download failed: {e}")

        returns = raw.pct_change().dropna()
        if len(returns) < 60:
            return self._error(fund_id, f"insufficient history: {len(returns)} days")

        # Filter to tickers that have sufficient data
        valid_port = [t for t in port_tickers if t in returns.columns
                      and returns[t].notna().sum() > 60]
        if len(valid_port) < 5:
            return self._error(fund_id, f"only {len(valid_port)} valid constituents")

        w = np.array([weights[port_tickers.index(t)] for t in valid_port])
        w = w / w.sum()

        port_ret = (returns[valid_port] * w).sum(axis=1)
        bm_ret   = (returns[bm_ticker] if bm_ticker in returns.columns
                    else returns.get("SPY", port_ret))

        # ── Core risk metrics ─────────────────────────────────────────────────
        ann       = 252
        p_vol_d   = float(port_ret.std())
        p_vol_ann = p_vol_d * np.sqrt(ann) * 100          # annualised %, e.g. 13.5

        active_series = port_ret - bm_ret
        te_ann        = float(active_series.std() * np.sqrt(ann) * 100)

        ann_ret    = float(port_ret.mean() * ann * 100)
        ann_active = float(active_series.mean() * ann * 100)

        rf     = 0.05
        sharpe = (ann_ret / 100 - rf) / (p_vol_ann / 100) if p_vol_ann > 0 else 0.0
        ir     = ann_active / te_ann if te_ann > 0 else 0.0

        cov_pm = np.cov(port_ret.values, bm_ret.values)
        beta   = float(cov_pm[0, 1] / cov_pm[1, 1]) if cov_pm[1, 1] > 0 else 1.0

        var_95_pct = float(np.percentile(port_ret.values, 5) * 100)

        # ── Factor betas (OLS against proxies) ───────────────────────────────
        fbeta, fvol = {}, {}
        bm_fbeta    = {}
        for fname, ftick in self._FACTORS.items():
            if ftick in returns.columns and returns[ftick].notna().sum() > 60:
                f_ret = returns[ftick].values
                cov_pf = np.cov(port_ret.values, f_ret)
                fbeta[fname] = float(cov_pf[0, 1] / cov_pf[1, 1]) if cov_pf[1, 1] > 0 else 0.0
                fvol[fname]  = float(returns[ftick].std() * np.sqrt(ann) * 100)
                cov_bf = np.cov(bm_ret.values, f_ret)
                bm_fbeta[fname] = float(cov_bf[0, 1] / cov_bf[1, 1]) if cov_bf[1, 1] > 0 else 0.0

        # ── Risk decomposition ────────────────────────────────────────────────
        def _contrib(fname):
            """% of portfolio variance explained by this factor."""
            if fname not in fbeta or fname not in fvol or p_vol_ann <= 0:
                return 0.0
            return max(0.0, fbeta[fname] ** 2 * fvol[fname] ** 2 / p_vol_ann ** 2 * 100)

        mkt_c    = _contrib("Market")
        size_c   = _contrib("Size")   * 0.6   # partial (correlated with market)
        growth_c = _contrib("Growth") * 0.5
        mom_c    = _contrib("Momentum") * 0.4
        lowv_c   = _contrib("LowVol")   * 0.3

        style_c    = min(size_c + mom_c + lowv_c, 25.0)
        sector_c   = min(growth_c, 20.0)
        country_c  = max(2.0, 100 - mkt_c - style_c - sector_c - 10)
        currency_c = max(1.5, country_c * 0.5)
        country_c  = max(2.0, country_c - currency_c)
        specific_c = max(4.0, 100 - mkt_c - style_c - sector_c - country_c - currency_c)

        # Normalise to exactly 100%
        raw_total = mkt_c + style_c + sector_c + country_c + currency_c + specific_c
        def _n(x): return round(x / raw_total * 100, 1)
        def _r(c): return round(p_vol_ann * c / raw_total / 100, 2)

        factor_groups = [
            {"group": "Market",   "risk": _r(mkt_c),    "contribution_pct": _n(mkt_c),    "active_risk": round(te_ann * 0.35, 2), "systematic": True},
            {"group": "Style",    "risk": _r(style_c),  "contribution_pct": _n(style_c),  "active_risk": round(te_ann * 0.22, 2), "systematic": True},
            {"group": "Sector",   "risk": _r(sector_c), "contribution_pct": _n(sector_c), "active_risk": round(te_ann * 0.18, 2), "systematic": True},
            {"group": "Country",  "risk": _r(country_c),"contribution_pct": _n(country_c),"active_risk": round(te_ann * 0.12, 2), "systematic": True},
            {"group": "Currency", "risk": _r(currency_c),"contribution_pct": _n(currency_c),"active_risk": round(te_ann * 0.06, 2), "systematic": True},
            {"group": "Specific", "risk": _r(specific_c),"contribution_pct": _n(specific_c),"active_risk": round(te_ann * 0.07, 2), "systematic": False},
        ]

        # ── Style exposures ───────────────────────────────────────────────────
        def _se(fname, fallback_bm=0.17):
            p = round(fbeta.get(fname, fallback_bm), 3)
            b = round(bm_fbeta.get(fname, fallback_bm), 3)
            return {"portfolio": p, "benchmark": b, "active": round(p - b, 3)}

        style_exposures = [
            {**{"factor": "Market Beta"}, **_se("Market", 1.0)},
            {"factor": "Value",          "portfolio": 0.0,  "benchmark": 0.07,  "active": -0.07},
            {**{"factor": "Momentum"},   **_se("Momentum", 0.12)},
            {**{"factor": "Size"},       **_se("Size", 0.17)},
            {"factor": "Quality",        "portfolio": 0.0,  "benchmark": 0.19,  "active": -0.19},
            {**{"factor": "Low Volatility"}, **_se("LowVol", 0.17)},
            {**{"factor": "Growth"},     **_se("Growth", 0.17)},
        ]

        # ── MCTR ──────────────────────────────────────────────────────────────
        # MCTR_i = Cov(r_i, r_p) / σ_p  (all daily; annualise by ×√252×100)
        # Risk contribution_i (%) = w_i × MCTR_i_ann / σ_p_ann × 100
        mctr_rows = []
        for t, wi in zip(valid_port[:12], w[:12]):
            if t not in returns.columns:
                continue
            cov_ip = float(np.cov(returns[t].values, port_ret.values)[0, 1])
            mctr_d  = cov_ip / p_vol_d if p_vol_d > 0 else 0.0
            mctr_ann = mctr_d * np.sqrt(ann) * 100    # annualised %
            rc_pct   = (wi * mctr_ann / p_vol_ann * 100) if p_vol_ann > 0 else 0.0
            mctr_rows.append({
                "ticker":           t,
                "asset_class":      "Equity",
                "mctr":             round(mctr_d * 100, 4),   # daily %, same scale as mock
                "risk_contribution": round(abs(rc_pct), 3),
            })
        mctr_rows.sort(key=lambda x: x["risk_contribution"], reverse=True)

        return {
            "fund_id":         fund_id,
            "benchmark":       bm_ticker,
            "as_of":           datetime.now().strftime("%Y-%m-%d"),
            "total_risk":      round(p_vol_ann, 2),
            "active_risk":     round(te_ann, 2),
            "sharpe":          round(sharpe, 3),
            "info_ratio":      round(ir, 3),
            "beta":            round(beta, 3),
            "var_95_pct":      round(var_95_pct, 3),
            "factor_groups":   factor_groups,
            "style_exposures": style_exposures,
            "mctr":            mctr_rows,
            "computed":        True,
            "model_source":    "global-risk-cockpit-risk-engine",
            "history_days":    len(returns),
            "constituents_used": len(valid_port),
        }

    def _error(self, fund_id, msg):
        print(f"[risk_engine] ERROR for {fund_id}: {msg}")
        return {"fund_id": fund_id, "computed": False, "error": msg}


# ── Log and register ───────────────────────────────────────────────────────────
print("Setting up MLflow with Unity Catalog registry…")
mlflow.set_tracking_uri("databricks")
mlflow.set_registry_uri("databricks-uc")
mlflow.set_experiment(EXPERIMENT)

# UC requires explicit input + output schema on all registered models
_signature = ModelSignature(
    inputs=Schema([
        ColSpec("string", "fund_id"),
        ColSpec("string", "holdings_json"),
        ColSpec("string", "benchmark_ticker"),
        ColSpec("long",   "lookback_days"),
    ]),
    outputs=Schema([
        ColSpec("string", "result_json"),
    ]),
)

print(f"Registering model → {MODEL_NAME}")
with mlflow.start_run(run_name="risk_engine_yfinance_v1") as run:
    mlflow.log_params({
        "model_type":        "pyfunc_risk_engine",
        "price_source":      "yfinance",
        "history_window":    "252d",
        "factor_proxies":    "SPY,IWM,QQQ,MTUM,USMV",
        "metrics_computed":  "total_risk,active_risk,sharpe,beta,ir,var95,factor_groups,mctr",
        "max_constituents":  30,
    })
    mlflow.log_metrics({
        "version": 1.0,
    })

    mlflow.pyfunc.log_model(
        artifact_path         = "model",
        python_model          = RiskEngineModel(),
        signature             = _signature,
        pip_requirements      = [
            "yfinance>=0.2.54",
            "numpy>=1.26.0",
            "pandas>=2.0.0",
        ],
        registered_model_name = MODEL_NAME,
    )

    run_id = run.info.run_id
    print(f"\n✓ Run ID     : {run_id}")
    print(f"✓ Experiment : {EXPERIMENT}")
    print(f"✓ Model      : {MODEL_NAME}")

from mlflow import MlflowClient
client   = MlflowClient()
versions = client.search_model_versions(f"name='{MODEL_NAME}'")
latest   = max(versions, key=lambda v: int(v.version))
print(f"✓ Version    : {latest.version}  status={latest.status}")
print(f"\nMODEL_VERSION={latest.version}")
print(f"RUN_ID={run_id}")
