"""In-memory mock data store — used when Lakebase is unavailable (mock mode)."""
from collections import defaultdict
from server.data.mock_generator import generate_all

# Generate once at import time (seed=42, deterministic)
_d = generate_all()

_pnl = {s["fund_id"]: s for s in _d["fund_summaries"]}
_pnl_list = _d["fund_summaries"]
_positions = _d["positions"]
_limits = _d["risk_limits"]
_breaches = _d["breaches"]
_var_history = sorted(_d["var_history"], key=lambda x: x["calc_date"])
_news = sorted(_d["news_sentiment"], key=lambda x: x["published_at"], reverse=True)

# Assign sequential ids for alert acknowledgement
for i, b in enumerate(_breaches, start=1):
    b["id"] = i


# ── Portfolio ────────────────────────────────────────────────────────────────

def get_portfolio_summary(fund_id=None):
    if fund_id:
        return [_pnl[fund_id]] if fund_id in _pnl else []
    return _pnl_list


def get_funds():
    return [{"fund_id": s["fund_id"], "fund_name": s["fund_name"]} for s in _pnl_list]


def get_positions(fund_id=None, asset_class=None, sector=None,
                  sort_by="market_value", sort_dir="desc"):
    rows = list(_positions)
    if fund_id:
        rows = [p for p in rows if p["fund_id"] == fund_id]
    if asset_class:
        rows = [p for p in rows if p["asset_class"] == asset_class]
    if sector:
        rows = [p for p in rows if p["sector"] == sector]
    allowed = {"market_value", "daily_pnl", "weight_pct", "ticker", "unrealized_pnl", "var_contribution"}
    key = sort_by if sort_by in allowed else "market_value"
    reverse = sort_dir.lower() != "asc"
    return sorted(rows, key=lambda p: (p.get(key) or 0), reverse=reverse)


def get_asset_breakdown(fund_id=None):
    rows = _positions if not fund_id else [p for p in _positions if p["fund_id"] == fund_id]
    agg = defaultdict(lambda: {"count": 0, "total_value": 0.0, "total_pnl": 0.0})
    for p in rows:
        cls = p["asset_class"]
        agg[cls]["asset_class"] = cls
        agg[cls]["count"] += 1
        agg[cls]["total_value"] += p["market_value"]
        agg[cls]["total_pnl"] += p["daily_pnl"]
    return sorted(agg.values(), key=lambda x: x["total_value"], reverse=True)


# ── Risk ─────────────────────────────────────────────────────────────────────

def get_var(fund_id):
    fund = _pnl.get(fund_id, {})
    rows = [p for p in _positions if p["fund_id"] == fund_id]
    agg = defaultdict(lambda: {"var_contribution": 0.0, "total_exposure": 0.0})
    for p in rows:
        cls = p["asset_class"]
        agg[cls]["asset_class"] = cls
        agg[cls]["var_contribution"] += p.get("var_contribution", 0)
        agg[cls]["total_exposure"] += p["market_value"]
    return {
        "fund_id": fund_id,
        "var_95_1d": fund.get("var_95_1d", 0),
        "var_99_1d": fund.get("var_99_1d", 0),
        "total_nav": fund.get("total_nav", 0),
        "breakdown": sorted(agg.values(), key=lambda x: x["var_contribution"], reverse=True),
    }


def get_var_history(fund_id, days=90):
    rows = [v for v in _var_history if v["fund_id"] == fund_id]
    rows = rows[-days:]
    return [
        {
            "calc_date": str(v["calc_date"]),
            "var_95_1d": v["var_95_1d"],
            "var_99_1d": v["var_99_1d"],
            "cvar_95": v["cvar_95"],
            "portfolio_value": v["portfolio_value"],
        }
        for v in rows
    ]


def get_risk_limits(fund_id):
    rows = [l for l in _limits if l["fund_id"] == fund_id]
    return sorted(rows, key=lambda x: x["utilization_pct"], reverse=True)


# ── Alerts ───────────────────────────────────────────────────────────────────

def get_alerts(fund_id=None, severity=None, acknowledged=None):
    rows = list(_breaches)
    if fund_id:
        rows = [b for b in rows if b["fund_id"] == fund_id]
    if severity:
        rows = [b for b in rows if b["severity"] == severity]
    if acknowledged is not None:
        rows = [b for b in rows if b["acknowledged"] == acknowledged]
    return sorted(rows, key=lambda x: x["breach_ts"], reverse=True)


def get_alerts_summary(fund_id=None):
    rows = _breaches if not fund_id else [b for b in _breaches if b["fund_id"] == fund_id]
    return {
        "total": len(rows),
        "active": sum(1 for b in rows if not b["acknowledged"]),
        "critical": sum(1 for b in rows if b["severity"] == "Critical" and not b["acknowledged"]),
        "warning": sum(1 for b in rows if b["severity"] == "Warning" and not b["acknowledged"]),
    }


def acknowledge_alert(alert_id, acknowledged_by="System"):
    from datetime import datetime, timezone
    for b in _breaches:
        if b.get("id") == alert_id:
            b["acknowledged"] = True
            b["acknowledged_by"] = acknowledged_by
            b["acknowledged_at"] = datetime.now(timezone.utc)
            return True
    return False


# ── Stress ───────────────────────────────────────────────────────────────────

def get_positions_for_stress(fund_id):
    return [p for p in _positions if p["fund_id"] == fund_id]


def get_fund_nav(fund_id):
    return _pnl.get(fund_id, {}).get("total_nav", 0)


# ── News ─────────────────────────────────────────────────────────────────────

def get_news(category=None, sentiment=None, limit=30):
    rows = list(_news)
    if category:
        rows = [n for n in rows if n.get("category") == category]
    if sentiment:
        rows = [n for n in rows if n.get("sentiment_label") == sentiment]
    return rows[:limit]


def get_sentiment_summary():
    from collections import Counter
    from statistics import mean
    sentiments = Counter(n["sentiment_label"] for n in _news)
    categories = Counter(n.get("category", "Other") for n in _news)
    by_sentiment = [
        {
            "sentiment_label": label,
            "count": count,
            "avg_score": round(mean(n["sentiment_score"] for n in _news if n["sentiment_label"] == label), 3),
        }
        for label, count in sentiments.most_common()
    ]
    by_category = [
        {
            "category": cat,
            "count": count,
            "avg_score": round(mean(
                n["sentiment_score"] for n in _news if n.get("category", "Other") == cat
            ), 3),
        }
        for cat, count in categories.most_common()
    ]
    return {"by_sentiment": by_sentiment, "by_category": by_category}


# ── Analytics ─────────────────────────────────────────────────────────────────

