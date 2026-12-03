from fastapi import APIRouter, Query, Request
import server.db as _db
from server import mock_store
from server import risk_client

router = APIRouter()


@router.get("/api/embed-token")
async def embed_token(request: Request):
    """Return the user's Databricks OAuth token from the App proxy header."""
    token = request.headers.get("x-forwarded-access-token", "")
    return {"token": token}


@router.get("/api/me")
async def get_me(request: Request):
    """Return authenticated user info from Databricks Apps proxy headers."""
    email = (
        request.headers.get("x-forwarded-email")
        or request.headers.get("x-forwarded-preferred-username")
        or request.headers.get("x-forwarded-user")
        or ""
    )
    # Derive display name from email: suresh.sethuramaswamy@databricks.com → "Suresh Sethuramaswamy"
    display_name = ""
    if email:
        local = email.split("@")[0]
        parts = local.replace("_", ".").replace("-", ".").split(".")
        display_name = " ".join(p.capitalize() for p in parts if p)
    return {"email": email, "display_name": display_name or email or "User"}

# Available benchmarks — tagged by asset class for fund-aware filtering
BENCHMARKS = [
    # Equity
    {"id": "MSCI_WORLD",            "label": "MSCI World",                              "asset_class": "equity"},
    {"id": "SP500",                 "label": "S&P 500",                                 "asset_class": "equity"},
    {"id": "MSCI_ACWI",             "label": "MSCI ACWI",                               "asset_class": "equity"},
    {"id": "MSCI_EM",               "label": "MSCI EM",                                 "asset_class": "equity"},
    {"id": "NASDAQ100",             "label": "NASDAQ 100",                              "asset_class": "equity"},
    {"id": "RUSSELL2000",           "label": "Russell 2000",                            "asset_class": "equity"},
    {"id": "FTSE100",               "label": "FTSE 100",                                "asset_class": "equity"},
    {"id": "EURO_STOXX50",          "label": "Euro Stoxx 50",                           "asset_class": "equity"},
    {"id": "NIKKEI225",             "label": "Nikkei 225",                              "asset_class": "equity"},
    # Fixed income — rates / sovereign
    {"id": "BBG_GLOBAL_TREASURIES", "label": "Bloomberg Global Aggregate Treasuries",   "asset_class": "fi-rates"},
    {"id": "BLOOMBERG_AGG",         "label": "Bloomberg US Aggregate",                  "asset_class": "fi-rates"},
    {"id": "BBG_GLOBAL_AGG",        "label": "Bloomberg Global Aggregate",              "asset_class": "fi-rates"},
    {"id": "ICE_UST",               "label": "ICE BofA US Treasury",                    "asset_class": "fi-rates"},
    # Fixed income — credit / EM
    {"id": "JPM_EMBI",              "label": "JPM EMBI Global Diversified",             "asset_class": "fi-credit"},
    {"id": "JPM_CEMBI",             "label": "JPM CEMBI Broad Diversified",             "asset_class": "fi-credit"},
    {"id": "BBG_GLOBAL_HY",         "label": "Bloomberg Global HY",                     "asset_class": "fi-credit"},
]

# Per-fund asset-class tag — drives the dropdown filter
_FUND_ASSET_CLASS: dict[str, str] = {
    "GLOBAL_ALPHA":      "equity",
    "MACRO_OPP":         "multi",
    "CREDIT_STRAT":      "fi-credit",
    "GLOBAL_CORE_EQ":    "equity",
    "WORLD_QUALITY":     "equity",
    "FINANCIALS_TILT":   "equity",
    "MULTI_MANAGER":     "multi",
    "US_CORE_AGG":       "fi-rates",
    "GLOBAL_CREDIT_OPP": "fi-credit",
    "SCOTIA_GBM_RATES":  "fi-rates",
    "SCOTIA_GBM_LATAM":  "fi-credit",
}

