"""
Risk Engine client — calls the Databricks Model Serving endpoint
`global-risk-cockpit-risk-engine` which hosts the MLflow-registered
RiskEngineModel (yfinance-based real risk computations).

Used exclusively for ETF funds (GLOBAL_CORE_EQ, WORLD_QUALITY,
FINANCIALS_TILT, MULTI_MANAGER) whose constituents are publicly
listed and available via Yahoo Finance.

Private funds (GLOBAL_ALPHA, MACRO_OPP, CREDIT_STRAT) stay on
mock_store since their holdings are not public.
"""
import json
import os
import time
from typing import Optional

import requests

# ── Constants ──────────────────────────────────────────────────────────────────
ENDPOINT_NAME    = "global-risk-cockpit-risk-engine"
ENDPOINT_TIMEOUT = 120          # seconds — cold start from scale-to-zero ~60–90s
CACHE_TTL        = 86_400       # 24h — risk metrics are stable intraday

# ETF funds that use the real engine; others fall back to mock_store
ETF_FUNDS = {"GLOBAL_CORE_EQ", "WORLD_QUALITY", "FINANCIALS_TILT", "MULTI_MANAGER"}

# Benchmark ID → yfinance ticker mapping
_BM_TICKER: dict[str, str] = {
    "MSCI_WORLD":    "EFA",
    "SP500":         "SPY",
    "MSCI_ACWI":     "ACWI",
    "MSCI_EM":       "EEM",
    "NASDAQ100":     "QQQ",
    "RUSSELL2000":   "IWM",
    "BLOOMBERG_AGG": "AGG",
    "FTSE100":       "EWU",
    "EURO_STOXX50":  "EZU",
    "NIKKEI225":     "EWJ",
}

# Representative top-20 holdings per ETF fund (yfinance-compatible tickers).
# Weights are approximate and normalized inside the model.
_ETF_HOLDINGS: dict[str, list[dict]] = {
    "GLOBAL_CORE_EQ": [
        # MSCI World blend (URTH 70% + SPDW 30%) — US + international large-cap
        {"ticker": "AAPL",  "weight": 0.052}, {"ticker": "MSFT",  "weight": 0.047},
        {"ticker": "NVDA",  "weight": 0.038}, {"ticker": "AMZN",  "weight": 0.032},
        {"ticker": "META",  "weight": 0.028}, {"ticker": "GOOGL", "weight": 0.024},
        {"ticker": "TSLA",  "weight": 0.018}, {"ticker": "UNH",   "weight": 0.016},
        {"ticker": "JPM",   "weight": 0.015}, {"ticker": "V",     "weight": 0.014},
        {"ticker": "JNJ",   "weight": 0.013}, {"ticker": "XOM",   "weight": 0.012},
        {"ticker": "PG",    "weight": 0.011}, {"ticker": "LLY",   "weight": 0.011},
        {"ticker": "MA",    "weight": 0.010}, {"ticker": "HD",    "weight": 0.009},
        {"ticker": "AVGO",  "weight": 0.009}, {"ticker": "BAC",   "weight": 0.008},
        {"ticker": "ABBV",  "weight": 0.008}, {"ticker": "COST",  "weight": 0.007},
    ],
    "WORLD_QUALITY": [
        # MSCI World Quality tilt (SWDA-like) — high ROE / low leverage filter
        {"ticker": "AAPL",  "weight": 0.055}, {"ticker": "MSFT",  "weight": 0.051},
        {"ticker": "NVDA",  "weight": 0.041}, {"ticker": "AMZN",  "weight": 0.034},
        {"ticker": "META",  "weight": 0.030}, {"ticker": "GOOGL", "weight": 0.026},
        {"ticker": "LLY",   "weight": 0.020}, {"ticker": "V",     "weight": 0.018},
        {"ticker": "UNH",   "weight": 0.017}, {"ticker": "MA",    "weight": 0.016},
        {"ticker": "AVGO",  "weight": 0.015}, {"ticker": "COST",  "weight": 0.014},
        {"ticker": "TSLA",  "weight": 0.013}, {"ticker": "HD",    "weight": 0.012},
        {"ticker": "ABBV",  "weight": 0.011}, {"ticker": "CRM",   "weight": 0.011},
        {"ticker": "ACN",   "weight": 0.010}, {"ticker": "TMO",   "weight": 0.009},
        {"ticker": "ORCL",  "weight": 0.009}, {"ticker": "ISRG",  "weight": 0.008},
    ],
    "FINANCIALS_TILT": [
        # URTH 80% + VFH 20% — heavy financials sector overweight
        {"ticker": "JPM",   "weight": 0.095}, {"ticker": "BAC",   "weight": 0.068},
        {"ticker": "WFC",   "weight": 0.054}, {"ticker": "GS",    "weight": 0.047},
        {"ticker": "MS",    "weight": 0.041}, {"ticker": "C",     "weight": 0.038},
        {"ticker": "BLK",   "weight": 0.033}, {"ticker": "SCHW",  "weight": 0.029},
        {"ticker": "AXP",   "weight": 0.026}, {"ticker": "USB",   "weight": 0.021},
        {"ticker": "PNC",   "weight": 0.019}, {"ticker": "COF",   "weight": 0.017},
        {"ticker": "SPGI",  "weight": 0.016}, {"ticker": "MCO",   "weight": 0.015},
        {"ticker": "ICE",   "weight": 0.014}, {"ticker": "CME",   "weight": 0.013},
        {"ticker": "AAPL",  "weight": 0.024}, {"ticker": "MSFT",  "weight": 0.022},
        {"ticker": "NVDA",  "weight": 0.018}, {"ticker": "XOM",   "weight": 0.012},
    ],
    "MULTI_MANAGER": [
        # Vanguard 13F equity + ETF proxies for fixed income, commodities, alternatives
        {"ticker": "AAPL",  "weight": 0.028}, {"ticker": "MSFT",  "weight": 0.025},
        {"ticker": "AMZN",  "weight": 0.022}, {"ticker": "NVDA",  "weight": 0.020},
        {"ticker": "GOOGL", "weight": 0.018}, {"ticker": "META",  "weight": 0.015},
        {"ticker": "JPM",   "weight": 0.016}, {"ticker": "UNH",   "weight": 0.014},
        {"ticker": "XOM",   "weight": 0.013}, {"ticker": "BRK-B", "weight": 0.018},
        {"ticker": "AGG",   "weight": 0.080}, {"ticker": "TLT",   "weight": 0.060},
        {"ticker": "HYG",   "weight": 0.040}, {"ticker": "TIP",   "weight": 0.030},
        {"ticker": "GLD",   "weight": 0.025}, {"ticker": "USO",   "weight": 0.012},
        {"ticker": "EFA",   "weight": 0.020}, {"ticker": "EEM",   "weight": 0.015},
        {"ticker": "VNQ",   "weight": 0.012}, {"ticker": "SPY",   "weight": 0.025},
    ],
}