def get_factor_risk(fund_id: str) -> dict:
    DATA = {
        "GLOBAL_ALPHA": {
            "fund_id": "GLOBAL_ALPHA",
            "benchmark": "MSCI World",
            "as_of": "2026-04-14",
            "total_risk": 14.32,
            "active_risk": 5.84,
            "sharpe": 1.23,
            "info_ratio": 0.78,
            "beta": 1.08,
            "factor_groups": [
                {"group": "Market",   "risk": 10.21, "contribution_pct": 48.2, "active_risk": 2.14, "systematic": True},
                {"group": "Style",    "risk": 4.32,  "contribution_pct": 20.4, "active_risk": 1.87, "systematic": True},
                {"group": "Sector",   "risk": 2.18,  "contribution_pct": 10.3, "active_risk": 0.92, "systematic": True},
                {"group": "Country",  "risk": 1.43,  "contribution_pct": 6.8,  "active_risk": 0.54, "systematic": True},
                {"group": "Currency", "risk": 0.97,  "contribution_pct": 4.6,  "active_risk": 0.43, "systematic": True},
                {"group": "Specific", "risk": 9.87,  "contribution_pct": 9.7,  "active_risk": 3.21, "systematic": False},
            ],
            "style_exposures": [
                {"factor": "Market Beta",  "portfolio": 1.08,  "benchmark": 1.00,  "active":  0.08},
                {"factor": "Value",        "portfolio": -0.21, "benchmark":  0.07, "active": -0.28},
                {"factor": "Momentum",     "portfolio":  0.43, "benchmark":  0.12, "active":  0.31},
                {"factor": "Size",         "portfolio":  0.15, "benchmark":  0.17, "active": -0.02},
                {"factor": "Quality",      "portfolio":  0.38, "benchmark":  0.19, "active":  0.19},
                {"factor": "Low Volatility","portfolio": -0.12, "benchmark":  0.17, "active": -0.29},
                {"factor": "Growth",       "portfolio":  0.31, "benchmark":  0.17, "active":  0.14},
            ],
            "mctr": [
                {"ticker": "AAPL", "asset_class": "Equity", "mctr": 0.42, "risk_contribution": 3.21},
                {"ticker": "MSFT", "asset_class": "Equity", "mctr": 0.38, "risk_contribution": 2.87},
                {"ticker": "NVDA", "asset_class": "Equity", "mctr": 0.51, "risk_contribution": 2.14},
                {"ticker": "GOOGL","asset_class": "Equity", "mctr": 0.29, "risk_contribution": 1.98},
                {"ticker": "META", "asset_class": "Equity", "mctr": 0.33, "risk_contribution": 1.76},
                {"ticker": "EUR/USD","asset_class": "FX",   "mctr": 0.18, "risk_contribution": 0.87},
                {"ticker": "TSLA", "asset_class": "Equity", "mctr": 0.62, "risk_contribution": 1.43},
                {"ticker": "JPM",  "asset_class": "Equity", "mctr": 0.22, "risk_contribution": 1.21},
            ],
        },
        "MACRO_OPP": {
            "fund_id": "MACRO_OPP",
            "benchmark": "60/40 Blend",
            "as_of": "2026-04-14",
            "total_risk": 11.54,
            "active_risk": 7.21,
            "sharpe": 0.87,
            "info_ratio": 0.54,
            "beta": 0.82,
            "factor_groups": [
                {"group": "Market",   "risk": 6.43,  "contribution_pct": 30.9, "active_risk": 3.12, "systematic": True},
                {"group": "Style",    "risk": 3.21,  "contribution_pct": 15.4, "active_risk": 2.54, "systematic": True},
                {"group": "Sector",   "risk": 2.87,  "contribution_pct": 13.8, "active_risk": 1.32, "systematic": True},
                {"group": "Country",  "risk": 3.54,  "contribution_pct": 17.0, "active_risk": 2.87, "systematic": True},
                {"group": "Currency", "risk": 4.21,  "contribution_pct": 20.2, "active_risk": 3.54, "systematic": True},
                {"group": "Specific", "risk": 5.43,  "contribution_pct": 2.7,  "active_risk": 2.11, "systematic": False},
            ],
            "style_exposures": [
                {"factor": "Market Beta",   "portfolio":  0.82, "benchmark":  0.60, "active":  0.22},
                {"factor": "Value",         "portfolio":  0.34, "benchmark":  0.07, "active":  0.27},
                {"factor": "Momentum",      "portfolio": -0.12, "benchmark":  0.12, "active": -0.24},
                {"factor": "Size",          "portfolio":  0.08, "benchmark":  0.17, "active": -0.09},
                {"factor": "Quality",       "portfolio":  0.19, "benchmark":  0.19, "active":  0.00},
                {"factor": "Low Volatility","portfolio":  0.31, "benchmark":  0.17, "active":  0.14},
                {"factor": "Growth",        "portfolio": -0.18, "benchmark":  0.17, "active": -0.35},
            ],
            "mctr": [
                {"ticker": "GLD",    "asset_class": "Commodity", "mctr": 0.54, "risk_contribution": 4.21},
                {"ticker": "EUR/USD","asset_class": "FX",         "mctr": 0.48, "risk_contribution": 3.87},
                {"ticker": "UST10Y", "asset_class": "Fixed Income","mctr": 0.29, "risk_contribution": 2.43},
                {"ticker": "GBP/USD","asset_class": "FX",         "mctr": 0.41, "risk_contribution": 2.21},
                {"ticker": "OIL",   "asset_class": "Commodity",  "mctr": 0.62, "risk_contribution": 1.98},
                {"ticker": "SPX",   "asset_class": "Derivatives", "mctr": 0.35, "risk_contribution": 1.76},
                {"ticker": "JPY/USD","asset_class": "FX",         "mctr": 0.37, "risk_contribution": 1.54},
                {"ticker": "BTP10Y","asset_class": "Fixed Income","mctr": 0.28, "risk_contribution": 1.32},
            ],
        },
        "CREDIT_STRAT": {
            "fund_id": "CREDIT_STRAT",
            "benchmark": "Bloomberg US Agg",
            "as_of": "2026-04-14",
            "total_risk": 6.82,
            "active_risk": 4.13,
            "sharpe": 1.41,
            "info_ratio": 1.02,
            "beta": 0.54,
            "factor_groups": [
                {"group": "Market",    "risk": 2.34,  "contribution_pct": 11.8, "active_risk": 0.87, "systematic": True},
                {"group": "Style",     "risk": 1.87,  "contribution_pct": 9.4,  "active_risk": 1.21, "systematic": True},
                {"group": "Sector",    "risk": 1.43,  "contribution_pct": 7.2,  "active_risk": 0.98, "systematic": True},
                {"group": "Country",   "risk": 0.87,  "contribution_pct": 4.4,  "active_risk": 0.43, "systematic": True},
                {"group": "Currency",  "risk": 0.54,  "contribution_pct": 2.7,  "active_risk": 0.32, "systematic": True},
                {"group": "Specific",  "risk": 13.21, "contribution_pct": 64.5, "active_risk": 5.43, "systematic": False},
            ],
            "style_exposures": [
                {"factor": "Market Beta",   "portfolio":  0.54, "benchmark":  0.40, "active":  0.14},
                {"factor": "Value",         "portfolio":  0.61, "benchmark":  0.18, "active":  0.43},
                {"factor": "Momentum",      "portfolio": -0.08, "benchmark":  0.08, "active": -0.16},
                {"factor": "Size",          "portfolio": -0.24, "benchmark":  0.12, "active": -0.36},
                {"factor": "Quality",       "portfolio":  0.54, "benchmark":  0.28, "active":  0.26},
                {"factor": "Low Volatility","portfolio":  0.43, "benchmark":  0.22, "active":  0.21},
                {"factor": "Growth",        "portfolio": -0.32, "benchmark":  0.11, "active": -0.43},
            ],
            "mctr": [
                {"ticker": "HY CDX",  "asset_class": "Derivatives",  "mctr": 0.71, "risk_contribution": 5.43},
                {"ticker": "IG CDX",  "asset_class": "Derivatives",  "mctr": 0.43, "risk_contribution": 3.21},
                {"ticker": "AMZN HY", "asset_class": "Fixed Income", "mctr": 0.38, "risk_contribution": 2.87},
                {"ticker": "TSLA HY", "asset_class": "Fixed Income", "mctr": 0.54, "risk_contribution": 2.43},
                {"ticker": "UST10Y",  "asset_class": "Fixed Income", "mctr": 0.21, "risk_contribution": 1.98},
                {"ticker": "EM Bond", "asset_class": "Fixed Income", "mctr": 0.47, "risk_contribution": 1.76},
                {"ticker": "BUND10Y", "asset_class": "Fixed Income", "mctr": 0.19, "risk_contribution": 1.32},
                {"ticker": "EUR/USD", "asset_class": "FX",           "mctr": 0.24, "risk_contribution": 0.98},
            ],
        },
        "GLOBAL_CORE_EQ": {
            "fund_id": "GLOBAL_CORE_EQ",
            "benchmark": "MSCI World",
            "as_of": "2026-04-14",
            "total_risk": 12.81,
            "active_risk": 0.82,
            "sharpe": 1.42,
            "info_ratio": 0.31,
            "beta": 1.00,
            "factor_groups": [
                {"group": "Market",   "risk": 11.24, "contribution_pct": 54.8, "active_risk": 0.31, "systematic": True},
                {"group": "Style",    "risk": 2.87,  "contribution_pct": 14.0, "active_risk": 0.18, "systematic": True},
                {"group": "Sector",   "risk": 2.14,  "contribution_pct": 10.4, "active_risk": 0.12, "systematic": True},
                {"group": "Country",  "risk": 1.98,  "contribution_pct": 9.6,  "active_risk": 0.09, "systematic": True},
                {"group": "Currency", "risk": 1.43,  "contribution_pct": 7.0,  "active_risk": 0.07, "systematic": True},
                {"group": "Specific", "risk": 0.87,  "contribution_pct": 4.2,  "active_risk": 0.05, "systematic": False},
            ],
            "style_exposures": [
                {"factor": "Market Beta",   "portfolio": 1.00, "benchmark": 1.00, "active":  0.00},
                {"factor": "Value",         "portfolio": 0.05, "benchmark": 0.07, "active": -0.02},
                {"factor": "Momentum",      "portfolio": 0.11, "benchmark": 0.12, "active": -0.01},
                {"factor": "Size",          "portfolio": 0.18, "benchmark": 0.17, "active":  0.01},
                {"factor": "Quality",       "portfolio": 0.20, "benchmark": 0.19, "active":  0.01},
                {"factor": "Low Volatility","portfolio": 0.16, "benchmark": 0.17, "active": -0.01},
                {"factor": "Growth",        "portfolio": 0.18, "benchmark": 0.17, "active":  0.01},
            ],
            "mctr": [
                {"ticker": "MSFT",  "asset_class": "Equity", "mctr": 0.41, "risk_contribution": 3.12},
                {"ticker": "AAPL",  "asset_class": "Equity", "mctr": 0.38, "risk_contribution": 2.91},
                {"ticker": "NVDA",  "asset_class": "Equity", "mctr": 0.49, "risk_contribution": 2.18},
                {"ticker": "AMZN",  "asset_class": "Equity", "mctr": 0.27, "risk_contribution": 1.87},
                {"ticker": "META",  "asset_class": "Equity", "mctr": 0.31, "risk_contribution": 1.64},
                {"ticker": "ASML",  "asset_class": "Equity", "mctr": 0.22, "risk_contribution": 1.21},
                {"ticker": "NVO",   "asset_class": "Equity", "mctr": 0.19, "risk_contribution": 1.08},
                {"ticker": "SAP",   "asset_class": "Equity", "mctr": 0.17, "risk_contribution": 0.94},
            ],
        },
        "WORLD_QUALITY": {
            "fund_id": "WORLD_QUALITY",
            "benchmark": "MSCI World",
            "as_of": "2026-04-14",
            "total_risk": 12.54,
            "active_risk": 0.31,
            "sharpe": 1.55,
            "info_ratio": 0.12,
            "beta": 0.99,
            "factor_groups": [
                {"group": "Market",   "risk": 11.18, "contribution_pct": 56.2, "active_risk": 0.10, "systematic": True},
                {"group": "Style",    "risk": 2.74,  "contribution_pct": 13.8, "active_risk": 0.08, "systematic": True},
                {"group": "Sector",   "risk": 2.08,  "contribution_pct": 10.5, "active_risk": 0.05, "systematic": True},
                {"group": "Country",  "risk": 1.87,  "contribution_pct": 9.4,  "active_risk": 0.04, "systematic": True},
                {"group": "Currency", "risk": 1.38,  "contribution_pct": 6.9,  "active_risk": 0.03, "systematic": True},
                {"group": "Specific", "risk": 0.64,  "contribution_pct": 3.2,  "active_risk": 0.01, "systematic": False},
            ],
            "style_exposures": [
                {"factor": "Market Beta",   "portfolio": 0.99, "benchmark": 1.00, "active": -0.01},
                {"factor": "Value",         "portfolio": 0.07, "benchmark": 0.07, "active":  0.00},
                {"factor": "Momentum",      "portfolio": 0.12, "benchmark": 0.12, "active":  0.00},
                {"factor": "Size",          "portfolio": 0.17, "benchmark": 0.17, "active":  0.00},
                {"factor": "Quality",       "portfolio": 0.20, "benchmark": 0.19, "active":  0.01},
                {"factor": "Low Volatility","portfolio": 0.17, "benchmark": 0.17, "active":  0.00},
                {"factor": "Growth",        "portfolio": 0.17, "benchmark": 0.17, "active":  0.00},
            ],
            "mctr": [
                {"ticker": "MSFT",  "asset_class": "Equity", "mctr": 0.40, "risk_contribution": 3.08},
                {"ticker": "AAPL",  "asset_class": "Equity", "mctr": 0.37, "risk_contribution": 2.84},
                {"ticker": "NVDA",  "asset_class": "Equity", "mctr": 0.48, "risk_contribution": 2.11},
                {"ticker": "AMZN",  "asset_class": "Equity", "mctr": 0.26, "risk_contribution": 1.82},
                {"ticker": "META",  "asset_class": "Equity", "mctr": 0.30, "risk_contribution": 1.59},
                {"ticker": "ASML",  "asset_class": "Equity", "mctr": 0.23, "risk_contribution": 1.18},
                {"ticker": "NESN",  "asset_class": "Equity", "mctr": 0.14, "risk_contribution": 0.72},
                {"ticker": "NVO",   "asset_class": "Equity", "mctr": 0.18, "risk_contribution": 0.98},
            ],
        },
        "FINANCIALS_TILT": {
            "fund_id": "FINANCIALS_TILT",
            "benchmark": "MSCI World",
            "as_of": "2026-04-14",
            "total_risk": 15.43,
            "active_risk": 3.21,
            "sharpe": 1.28,
            "info_ratio": 0.71,
            "beta": 1.08,
            "factor_groups": [
                {"group": "Market",   "risk": 10.87, "contribution_pct": 44.1, "active_risk": 1.21, "systematic": True},
                {"group": "Style",    "risk": 3.54,  "contribution_pct": 14.4, "active_risk": 0.87, "systematic": True},
                {"group": "Sector",   "risk": 5.21,  "contribution_pct": 21.2, "active_risk": 2.14, "systematic": True},
                {"group": "Country",  "risk": 1.87,  "contribution_pct": 7.6,  "active_risk": 0.43, "systematic": True},
                {"group": "Currency", "risk": 1.21,  "contribution_pct": 4.9,  "active_risk": 0.28, "systematic": True},
                {"group": "Specific", "risk": 1.87,  "contribution_pct": 7.8,  "active_risk": 0.98, "systematic": False},
            ],
            "style_exposures": [
                {"factor": "Market Beta",   "portfolio": 1.08, "benchmark": 1.00, "active":  0.08},
                {"factor": "Value",         "portfolio": 0.41, "benchmark": 0.07, "active":  0.34},
                {"factor": "Momentum",      "portfolio": 0.08, "benchmark": 0.12, "active": -0.04},
                {"factor": "Size",          "portfolio": 0.14, "benchmark": 0.17, "active": -0.03},
                {"factor": "Quality",       "portfolio": 0.31, "benchmark": 0.19, "active":  0.12},
                {"factor": "Low Volatility","portfolio": 0.22, "benchmark": 0.17, "active":  0.05},
                {"factor": "Growth",        "portfolio": 0.08, "benchmark": 0.17, "active": -0.09},
            ],
            "mctr": [
                {"ticker": "JPM",   "asset_class": "Equity", "mctr": 0.48, "risk_contribution": 4.21},
                {"ticker": "BAC",   "asset_class": "Equity", "mctr": 0.41, "risk_contribution": 3.54},
                {"ticker": "WFC",   "asset_class": "Equity", "mctr": 0.37, "risk_contribution": 2.98},
                {"ticker": "GS",    "asset_class": "Equity", "mctr": 0.44, "risk_contribution": 2.64},
                {"ticker": "MS",    "asset_class": "Equity", "mctr": 0.39, "risk_contribution": 2.31},
                {"ticker": "BRK.B", "asset_class": "Equity", "mctr": 0.28, "risk_contribution": 1.87},
                {"ticker": "V",     "asset_class": "Equity", "mctr": 0.22, "risk_contribution": 1.54},
                {"ticker": "MSFT",  "asset_class": "Equity", "mctr": 0.35, "risk_contribution": 1.21},
            ],
        },
        "US_CORE_AGG": {
            "fund_id": "US_CORE_AGG",
            "benchmark": "Bloomberg US Agg",
            "as_of": "2026-04-22",
            "total_risk": 5.21,
            "active_risk": 1.34,
            "sharpe": 0.92,
            "info_ratio": 0.38,
            "beta": 0.98,
            "factor_groups": [
                {"group": "Rates",     "risk": 4.18, "contribution_pct": 62.1, "active_risk": 0.82, "systematic": True},
                {"group": "Credit",    "risk": 1.74, "contribution_pct": 15.4, "active_risk": 0.54, "systematic": True},
                {"group": "Carry",     "risk": 0.91, "contribution_pct":  6.2, "active_risk": 0.28, "systematic": True},
                {"group": "Curve",     "risk": 1.12, "contribution_pct":  8.9, "active_risk": 0.43, "systematic": True},
                {"group": "Convexity", "risk": 0.61, "contribution_pct":  4.2, "active_risk": 0.19, "systematic": True},
                {"group": "Specific",  "risk": 0.48, "contribution_pct":  3.2, "active_risk": 0.14, "systematic": False},
            ],
            "style_exposures": [
                {"factor": "Duration (yrs)",     "portfolio":  6.20, "benchmark":  6.10, "active":  0.10},
                {"factor": "Spread Duration",    "portfolio":  3.40, "benchmark":  3.20, "active":  0.20},
                {"factor": "Credit Quality",     "portfolio":  0.18, "benchmark":  0.22, "active": -0.04},
                {"factor": "Curve Slope (2s10s)","portfolio":  0.35, "benchmark":  0.30, "active":  0.05},
                {"factor": "Convexity",          "portfolio": -0.12, "benchmark": -0.10, "active": -0.02},
                {"factor": "Carry (OAS)",        "portfolio":  0.92, "benchmark":  0.78, "active":  0.14},
                {"factor": "Liquidity",          "portfolio":  0.88, "benchmark":  0.90, "active": -0.02},
            ],
            "mctr": [
                {"ticker": "UST10Y",    "asset_class": "Fixed Income", "mctr": 0.42, "risk_contribution": 1.84},
                {"ticker": "UST30Y",    "asset_class": "Fixed Income", "mctr": 0.58, "risk_contribution": 1.62},
                {"ticker": "FNMA30_55", "asset_class": "Fixed Income", "mctr": 0.38, "risk_contribution": 1.54},
                {"ticker": "UST5Y",     "asset_class": "Fixed Income", "mctr": 0.28, "risk_contribution": 1.12},
                {"ticker": "JPM34",     "asset_class": "Fixed Income", "mctr": 0.24, "risk_contribution": 0.87},
                {"ticker": "GNMA30_60", "asset_class": "Fixed Income", "mctr": 0.34, "risk_contribution": 0.76},
                {"ticker": "VZ32",      "asset_class": "Fixed Income", "mctr": 0.22, "risk_contribution": 0.58},
                {"ticker": "TIPS10Y",   "asset_class": "Fixed Income", "mctr": 0.18, "risk_contribution": 0.42},
            ],
        },
        "GLOBAL_CREDIT_OPP": {
            "fund_id": "GLOBAL_CREDIT_OPP",
            "benchmark": "Bloomberg Global HY",
            "as_of": "2026-04-22",
            "total_risk": 8.74,
            "active_risk": 3.21,
            "sharpe": 1.24,
            "info_ratio": 0.82,
            "beta": 0.71,
            "factor_groups": [
                {"group": "Rates",     "risk": 2.14, "contribution_pct": 14.8, "active_risk": 0.62, "systematic": True},
                {"group": "Credit",    "risk": 5.87, "contribution_pct": 54.3, "active_risk": 2.14, "systematic": True},
                {"group": "Carry",     "risk": 2.43, "contribution_pct": 11.2, "active_risk": 0.94, "systematic": True},
                {"group": "EM / FX",   "risk": 2.87, "contribution_pct":  9.8, "active_risk": 1.21, "systematic": True},
                {"group": "Convexity", "risk": 0.74, "contribution_pct":  2.4, "active_risk": 0.28, "systematic": True},
                {"group": "Specific",  "risk": 2.98, "contribution_pct":  7.5, "active_risk": 1.12, "systematic": False},
            ],
            "style_exposures": [
                {"factor": "Duration (yrs)",     "portfolio":  4.10, "benchmark":  4.30, "active": -0.20},
                {"factor": "Spread Duration",    "portfolio":  5.20, "benchmark":  4.80, "active":  0.40},
                {"factor": "Credit Quality",     "portfolio": -0.35, "benchmark": -0.28, "active": -0.07},
                {"factor": "Curve Slope (2s10s)","portfolio":  0.22, "benchmark":  0.28, "active": -0.06},
                {"factor": "EM Exposure",        "portfolio":  0.31, "benchmark":  0.08, "active":  0.23},
                {"factor": "Carry (OAS)",        "portfolio":  4.15, "benchmark":  3.80, "active":  0.35},
                {"factor": "Liquidity",          "portfolio":  0.52, "benchmark":  0.68, "active": -0.16},
            ],
            "mctr": [
                {"ticker": "DB_AT1",      "asset_class": "Fixed Income", "mctr":  0.68, "risk_contribution":  2.14},
                {"ticker": "F30HY",       "asset_class": "Fixed Income", "mctr":  0.54, "risk_contribution":  1.87},
                {"ticker": "BRAZIL33",    "asset_class": "Fixed Income", "mctr":  0.58, "risk_contribution":  1.76},
                {"ticker": "CHTR32HY",    "asset_class": "Fixed Income", "mctr":  0.48, "risk_contribution":  1.54},
                {"ticker": "OXY30HY",     "asset_class": "Fixed Income", "mctr":  0.52, "risk_contribution":  1.42},
                {"ticker": "PEMEX32",     "asset_class": "Fixed Income", "mctr":  0.64, "risk_contribution":  1.31},
                {"ticker": "PBR32",       "asset_class": "Fixed Income", "mctr":  0.58, "risk_contribution":  1.24},
                {"ticker": "CDX_HY_SHORT","asset_class": "Derivatives",  "mctr": -0.32, "risk_contribution": -0.84},
            ],
        },
        "MULTI_MANAGER": {
            "fund_id": "MULTI_MANAGER",
            "benchmark": "MSCI ACWI",
            "as_of": "2026-04-14",
            "total_risk": 9.87,
            "active_risk": 4.54,
            "sharpe": 1.18,
            "info_ratio": 0.52,
            "beta": 0.78,
            "factor_groups": [
                {"group": "Market",   "risk": 5.43,  "contribution_pct": 28.4, "active_risk": 1.87, "systematic": True},
                {"group": "Style",    "risk": 2.87,  "contribution_pct": 15.0, "active_risk": 1.21, "systematic": True},
                {"group": "Sector",   "risk": 2.14,  "contribution_pct": 11.2, "active_risk": 0.87, "systematic": True},
                {"group": "Country",  "risk": 2.98,  "contribution_pct": 15.6, "active_risk": 1.43, "systematic": True},
                {"group": "Currency", "risk": 1.87,  "contribution_pct": 9.8,  "active_risk": 0.98, "systematic": True},
                {"group": "Specific", "risk": 3.87,  "contribution_pct": 20.0, "active_risk": 2.14, "systematic": False},
            ],
            "style_exposures": [
                {"factor": "Market Beta",   "portfolio": 0.78, "benchmark": 1.00, "active": -0.22},
                {"factor": "Value",         "portfolio": 0.18, "benchmark": 0.08, "active":  0.10},
                {"factor": "Momentum",      "portfolio": 0.14, "benchmark": 0.11, "active":  0.03},
                {"factor": "Size",          "portfolio": 0.21, "benchmark": 0.16, "active":  0.05},
                {"factor": "Quality",       "portfolio": 0.28, "benchmark": 0.18, "active":  0.10},
                {"factor": "Low Volatility","portfolio": 0.24, "benchmark": 0.16, "active":  0.08},
                {"factor": "Growth",        "portfolio": 0.13, "benchmark": 0.15, "active": -0.02},
            ],
            "mctr": [
                {"ticker": "AAPL",   "asset_class": "Equity",       "mctr": 0.38, "risk_contribution": 2.87},
                {"ticker": "MSFT",   "asset_class": "Equity",       "mctr": 0.35, "risk_contribution": 2.54},
                {"ticker": "UST10Y", "asset_class": "Fixed Income", "mctr": 0.08, "risk_contribution": 0.87},
                {"ticker": "LQD",    "asset_class": "Fixed Income", "mctr": 0.11, "risk_contribution": 0.64},
                {"ticker": "GC=F",   "asset_class": "Commodity",    "mctr": 0.31, "risk_contribution": 1.43},
                {"ticker": "NVDA",   "asset_class": "Equity",       "mctr": 0.47, "risk_contribution": 1.98},
                {"ticker": "JPM",    "asset_class": "Equity",       "mctr": 0.21, "risk_contribution": 1.21},
                {"ticker": "SPX_PUT","asset_class": "Derivative",   "mctr": 0.14, "risk_contribution": 0.54},
            ],
        },
        # ── Scotia GBM books — fixed-income factor decomposition ──────────────
        "SCOTIA_GBM_RATES": {
            "fund_id": "SCOTIA_GBM_RATES",
            "benchmark": "Bloomberg Global Aggregate Treasuries",
            "as_of": "2026-05-05",
            "total_risk": 6.84,
            "active_risk": 1.92,
            "sharpe": 1.08,
            "info_ratio": 0.71,
            "beta": 1.04,
            "factor_groups": [
                {"group": "Rates Level",  "risk": 4.21, "contribution_pct": 38.4, "active_risk": 0.94, "systematic": True},
                {"group": "Curve Shape",  "risk": 2.68, "contribution_pct": 24.5, "active_risk": 0.61, "systematic": True},
                {"group": "Country",      "risk": 1.34, "contribution_pct": 12.2, "active_risk": 0.42, "systematic": True},
                {"group": "Currency",     "risk": 1.08, "contribution_pct":  9.8, "active_risk": 0.38, "systematic": True},
                {"group": "Carry / Roll", "risk": 0.89, "contribution_pct":  8.2, "active_risk": 0.21, "systematic": True},
                {"group": "Specific",     "risk": 0.74, "contribution_pct":  6.9, "active_risk": 0.18, "systematic": False},
            ],
            "style_exposures": [
                {"factor": "Modified Duration",  "portfolio": 7.42, "benchmark": 7.10, "active":  0.32},
                {"factor": "Convexity",          "portfolio": 0.58, "benchmark": 0.51, "active":  0.07},
                {"factor": "Curve Steepener",    "portfolio": 0.21, "benchmark": 0.05, "active":  0.16},
                {"factor": "Real Rates Beta",    "portfolio": 0.84, "benchmark": 0.80, "active":  0.04},
                {"factor": "Spread Duration",    "portfolio": 0.18, "benchmark": 0.32, "active": -0.14},
            ],
            "mctr": [
                {"ticker": "CAN-10Y",  "asset_class": "Fixed Income", "mctr": 0.51, "risk_contribution": 1.84},
                {"ticker": "CAN-30Y",  "asset_class": "Fixed Income", "mctr": 0.62, "risk_contribution": 1.41},
                {"ticker": "UST-30Y",  "asset_class": "Fixed Income", "mctr": 0.58, "risk_contribution": 1.27},
                {"ticker": "UST-10Y",  "asset_class": "Fixed Income", "mctr": 0.45, "risk_contribution": 1.08},
                {"ticker": "DBR-10Y",  "asset_class": "Fixed Income", "mctr": 0.41, "risk_contribution": 0.92},
                {"ticker": "CAN-5Y",   "asset_class": "Fixed Income", "mctr": 0.32, "risk_contribution": 0.78},
                {"ticker": "UKT-10Y",  "asset_class": "Fixed Income", "mctr": 0.34, "risk_contribution": 0.71},
                {"ticker": "USD-10Y-SS","asset_class": "Fixed Income","mctr": 0.28, "risk_contribution": 0.54},
            ],
        },
        "SCOTIA_GBM_LATAM": {
            "fund_id": "SCOTIA_GBM_LATAM",
            "benchmark": "JPM EMBI Global Diversified",
            "as_of": "2026-05-05",
            "total_risk": 9.42,
            "active_risk": 3.18,
            "sharpe": 1.34,
            "info_ratio": 0.92,
            "beta": 0.97,
            "factor_groups": [
                {"group": "Credit Spread",  "risk": 5.84, "contribution_pct": 42.1, "active_risk": 1.84, "systematic": True},
                {"group": "Rates Level",    "risk": 2.41, "contribution_pct": 17.4, "active_risk": 0.58, "systematic": True},
                {"group": "Country / EM",   "risk": 2.21, "contribution_pct": 15.9, "active_risk": 0.94, "systematic": True},
                {"group": "Currency",       "risk": 1.42, "contribution_pct": 10.2, "active_risk": 0.62, "systematic": True},
                {"group": "Default Risk",   "risk": 1.12, "contribution_pct":  8.1, "active_risk": 0.48, "systematic": True},
                {"group": "Specific",       "risk": 0.87, "contribution_pct":  6.3, "active_risk": 0.31, "systematic": False},
            ],
            "style_exposures": [
                {"factor": "Spread Duration",      "portfolio": 6.84, "benchmark": 6.41, "active":  0.43},
                {"factor": "Modified Duration",    "portfolio": 5.12, "benchmark": 5.42, "active": -0.30},
                {"factor": "EM Sovereign Beta",    "portfolio": 1.18, "benchmark": 1.00, "active":  0.18},
                {"factor": "Hard Currency (USD)",  "portfolio": 0.92, "benchmark": 0.85, "active":  0.07},
                {"factor": "High Yield Tilt",      "portfolio": 0.34, "benchmark": 0.21, "active":  0.13},
            ],
            "mctr": [
                {"ticker": "ARG-30Y",  "asset_class": "Fixed Income", "mctr": 0.84, "risk_contribution": 2.14},
                {"ticker": "BRA-10Y",  "asset_class": "Fixed Income", "mctr": 0.62, "risk_contribution": 1.74},
                {"ticker": "MEX-10Y",  "asset_class": "Fixed Income", "mctr": 0.51, "risk_contribution": 1.51},
                {"ticker": "PEMEX-10Y","asset_class": "Fixed Income", "mctr": 0.58, "risk_contribution": 1.18},
                {"ticker": "PBR-10Y",  "asset_class": "Fixed Income", "mctr": 0.54, "risk_contribution": 1.04},
                {"ticker": "COL-10Y",  "asset_class": "Fixed Income", "mctr": 0.42, "risk_contribution": 0.94},
                {"ticker": "BNS-10Y",  "asset_class": "Fixed Income", "mctr": 0.21, "risk_contribution": 0.51},
                {"ticker": "ARG-CDS-5Y","asset_class": "Fixed Income","mctr":-0.34, "risk_contribution":-0.62},
            ],
        },
    }
    return DATA.get(fund_id, DATA["GLOBAL_ALPHA"])