# Per-fund natural default benchmark — what shows up before the user picks one
_DEFAULT_BY_FUND: dict[str, str] = {
    "GLOBAL_ALPHA":      "MSCI_WORLD",
    "MACRO_OPP":         "MSCI_ACWI",
    "CREDIT_STRAT":      "BBG_GLOBAL_HY",
    "GLOBAL_CORE_EQ":    "MSCI_WORLD",
    "WORLD_QUALITY":     "MSCI_WORLD",
    "FINANCIALS_TILT":   "MSCI_WORLD",
    "MULTI_MANAGER":     "MSCI_ACWI",
    "US_CORE_AGG":       "BLOOMBERG_AGG",
    "GLOBAL_CREDIT_OPP": "BBG_GLOBAL_HY",
    "SCOTIA_GBM_RATES":  "BBG_GLOBAL_TREASURIES",
    "SCOTIA_GBM_LATAM":  "JPM_EMBI",
}


def _benchmarks_for_fund(fund_id: str | None) -> list[dict]:
    """Filter the benchmark list to the asset classes appropriate for the fund."""
    if not fund_id:
        return BENCHMARKS
    klass = _FUND_ASSET_CLASS.get(fund_id, "equity")
    if klass == "equity":
        keep = {"equity"}
    elif klass == "fi-rates":
        keep = {"fi-rates", "fi-credit"}        # rates books also reference credit
    elif klass == "fi-credit":
        keep = {"fi-credit", "fi-rates"}        # credit books often hedge with rates
    else:  # multi-asset / unknown → show all
        keep = {"equity", "fi-rates", "fi-credit"}
    return [b for b in BENCHMARKS if b["asset_class"] in keep]

