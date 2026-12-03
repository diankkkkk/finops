from fastapi import APIRouter, Query
from typing import Optional
import server.db as _db
from server import mock_store

router = APIRouter()


def _live_or_mock(live_fn, mock_fn, *args, **kwargs):
    """Run live_fn; fall back to mock_fn on any exception."""
    if _db.IS_MOCK:
        return mock_fn(*args, **kwargs)
    try:
        return live_fn()
    except Exception as e:
        print(f"[portfolio] DB error, falling back to mock: {e}")
        return mock_fn(*args, **kwargs)


_SUMMARY_COLS = (
    "fund_id, fund_name, "
    "nav AS total_nav, "
    "daily_pnl, "
    "daily_return AS daily_pnl_pct, "
    "ytd_return AS ytd_pnl_pct, "
    "(daily_pnl * 21) AS mtd_pnl, "  # approx 21 trading days × today's pnl
    "sharpe_ratio, "
    "max_drawdown, "
    "var_95 AS var_95_1d, "
    "(var_95 * 1.45) AS var_99_1d, "  # parametric ratio
    "active_risk, "
    "benchmark, "
    "as_of_date, "
    "updated_at"
)


@router.get("/api/portfolio/summary")
def get_portfolio_summary(fund_id: Optional[str] = Query(None)):
    def _live():
        if fund_id:
            return _db.sql(
                f"SELECT {_SUMMARY_COLS} FROM fund_metrics WHERE fund_id = :fund_id",
                {"fund_id": fund_id}
            )
        return _db.sql(f"SELECT {_SUMMARY_COLS} FROM fund_metrics ORDER BY fund_id")
    return _live_or_mock(_live, mock_store.get_portfolio_summary, fund_id)


@router.get("/api/portfolio/positions")
def get_positions(
    fund_id:     Optional[str] = Query(None),
    asset_class: Optional[str] = Query(None),
    sector:      Optional[str] = Query(None),
    sort_by:     str = Query("market_value"),
    sort_dir:    str = Query("desc"),
):
    def _live():
        conditions, params = [], {}
        if fund_id:
            conditions.append("fund_id = :fund_id");   params["fund_id"]  = fund_id
        if asset_class:
            conditions.append("asset_class = :ac");    params["ac"]       = asset_class
        if sector:
            conditions.append("sector = :sector");     params["sector"]   = sector
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        allowed = {"market_value", "daily_pnl", "weight_pct", "ticker", "unrealized_pnl", "var_contribution"}
        col       = sort_by if sort_by in allowed else "market_value"
        direction = "ASC" if sort_dir.lower() == "asc" else "DESC"
        return _db.sql(f"SELECT * FROM positions {where} ORDER BY {col} {direction}", params or None)
    return _live_or_mock(_live, mock_store.get_positions, fund_id, asset_class, sector, sort_by, sort_dir)


@router.get("/api/portfolio/funds")
def get_funds():
    def _live():
        return _db.sql("SELECT DISTINCT fund_id, fund_name FROM fund_metrics ORDER BY fund_id")
    return _live_or_mock(_live, mock_store.get_funds)


@router.get("/api/portfolio/asset-breakdown")
def get_asset_breakdown(fund_id: Optional[str] = Query(None)):
    def _live():
        if fund_id:
            return _db.sql(
                """SELECT asset_class, COUNT(*) AS count,
                          SUM(market_value) AS total_value, SUM(daily_pnl) AS total_pnl
                   FROM positions WHERE fund_id = :fund_id
                   GROUP BY asset_class ORDER BY total_value DESC""",
                {"fund_id": fund_id}
            )
        return _db.sql(
            """SELECT asset_class, COUNT(*) AS count,
                      SUM(market_value) AS total_value, SUM(daily_pnl) AS total_pnl
               FROM positions GROUP BY asset_class ORDER BY total_value DESC"""
        )
    return _live_or_mock(_live, mock_store.get_asset_breakdown, fund_id)