def get_attribution(fund_id: str, period: str = "MTD") -> dict:
    SCALE = {"MTD": 1.0, "QTD": 2.8, "YTD": 7.4}
    s = SCALE.get(period, 1.0)

    BASE = {
        "GLOBAL_ALPHA": {
            "benchmark": "MSCI World",
            "portfolio_return": 2.34 * s,
            "benchmark_return": 1.89 * s,
            "active_return": 0.45 * s,
            "allocation_effect": 0.18 * s,
            "selection_effect": 0.22 * s,
            "interaction_effect": 0.05 * s,
            "by_sector": [
                {"sector": "Technology",         "port_weight": 28.4, "bench_weight": 22.1, "port_return":  3.2 * s, "bench_return":  2.8 * s, "allocation":  0.05 * s, "selection":  0.09 * s, "interaction":  0.01 * s},
                {"sector": "Financials",         "port_weight": 14.2, "bench_weight": 17.3, "port_return":  1.4 * s, "bench_return":  1.8 * s, "allocation":  0.03 * s, "selection": -0.07 * s, "interaction": -0.01 * s},
                {"sector": "Healthcare",         "port_weight": 12.8, "bench_weight": 11.2, "port_return":  2.1 * s, "bench_return":  1.9 * s, "allocation":  0.00 * s, "selection":  0.03 * s, "interaction":  0.00 * s},
                {"sector": "Energy",             "port_weight":  6.4, "bench_weight": 10.6, "port_return":  3.8 * s, "bench_return":  2.4 * s, "allocation": -0.07 * s, "selection":  0.14 * s, "interaction": -0.06 * s},
                {"sector": "Consumer Disc.",     "port_weight":  9.2, "bench_weight": 10.9, "port_return":  1.2 * s, "bench_return":  1.5 * s, "allocation":  0.00 * s, "selection": -0.03 * s, "interaction": -0.01 * s},
                {"sector": "Consumer Staples",   "port_weight":  5.8, "bench_weight":  6.7, "port_return":  1.8 * s, "bench_return":  2.1 * s, "allocation":  0.00 * s, "selection": -0.02 * s, "interaction":  0.00 * s},
                {"sector": "Industrials",        "port_weight":  8.7, "bench_weight":  9.4, "port_return":  2.4 * s, "bench_return":  2.2 * s, "allocation":  0.00 * s, "selection":  0.02 * s, "interaction":  0.00 * s},
                {"sector": "Materials",          "port_weight":  4.5, "bench_weight":  5.3, "port_return":  1.6 * s, "bench_return":  1.9 * s, "allocation":  0.00 * s, "selection": -0.02 * s, "interaction":  0.00 * s},
                {"sector": "Macro / FX / Rates", "port_weight": 10.0, "bench_weight":  6.5, "port_return":  1.1 * s, "bench_return":  0.8 * s, "allocation":  0.04 * s, "selection":  0.03 * s, "interaction":  0.01 * s},
            ],
        },
        "MACRO_OPP": {
            "benchmark": "60/40 Blend",
            "portfolio_return": 3.12 * s,
            "benchmark_return": 2.43 * s,
            "active_return": 0.69 * s,
            "allocation_effect": 0.38 * s,
            "selection_effect": 0.21 * s,
            "interaction_effect": 0.10 * s,
            "by_sector": [
                {"sector": "FX",           "port_weight": 28.3, "bench_weight":  5.0, "port_return":  4.2 * s, "bench_return":  1.8 * s, "allocation":  0.32 * s, "selection":  0.14 * s, "interaction":  0.07 * s},
                {"sector": "Fixed Income", "port_weight": 24.1, "bench_weight": 40.0, "port_return":  1.8 * s, "bench_return":  2.1 * s, "allocation": -0.12 * s, "selection": -0.07 * s, "interaction":  0.02 * s},
                {"sector": "Equity",       "port_weight": 22.4, "bench_weight": 60.0, "port_return":  3.4 * s, "bench_return":  2.8 * s, "allocation":  0.12 * s, "selection":  0.13 * s, "interaction":  0.04 * s},
                {"sector": "Commodity",    "port_weight": 16.8, "bench_weight":  0.0, "port_return":  5.1 * s, "bench_return":  0.0 * s, "allocation":  0.24 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
                {"sector": "Derivatives",  "port_weight":  8.4, "bench_weight":  0.0, "port_return":  2.3 * s, "bench_return":  0.0 * s, "allocation":  0.09 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
                {"sector": "Cash",         "port_weight":  0.0, "bench_weight":  0.0, "port_return":  0.4 * s, "bench_return":  0.5 * s, "allocation": -0.01 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
            ],
        },
        "CREDIT_STRAT": {
            "benchmark": "Bloomberg US Agg",
            "portfolio_return": 1.87 * s,
            "benchmark_return": 0.94 * s,
            "active_return": 0.93 * s,
            "allocation_effect": 0.41 * s,
            "selection_effect": 0.47 * s,
            "interaction_effect": 0.05 * s,
            "by_sector": [
                {"sector": "High Yield",    "port_weight": 34.2, "bench_weight":  0.0, "port_return":  3.4 * s, "bench_return":  2.1 * s, "allocation":  0.38 * s, "selection":  0.32 * s, "interaction":  0.06 * s},
                {"sector": "IG Corp",       "port_weight": 28.7, "bench_weight": 32.4, "port_return":  1.2 * s, "bench_return":  0.9 * s, "allocation": -0.01 * s, "selection":  0.09 * s, "interaction": -0.01 * s},
                {"sector": "EM Debt",       "port_weight": 18.4, "bench_weight":  0.0, "port_return":  2.8 * s, "bench_return":  1.4 * s, "allocation":  0.21 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
                {"sector": "Gov / Agency",  "port_weight":  8.2, "bench_weight": 46.3, "port_return":  0.6 * s, "bench_return":  0.7 * s, "allocation": -0.18 * s, "selection": -0.01 * s, "interaction":  0.01 * s},
                {"sector": "Securitized",   "port_weight":  6.8, "bench_weight": 21.3, "port_return":  1.1 * s, "bench_return":  0.8 * s, "allocation": -0.07 * s, "selection":  0.02 * s, "interaction": -0.01 * s},
                {"sector": "Derivatives",   "port_weight":  3.7, "bench_weight":  0.0, "port_return":  1.8 * s, "bench_return":  0.0 * s, "allocation":  0.08 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
            ],
        },
        "US_CORE_AGG": {
            "benchmark": "Bloomberg US Aggregate",
            "portfolio_return": 0.42 * s,
            "benchmark_return": 0.38 * s,
            "active_return": 0.04 * s,
            "allocation_effect": 0.02 * s,
            "selection_effect": 0.02 * s,
            "interaction_effect": 0.00 * s,
            "by_sector": [
                {"sector": "Treasury / Sovereign", "port_weight": 30.5, "bench_weight": 42.1, "port_return":  0.24 * s, "bench_return":  0.22 * s, "allocation": -0.03 * s, "selection":  0.01 * s, "interaction":  0.00 * s},
                {"sector": "Agency MBS",           "port_weight": 18.0, "bench_weight": 26.4, "port_return":  0.31 * s, "bench_return":  0.28 * s, "allocation": -0.02 * s, "selection":  0.01 * s, "interaction":  0.00 * s},
                {"sector": "Agency",               "port_weight":  3.0, "bench_weight":  2.1, "port_return":  0.29 * s, "bench_return":  0.27 * s, "allocation":  0.00 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
                {"sector": "Corporate IG",         "port_weight": 41.3, "bench_weight": 22.4, "port_return":  0.58 * s, "bench_return":  0.48 * s, "allocation":  0.06 * s, "selection":  0.04 * s, "interaction":  0.01 * s},
                {"sector": "Securitized",          "port_weight":  7.2, "bench_weight":  5.7, "port_return":  0.41 * s, "bench_return":  0.36 * s, "allocation":  0.01 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
                {"sector": "Cash",                 "port_weight":  3.5, "bench_weight":  1.3, "port_return":  0.18 * s, "bench_return":  0.17 * s, "allocation":  0.00 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
            ],
        },
        "GLOBAL_CREDIT_OPP": {
            "benchmark": "Bloomberg Global HY",
            "portfolio_return": 0.92 * s,
            "benchmark_return": 0.68 * s,
            "active_return": 0.24 * s,
            "allocation_effect": 0.11 * s,
            "selection_effect": 0.12 * s,
            "interaction_effect": 0.01 * s,
            "by_sector": [
                {"sector": "High Yield",     "port_weight": 44.5, "bench_weight": 62.3, "port_return":  1.12 * s, "bench_return":  0.84 * s, "allocation": -0.02 * s, "selection":  0.12 * s, "interaction":  0.02 * s},
                {"sector": "Bank Loans",     "port_weight": 10.8, "bench_weight":  0.0, "port_return":  0.88 * s, "bench_return":  0.52 * s, "allocation":  0.04 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
                {"sector": "EM Sovereign",   "port_weight": 13.3, "bench_weight":  8.4, "port_return":  1.04 * s, "bench_return":  0.71 * s, "allocation":  0.03 * s, "selection":  0.04 * s, "interaction":  0.01 * s},
                {"sector": "EM Corporate",   "port_weight":  6.6, "bench_weight":  5.2, "port_return":  1.21 * s, "bench_return":  0.89 * s, "allocation":  0.01 * s, "selection":  0.02 * s, "interaction":  0.00 * s},
                {"sector": "Preferred / AT1","port_weight":  9.0, "bench_weight":  0.0, "port_return":  0.96 * s, "bench_return":  0.58 * s, "allocation":  0.05 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
                {"sector": "Corporate IG",   "port_weight":  3.8, "bench_weight": 14.7, "port_return":  0.42 * s, "bench_return":  0.48 * s, "allocation":  0.02 * s, "selection": -0.01 * s, "interaction":  0.00 * s},
                {"sector": "Treasury (hedge)","port_weight": 7.5, "bench_weight":  9.4, "port_return":  0.24 * s, "bench_return":  0.22 * s, "allocation": -0.01 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
                {"sector": "Derivatives",    "port_weight": -2.5, "bench_weight":  0.0, "port_return":  0.12 * s, "bench_return":  0.00 * s, "allocation": -0.01 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
                {"sector": "Cash",           "port_weight":  3.0, "bench_weight":  0.0, "port_return":  0.18 * s, "bench_return":  0.00 * s, "allocation":  0.00 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
            ],
        },
        # ── Scotia GBM books — Campisi-style FI attribution ──────────────────
        # 'Allocation' = Curve / Country positioning effect
        # 'Selection'  = Issue / Issuer selection within bucket
        # 'Interaction'= Cross-effect
        "SCOTIA_GBM_RATES": {
            "benchmark": "Bloomberg Global Aggregate Treasuries",
            "portfolio_return": 0.62 * s,
            "benchmark_return": 0.41 * s,
            "active_return": 0.21 * s,
            "allocation_effect": 0.12 * s,   # curve / country positioning
            "selection_effect": 0.07 * s,    # issue selection within country/curve point
            "interaction_effect": 0.02 * s,
            "by_sector": [
                {"sector": "Canada Govt",       "port_weight": 49.0, "bench_weight": 4.2,  "port_return": 0.71 * s, "bench_return": 0.58 * s, "allocation":  0.18 * s, "selection":  0.04 * s, "interaction":  0.01 * s},
                {"sector": "US Treasury",       "port_weight": 24.5, "bench_weight": 39.8, "port_return": 0.48 * s, "bench_return": 0.42 * s, "allocation": -0.06 * s, "selection":  0.02 * s, "interaction":  0.00 * s},
                {"sector": "German Bund",       "port_weight":  7.5, "bench_weight": 9.6,  "port_return": 0.61 * s, "bench_return": 0.51 * s, "allocation": -0.01 * s, "selection":  0.01 * s, "interaction":  0.00 * s},
                {"sector": "UK Gilt",           "port_weight":  5.0, "bench_weight": 5.8,  "port_return": 0.34 * s, "bench_return": 0.29 * s, "allocation":  0.00 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
                {"sector": "Japan JGB",         "port_weight":  4.5, "bench_weight": 23.4, "port_return": 0.18 * s, "bench_return": 0.14 * s, "allocation": -0.02 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
                {"sector": "Swap Spreads (CAD/USD)","port_weight": 9.5, "bench_weight": 0.0, "port_return": 0.84 * s, "bench_return": 0.00 * s, "allocation":  0.03 * s, "selection":  0.00 * s, "interaction":  0.01 * s},
            ],
        },
        "SCOTIA_GBM_LATAM": {
            "benchmark": "JPM EMBI Global Diversified",
            "portfolio_return": 1.41 * s,
            "benchmark_return": 0.92 * s,
            "active_return": 0.49 * s,
            "allocation_effect": 0.21 * s,
            "selection_effect": 0.24 * s,
            "interaction_effect": 0.04 * s,
            "by_sector": [
                {"sector": "Mexico Sovereign",   "port_weight": 18.5, "bench_weight": 12.4, "port_return": 1.12 * s, "bench_return": 0.84 * s, "allocation":  0.05 * s, "selection":  0.06 * s, "interaction":  0.01 * s},
                {"sector": "Brazil Sovereign",   "port_weight": 11.0, "bench_weight":  9.8, "port_return": 1.34 * s, "bench_return": 0.92 * s, "allocation":  0.02 * s, "selection":  0.05 * s, "interaction":  0.01 * s},
                {"sector": "Argentina Sovereign","port_weight":  4.0, "bench_weight":  3.1, "port_return": 2.18 * s, "bench_return": 1.47 * s, "allocation":  0.04 * s, "selection":  0.07 * s, "interaction":  0.02 * s},
                {"sector": "Colombia / Chile",   "port_weight": 14.0, "bench_weight": 11.7, "port_return": 0.94 * s, "bench_return": 0.78 * s, "allocation":  0.01 * s, "selection":  0.02 * s, "interaction":  0.00 * s},
                {"sector": "EM Corporate (Pemex/PBR/Codelco)","port_weight": 16.0, "bench_weight": 6.4, "port_return": 1.18 * s, "bench_return": 0.81 * s, "allocation":  0.08 * s, "selection":  0.04 * s, "interaction":  0.01 * s},
                {"sector": "Canadian Bank Credit","port_weight": 18.5, "bench_weight":  0.0, "port_return": 0.42 * s, "bench_return": 0.00 * s, "allocation":  0.07 * s, "selection":  0.00 * s, "interaction":  0.00 * s},
                {"sector": "CDS Hedges",         "port_weight": -9.0, "bench_weight":  0.0, "port_return":-0.34 * s, "bench_return": 0.00 * s, "allocation": -0.06 * s, "selection":  0.00 * s, "interaction": -0.01 * s},
            ],
        },
    }

    base = BASE.get(fund_id, BASE["GLOBAL_ALPHA"])
    # compute total_effect per row
    for row in base["by_sector"]:
        row["total_effect"] = round(row["allocation"] + row["selection"] + row["interaction"], 4)
        row["active_weight"] = round(row["port_weight"] - row["bench_weight"], 2)
    return {"fund_id": fund_id, "period": period, **base}