# ── Module-level cache ─────────────────────────────────────────────────────────
_cache: dict    = {}
_cache_ts: dict = {}


# ── Auth helpers (same pattern as monte_carlo.py) ──────────────────────────────
def _get_token() -> str:
    try:
        from server import db as _db
        return _db._get_token()
    except Exception:
        pass
    return os.environ.get("DATABRICKS_TOKEN", "")


def _get_host() -> str:
    host = os.environ.get("DATABRICKS_HOST", "")
    if not host.startswith("http"):
        host = "https://" + host
    return host


# ── Endpoint call ──────────────────────────────────────────────────────────────
def compute(fund_id: str, benchmark_id: str) -> Optional[dict]:
    """
    Call the Risk Engine serving endpoint for an ETF fund.

    Returns a dict matching mock_store.get_factor_risk() format on success,
    or None if the endpoint is unavailable (caller should fall back to mock).
    Results are cached for 24h since risk metrics are stable intraday.
    """
    cache_key = f"{fund_id}:{benchmark_id}"
    now       = time.time()
    if cache_key in _cache and now - _cache_ts.get(cache_key, 0) < CACHE_TTL:
        return _cache[cache_key]

    holdings     = _ETF_HOLDINGS.get(fund_id)
    bm_ticker    = _BM_TICKER.get(benchmark_id, "SPY")
    if not holdings:
        return None

    host    = _get_host()
    token   = _get_token()
    url     = f"{host}/serving-endpoints/{ENDPOINT_NAME}/invocations"
    payload = {
        "dataframe_records": [{
            "fund_id":          fund_id,
            "holdings_json":    json.dumps(holdings),
            "benchmark_ticker": bm_ticker,
            "lookback_days":    252,
        }]
    }

    try:
        t0   = time.time()
        resp = requests.post(
            url,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json=payload,
            timeout=ENDPOINT_TIMEOUT,
        )
        latency_ms = int((time.time() - t0) * 1000)

        if resp.status_code != 200:
            print(f"[risk_client] endpoint {resp.status_code}: {resp.text[:300]}")
            return None

        body = resp.json()
        predictions = body.get("predictions", [])
        if not predictions:
            return None

        result_json = predictions[0].get("result_json", "")
        result = json.loads(result_json)

        if not result.get("computed"):
            print(f"[risk_client] model returned error: {result.get('error')}")
            return None

        result["_source"]     = "mlflow_endpoint"
        result["_endpoint"]   = ENDPOINT_NAME
        result["_latency_ms"] = latency_ms

        _cache[cache_key]    = result
        _cache_ts[cache_key] = now
        return result

    except requests.exceptions.Timeout:
        print(f"[risk_client] endpoint timed out after {ENDPOINT_TIMEOUT}s")
        return None
    except Exception as e:
        print(f"[risk_client] call failed: {e}")
        return None
