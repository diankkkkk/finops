"""Trades + Order Book route — front-office trade flow alongside positions.

Reads from `trades` and `order_book` Delta tables.
"""
from typing import Optional
from fastapi import APIRouter, Query
import server.db as _db

router = APIRouter()


@router.get("/api/trades")
def get_trades(
    fund_id: Optional[str] = Query(None),
    status:  Optional[str] = Query(None),
    limit:   int           = Query(100),
):
    """Return executed trades, newest first."""
    where_parts = []
    params: dict = {}
    if fund_id:
        where_parts.append("fund_id = :fund_id"); params["fund_id"] = fund_id
    if status:
        where_parts.append("status = :status");   params["status"]  = status
    where = "WHERE " + " AND ".join(where_parts) if where_parts else ""
    try:
        rows = _db.sql(
            f"""
            SELECT trade_id, fund_id, ticker, asset_name, side, quantity, price,
                   notional, currency, counterparty, trader_id, executed_at,
                   settle_date, status, venue
            FROM trades {where}
            ORDER BY executed_at DESC
            LIMIT {limit}
            """,
            params or None,
        )
        return {"trades": rows}
    except Exception as e:
        print(f"[trades] live query failed: {e}")
        return {"trades": [], "error": str(e)}


@router.get("/api/orders")
def get_orders(
    fund_id: Optional[str] = Query(None),
    limit:   int           = Query(50),
):
    """Return open / working orders, newest first."""
    where = "WHERE fund_id = :fund_id" if fund_id else ""
    params = {"fund_id": fund_id} if fund_id else None
    try:
        rows = _db.sql(
            f"""
            SELECT order_id, fund_id, ticker, asset_name, side, qty_total,
                   qty_remaining, limit_price, time_in_force, placed_at,
                   status, trader_id
            FROM order_book {where}
            ORDER BY placed_at DESC
            LIMIT {limit}
            """,
            params,
        )
        return {"orders": rows}
    except Exception as e:
        print(f"[orders] live query failed: {e}")
        return {"orders": [], "error": str(e)}