# Per-benchmark overrides: active_risk (TE), info_ratio, beta
# These are the metrics that change when you measure against a different index.
# total_risk and sharpe are portfolio properties, independent of benchmark.
_BENCHMARK_METRICS: dict[str, dict[str, dict]] = {
    "GLOBAL_ALPHA": {
        "MSCI_WORLD":    {"active_risk": 5.84, "info_ratio": 0.78, "beta": 1.08},
        "SP500":         {"active_risk": 4.21, "info_ratio": 0.92, "beta": 1.12},
        "MSCI_ACWI":     {"active_risk": 5.12, "info_ratio": 0.71, "beta": 1.05},
        "MSCI_EM":       {"active_risk": 11.24,"info_ratio": 0.31, "beta": 0.62},
        "NASDAQ100":     {"active_risk": 7.83, "info_ratio": 0.45, "beta": 0.87},
        "RUSSELL2000":   {"active_risk": 9.47, "info_ratio": 0.55, "beta": 0.94},
        "BLOOMBERG_AGG": {"active_risk": 18.32,"info_ratio": 0.19, "beta": 0.23},
        "FTSE100":       {"active_risk": 8.15, "info_ratio": 0.48, "beta": 1.04},
        "EURO_STOXX50":  {"active_risk": 7.42, "info_ratio": 0.52, "beta": 0.98},
        "NIKKEI225":     {"active_risk": 10.31,"info_ratio": 0.37, "beta": 0.81},
    },
    "MACRO_OPP": {
        "MSCI_WORLD":    {"active_risk": 9.12, "info_ratio": 0.42, "beta": 0.72},
        "SP500":         {"active_risk": 8.34, "info_ratio": 0.51, "beta": 0.74},
        "MSCI_ACWI":     {"active_risk": 8.74, "info_ratio": 0.45, "beta": 0.70},
        "MSCI_EM":       {"active_risk": 14.87,"info_ratio": 0.22, "beta": 0.48},
        "NASDAQ100":     {"active_risk": 13.42,"info_ratio": 0.18, "beta": 0.61},
        "RUSSELL2000":   {"active_risk": 12.18,"info_ratio": 0.27, "beta": 0.58},
        "BLOOMBERG_AGG": {"active_risk": 10.42,"info_ratio": 0.35, "beta": 0.41},
        "FTSE100":       {"active_risk": 11.03,"info_ratio": 0.31, "beta": 0.68},
        "EURO_STOXX50":  {"active_risk": 10.54,"info_ratio": 0.38, "beta": 0.71},
        "NIKKEI225":     {"active_risk": 13.21,"info_ratio": 0.24, "beta": 0.55},
    },
    "CREDIT_STRAT": {
        "MSCI_WORLD":    {"active_risk": 15.43,"info_ratio": 0.21, "beta": 0.41},
        "SP500":         {"active_risk": 16.21,"info_ratio": 0.18, "beta": 0.38},
        "MSCI_ACWI":     {"active_risk": 14.87,"info_ratio": 0.23, "beta": 0.43},
        "MSCI_EM":       {"active_risk": 18.32,"info_ratio": 0.15, "beta": 0.31},
        "NASDAQ100":     {"active_risk": 19.54,"info_ratio": 0.12, "beta": 0.29},
        "RUSSELL2000":   {"active_risk": 17.43,"info_ratio": 0.17, "beta": 0.35},
        "BLOOMBERG_AGG": {"active_risk": 4.13, "info_ratio": 1.02, "beta": 0.54},
        "FTSE100":       {"active_risk": 15.87,"info_ratio": 0.20, "beta": 0.42},
        "EURO_STOXX50":  {"active_risk": 15.21,"info_ratio": 0.22, "beta": 0.44},
        "NIKKEI225":     {"active_risk": 17.89,"info_ratio": 0.16, "beta": 0.33},
    },
    # ETF funds: active risk is naturally low vs their index, rises vs unrelated benchmarks
    "GLOBAL_CORE_EQ": {
        "MSCI_WORLD":    {"active_risk": 0.82, "info_ratio": 0.31, "beta": 1.00},
        "SP500":         {"active_risk": 6.24, "info_ratio": 0.24, "beta": 0.88},
        "MSCI_ACWI":     {"active_risk": 2.14, "info_ratio": 0.28, "beta": 0.97},
        "MSCI_EM":       {"active_risk": 12.87,"info_ratio": 0.08, "beta": 0.54},
        "NASDAQ100":     {"active_risk": 8.43, "info_ratio": 0.14, "beta": 0.79},
        "RUSSELL2000":   {"active_risk": 10.21,"info_ratio": 0.11, "beta": 0.83},
        "BLOOMBERG_AGG": {"active_risk": 19.87,"info_ratio": 0.06, "beta": 0.18},
        "FTSE100":       {"active_risk": 5.43, "info_ratio": 0.19, "beta": 1.04},
        "EURO_STOXX50":  {"active_risk": 6.87, "info_ratio": 0.16, "beta": 0.94},
        "NIKKEI225":     {"active_risk": 9.32, "info_ratio": 0.12, "beta": 0.87},
    },
    "WORLD_QUALITY": {
        "MSCI_WORLD":    {"active_risk": 0.31, "info_ratio": 0.12, "beta": 0.99},
        "SP500":         {"active_risk": 6.54, "info_ratio": 0.18, "beta": 0.85},
        "MSCI_ACWI":     {"active_risk": 1.87, "info_ratio": 0.22, "beta": 0.96},
        "MSCI_EM":       {"active_risk": 13.21,"info_ratio": 0.06, "beta": 0.52},
        "NASDAQ100":     {"active_risk": 8.87, "info_ratio": 0.11, "beta": 0.76},
        "RUSSELL2000":   {"active_risk": 10.54,"info_ratio": 0.09, "beta": 0.80},
        "BLOOMBERG_AGG": {"active_risk": 20.32,"info_ratio": 0.05, "beta": 0.17},
        "FTSE100":       {"active_risk": 5.21, "info_ratio": 0.16, "beta": 1.02},
        "EURO_STOXX50":  {"active_risk": 6.43, "info_ratio": 0.14, "beta": 0.91},
        "NIKKEI225":     {"active_risk": 9.87, "info_ratio": 0.10, "beta": 0.84},
    },
    "FINANCIALS_TILT": {
        "MSCI_WORLD":    {"active_risk": 3.21, "info_ratio": 0.71, "beta": 1.08},
        "SP500":         {"active_risk": 4.87, "info_ratio": 0.61, "beta": 1.02},
        "MSCI_ACWI":     {"active_risk": 3.94, "info_ratio": 0.65, "beta": 1.05},
        "MSCI_EM":       {"active_risk": 13.87,"info_ratio": 0.18, "beta": 0.61},
        "NASDAQ100":     {"active_risk": 9.43, "info_ratio": 0.31, "beta": 0.84},
        "RUSSELL2000":   {"active_risk": 10.87,"info_ratio": 0.28, "beta": 0.91},
        "BLOOMBERG_AGG": {"active_risk": 21.43,"info_ratio": 0.09, "beta": 0.22},
        "FTSE100":       {"active_risk": 6.54, "info_ratio": 0.48, "beta": 1.11},
        "EURO_STOXX50":  {"active_risk": 7.21, "info_ratio": 0.42, "beta": 1.03},
        "NIKKEI225":     {"active_risk": 10.43,"info_ratio": 0.24, "beta": 0.88},
    },
    "MULTI_MANAGER": {
        "MSCI_WORLD":    {"active_risk": 4.54, "info_ratio": 0.52, "beta": 0.78},
        "SP500":         {"active_risk": 5.21, "info_ratio": 0.44, "beta": 0.74},
        "MSCI_ACWI":     {"active_risk": 3.87, "info_ratio": 0.61, "beta": 0.76},
        "MSCI_EM":       {"active_risk": 9.87, "info_ratio": 0.28, "beta": 0.52},
        "NASDAQ100":     {"active_risk": 8.43, "info_ratio": 0.32, "beta": 0.63},
        "RUSSELL2000":   {"active_risk": 9.21, "info_ratio": 0.29, "beta": 0.68},
        "BLOOMBERG_AGG": {"active_risk": 9.21, "info_ratio": 0.31, "beta": 0.45},
        "FTSE100":       {"active_risk": 6.87, "info_ratio": 0.38, "beta": 0.72},
        "EURO_STOXX50":  {"active_risk": 7.43, "info_ratio": 0.35, "beta": 0.69},
        "NIKKEI225":     {"active_risk": 8.87, "info_ratio": 0.27, "beta": 0.58},
    },
    # Fixed Income — closest benchmark is Bloomberg Agg (tracking error near zero);
    # against equity indices these funds show large active risk / near-zero beta.
    "US_CORE_AGG": {
        "MSCI_WORLD":    {"active_risk": 19.84, "info_ratio": 0.08, "beta": 0.14},
        "SP500":         {"active_risk": 20.12, "info_ratio": 0.07, "beta": 0.12},
        "MSCI_ACWI":     {"active_risk": 19.42, "info_ratio": 0.09, "beta": 0.15},
        "MSCI_EM":       {"active_risk": 21.03, "info_ratio": 0.05, "beta": 0.08},
        "NASDAQ100":     {"active_risk": 22.54, "info_ratio": 0.04, "beta": 0.09},
        "RUSSELL2000":   {"active_risk": 21.87, "info_ratio": 0.05, "beta": 0.11},
        "BLOOMBERG_AGG": {"active_risk":  1.34, "info_ratio": 0.38, "beta": 0.98},
        "FTSE100":       {"active_risk": 19.73, "info_ratio": 0.07, "beta": 0.13},
        "EURO_STOXX50":  {"active_risk": 20.12, "info_ratio": 0.06, "beta": 0.12},
        "NIKKEI225":     {"active_risk": 20.84, "info_ratio": 0.05, "beta": 0.10},
    },
    "GLOBAL_CREDIT_OPP": {
        "MSCI_WORLD":    {"active_risk": 14.52, "info_ratio": 0.18, "beta": 0.32},
        "SP500":         {"active_risk": 15.21, "info_ratio": 0.16, "beta": 0.29},
        "MSCI_ACWI":     {"active_risk": 14.12, "info_ratio": 0.19, "beta": 0.33},
        "MSCI_EM":       {"active_risk": 11.84, "info_ratio": 0.26, "beta": 0.42},
        "NASDAQ100":     {"active_risk": 17.42, "info_ratio": 0.11, "beta": 0.21},
        "RUSSELL2000":   {"active_risk": 13.74, "info_ratio": 0.21, "beta": 0.38},
        "BLOOMBERG_AGG": {"active_risk":  5.82, "info_ratio": 0.48, "beta": 0.54},
        "FTSE100":       {"active_risk": 13.92, "info_ratio": 0.20, "beta": 0.35},
        "EURO_STOXX50":  {"active_risk": 14.32, "info_ratio": 0.18, "beta": 0.31},
        "NIKKEI225":     {"active_risk": 15.63, "info_ratio": 0.14, "beta": 0.24},
        "BBG_GLOBAL_HY":  {"active_risk":  2.84, "info_ratio": 0.74, "beta": 0.96},
        "JPM_EMBI":       {"active_risk":  4.21, "info_ratio": 0.51, "beta": 0.78},
        "JPM_CEMBI":      {"active_risk":  3.92, "info_ratio": 0.58, "beta": 0.82},
        "BBG_GLOBAL_AGG": {"active_risk":  6.84, "info_ratio": 0.31, "beta": 0.41},
    },
    "SCOTIA_GBM_RATES": {
        "BBG_GLOBAL_TREASURIES": {"active_risk": 1.92, "info_ratio": 0.71, "beta": 1.04},
        "BBG_GLOBAL_AGG":        {"active_risk": 2.10, "info_ratio": 0.62, "beta": 0.96},
        "BLOOMBERG_AGG":         {"active_risk": 2.40, "info_ratio": 0.55, "beta": 0.98},
        "ICE_UST":               {"active_risk": 1.75, "info_ratio": 0.78, "beta": 1.05},
        "JPM_EMBI":              {"active_risk": 8.20, "info_ratio": 0.18, "beta": 0.42},
        "JPM_CEMBI":             {"active_risk": 8.70, "info_ratio": 0.15, "beta": 0.38},
        "BBG_GLOBAL_HY":         {"active_risk": 9.40, "info_ratio": 0.12, "beta": 0.31},
    },
    "SCOTIA_GBM_LATAM": {
        "JPM_EMBI":              {"active_risk": 3.18, "info_ratio": 0.92, "beta": 0.97},
        "JPM_CEMBI":             {"active_risk": 3.40, "info_ratio": 0.85, "beta": 0.94},
        "BBG_GLOBAL_HY":         {"active_risk": 4.20, "info_ratio": 0.71, "beta": 0.82},
        "BBG_GLOBAL_TREASURIES": {"active_risk": 7.50, "info_ratio": 0.21, "beta": 0.32},
        "BBG_GLOBAL_AGG":        {"active_risk": 7.10, "info_ratio": 0.24, "beta": 0.36},
        "BLOOMBERG_AGG":         {"active_risk": 7.40, "info_ratio": 0.23, "beta": 0.34},
        "ICE_UST":               {"active_risk": 7.85, "info_ratio": 0.19, "beta": 0.28},
    },
}

