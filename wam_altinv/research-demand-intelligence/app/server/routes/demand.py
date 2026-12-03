"""Demand & flow intelligence API over the UDP-style star schema.

All endpoints query the demo schema via the StatementExecutionAPI (same pattern as
data.py). Demand by asset class, the ai_forecast actual+forecast series, flow
concentration by venue/region/segment, and the cross-sell whitespace scorecard.
"""
from fastapi import APIRouter, HTTPException

from ..config import UDP
from ..sql import run_query

router = APIRouter()

# Recent-window length for the demand/flow snapshots, anchored to the latest
# trade date in the data (so the window is stable regardless of wall-clock).
_WINDOW_DAYS = 90


@router.get("/demand/summary")
def demand_summary(window_days: int = _WINDOW_DAYS):
    """Traded notional + trade count by asset class over a recent window.

    Returns the current window aggregate plus the prior window of equal length
    so the UI can render a trend (delta %) per asset class.
    """
    rows = run_query(
        f"""
        WITH bounds AS (
            SELECT MAX(trade_date) AS max_d FROM {UDP}.FactTrades
        ),
        cur AS (
            SELECT asset_class,
                   SUM(notional_usd) AS notional_usd,
                   COUNT(*) AS trades,
                   SUM(revenue_usd) AS revenue_usd
            FROM {UDP}.FactTrades, bounds
            WHERE trade_date > bounds.max_d - INTERVAL {window_days} DAYS
            GROUP BY asset_class
        ),
        prev AS (
            SELECT asset_class, SUM(notional_usd) AS notional_usd
            FROM {UDP}.FactTrades, bounds
            WHERE trade_date <= bounds.max_d - INTERVAL {window_days} DAYS
              AND trade_date > bounds.max_d - INTERVAL {2 * window_days} DAYS
            GROUP BY asset_class
        )
        SELECT cur.asset_class,
               cur.notional_usd,
               cur.trades,
               cur.revenue_usd,
               prev.notional_usd AS prev_notional_usd,
               CASE WHEN prev.notional_usd IS NULL OR prev.notional_usd = 0 THEN NULL
                    ELSE (cur.notional_usd - prev.notional_usd) / prev.notional_usd * 100
               END AS trend_pct
        FROM cur LEFT JOIN prev ON cur.asset_class = prev.asset_class
        ORDER BY cur.notional_usd DESC
        """
    )
    return {"window_days": window_days, "rows": rows}


@router.get("/demand/forecast")
def demand_forecast(product: str | None = None):
    """Actual + forward ai_forecast series for an asset class.

    `product` is an asset_class value (Futures/FX/Rates/Equities/Crypto/
    Commodities). When omitted, returns the asset class with the largest recent
    actual notional so the centerpiece chart always renders with real data.
    """
    if not product:
        top = run_query(
            f"""
            SELECT product
            FROM {UDP}.product_demand_forecast
            WHERE kind = 'actual'
              AND d > (SELECT MAX(d) FROM {UDP}.product_demand_forecast WHERE kind='actual') - INTERVAL 30 DAYS
            GROUP BY product
            ORDER BY SUM(notional_usd) DESC
            LIMIT 1
            """
        )
        product = top[0]["product"] if top else None
        if not product:
            raise HTTPException(status_code=404, detail="No forecast data available")

    series = run_query(
        f"""
        SELECT d, kind, notional_usd, lo, hi
        FROM {UDP}.product_demand_forecast
        WHERE product = :product
        ORDER BY d
        """,
        parameters=[{"name": "product", "value": product, "type": "STRING"}],
    )
    products = run_query(
        f"SELECT DISTINCT product FROM {UDP}.product_demand_forecast ORDER BY product"
    )
    return {
        "product": product,
        "products": [p["product"] for p in products],
        "series": series,
    }


@router.get("/demand/flow")
def demand_flow(window_days: int = _WINDOW_DAYS):
    """Flow concentration — by venue/region (DimExchange) and by client segment."""
    by_venue = run_query(
        f"""
        WITH bounds AS (SELECT MAX(trade_date) AS max_d FROM {UDP}.FactTrades)
        SELECT x.region, x.venue_type,
               SUM(t.notional_usd) AS notional_usd,
               COUNT(*) AS trades
        FROM {UDP}.FactTrades t
        JOIN {UDP}.DimExchange x ON t.exchange_id = x.exchange_id
        CROSS JOIN bounds
        WHERE t.trade_date > bounds.max_d - INTERVAL {window_days} DAYS
        GROUP BY x.region, x.venue_type
        ORDER BY notional_usd DESC
        """
    )
    by_segment = run_query(
        f"""
        WITH bounds AS (SELECT MAX(trade_date) AS max_d FROM {UDP}.FactTrades)
        SELECT a.segment,
               SUM(t.notional_usd) AS notional_usd,
               COUNT(*) AS trades
        FROM {UDP}.FactTrades t
        JOIN {UDP}.DimAccount a ON t.account_id = a.account_id
        CROSS JOIN bounds
        WHERE t.trade_date > bounds.max_d - INTERVAL {window_days} DAYS
        GROUP BY a.segment
        ORDER BY notional_usd DESC
        """
    )
    return {"window_days": window_days, "by_venue": by_venue, "by_segment": by_segment}


# Cross-sell whitespace scorecard columns. array<string> columns come back as
# JSON-encoded strings; the UI parses them.
_CROSSSELL_COLS = """
    account_id, client_name, segment, region, coverage_rep, tier,
    products_traded, n_products, whitespace_products, top_recommendation,
    peer_penetration_pct, propensity_score, recommended_action, rationale,
    current_revenue_usd, est_opportunity_usd
"""


@router.get("/opportunities")
def opportunities(limit: int = 60):
    """Ranked cross-sell whitespace — the downstream payoff section."""
    return run_query(
        f"""
        SELECT {_CROSSSELL_COLS}
        FROM {UDP}.client_crosssell
        ORDER BY propensity_score DESC, est_opportunity_usd DESC
        LIMIT {int(limit)}
        """
    )


@router.get("/opportunities/{account_id}")
def opportunity(account_id: str):
    """A single client's whitespace recommendation + rationale + peer penetration."""
    rows = run_query(
        f"""
        SELECT {_CROSSSELL_COLS}
        FROM {UDP}.client_crosssell
        WHERE account_id = :aid LIMIT 1
        """,
        parameters=[{"name": "aid", "value": account_id, "type": "STRING"}],
    )
    if not rows:
        raise HTTPException(status_code=404, detail=f"Unknown account {account_id}")
    return rows[0]
