from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Query

from ..config import fq
from ..db import query

router = APIRouter()


@router.get("/trades")
def get_trades(
    rfq_id: Optional[int] = Query(None),
    limit: int = Query(100, ge=1, le=2000),
):
    where = ["1=1"]
    params: dict = {"limit": int(limit)}
    if rfq_id is not None:
        where.append("rfq_id_fk = %(rfq_id)s")
        params["rfq_id"] = int(rfq_id)
    sql = f"""
        SELECT id, rfq_id_fk, trade_date, cusip, side, notional,
               exec_spread_bps, pnl_bps
        FROM {fq('trades')}
        WHERE {' AND '.join(where)}
        ORDER BY trade_date DESC
        LIMIT %(limit)s
    """
    return {"trades": query(sql, params)}