_DEFAULT_BENCHMARK_ID = "MSCI_WORLD"


@router.get("/api/analytics/benchmarks")
def get_benchmarks(fund_id: str | None = Query(None)):
    """Return benchmarks for the user's selected fund.

    If fund_id is provided, the list is filtered to the asset classes that make
    sense for that book (e.g. an FI rates book gets fi-rates + fi-credit, not
    equity indices). The response also includes `default_id` — the natural
    benchmark for the fund — so the frontend can initialize correctly without
    showing "MSCI World" against a Scotia rates book.
    """
    items = _benchmarks_for_fund(fund_id)
    default_id = _DEFAULT_BY_FUND.get(fund_id or "", _DEFAULT_BENCHMARK_ID)
    # Make sure the default is in the filtered list; otherwise fall back to the first item
    if not any(b["id"] == default_id for b in items):
        default_id = items[0]["id"] if items else _DEFAULT_BENCHMARK_ID
    return {"benchmarks": items, "default_id": default_id}


@router.get("/api/analytics/factor-risk")
def get_factor_risk(fund_id: str = Query(...), benchmark: str | None = Query(None)):
    # Fund-aware default if the caller didn't pick one
    benchmark = benchmark or _DEFAULT_BY_FUND.get(fund_id, _DEFAULT_BENCHMARK_ID)
    bm_label = next((b["label"] for b in BENCHMARKS if b["id"] == benchmark), "MSCI World")

    # ETF funds: attempt real computation via the MLflow Risk Engine endpoint.
    # The endpoint returns metrics already in mock_store format; we only overlay
    # the benchmark label and add the model provenance fields.
    if fund_id in risk_client.ETF_FUNDS:
        live = risk_client.compute(fund_id, benchmark)
        if live:
            return {
                **live,
                "fund_id":      fund_id,
                "benchmark":    bm_label,
                "benchmark_id": benchmark,
            }
        # Endpoint unavailable (cold-start timeout, not yet deployed, etc.)
        # Fall through to mock_store so the page still loads.
        print(f"[analytics] risk_client unavailable for {fund_id}, falling back to mock")

    # Private funds (and ETF fallback): mock_store with benchmark overrides
    base = mock_store.get_factor_risk(fund_id)
    if not base:
        return base

    fund_overrides = _BENCHMARK_METRICS.get(fund_id, {})
    overrides = fund_overrides.get(benchmark, fund_overrides.get(_DEFAULT_BENCHMARK_ID, {}))

    return {
        **base,
        "benchmark":    bm_label,
        "benchmark_id": benchmark,
        "active_risk":  overrides.get("active_risk", base.get("active_risk", 0)),
        "info_ratio":   overrides.get("info_ratio",  base.get("info_ratio",  0)),
        "beta":         overrides.get("beta",         base.get("beta",        1)),
    }


# Benchmark index returns by period — same for all funds (these are market returns, not portfolio)
_INDEX_RETURNS: dict[str, dict[str, float]] = {
    "MSCI_WORLD":    {"MTD": 1.89, "QTD": 5.29, "YTD": 13.99},
    "SP500":         {"MTD": 2.21, "QTD": 6.19, "YTD": 16.35},
    "MSCI_ACWI":     {"MTD": 1.74, "QTD": 4.87, "YTD": 12.88},
    "MSCI_EM":       {"MTD": 0.98, "QTD": 2.74, "YTD":  7.25},
    "NASDAQ100":     {"MTD": 2.87, "QTD": 8.04, "YTD": 21.24},
    "RUSSELL2000":   {"MTD": 1.43, "QTD": 4.00, "YTD": 10.58},
    "BLOOMBERG_AGG": {"MTD": 0.41, "QTD": 1.15, "YTD":  3.03},
    "FTSE100":       {"MTD": 1.62, "QTD": 4.54, "YTD": 11.99},
    "EURO_STOXX50":  {"MTD": 1.98, "QTD": 5.54, "YTD": 14.65},
    "NIKKEI225":     {"MTD": 1.21, "QTD": 3.39, "YTD":  8.95},
    # Fixed income — rates / sovereign
    "BBG_GLOBAL_TREASURIES": {"MTD": 0.34, "QTD": 0.92, "YTD":  2.18},
    "BBG_GLOBAL_AGG":        {"MTD": 0.42, "QTD": 1.21, "YTD":  3.05},
    "ICE_UST":               {"MTD": 0.31, "QTD": 0.84, "YTD":  2.04},
    # Fixed income — credit / EM
    "JPM_EMBI":              {"MTD": 0.78, "QTD": 2.41, "YTD":  6.42},
    "JPM_CEMBI":             {"MTD": 0.84, "QTD": 2.58, "YTD":  6.91},
    "BBG_GLOBAL_HY":         {"MTD": 0.92, "QTD": 2.74, "YTD":  7.45},
}

# Benchmark returns by fund / benchmark / period (MTD base, QTD ~2.8x, YTD ~7.4x)
_BM_RETURNS: dict[str, dict[str, dict[str, float]]] = {
    fund_id: _INDEX_RETURNS
    for fund_id in [
        "GLOBAL_ALPHA", "MACRO_OPP", "CREDIT_STRAT",
        "GLOBAL_CORE_EQ", "WORLD_QUALITY", "FINANCIALS_TILT", "MULTI_MANAGER",
        "US_CORE_AGG", "GLOBAL_CREDIT_OPP",
        "SCOTIA_GBM_RATES", "SCOTIA_GBM_LATAM",
    ]
}


@router.get("/api/analytics/attribution")
def get_attribution(
    fund_id: str = Query(...),
    period: str = Query("MTD"),
    benchmark: str | None = Query(None),
):
    benchmark = benchmark or _DEFAULT_BY_FUND.get(fund_id, _DEFAULT_BENCHMARK_ID)
    base = mock_store.get_attribution(fund_id, period)
    if not base:
        return base

    bm_label = next((b["label"] for b in BENCHMARKS if b["id"] == benchmark), "MSCI World")
    bm_returns = _INDEX_RETURNS.get(benchmark, _INDEX_RETURNS[_DEFAULT_BENCHMARK_ID])
    bm_return = bm_returns.get(period, base.get("benchmark_return", 0))
    active_return = base["portfolio_return"] - bm_return

    return {
        **base,
        "benchmark": bm_label,
        "benchmark_id": benchmark,
        "benchmark_return": round(bm_return, 4),
        "active_return": round(active_return, 4),
    }
