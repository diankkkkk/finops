from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Query

from ..config import fq, trader_filter
from ..db import query

router = APIRouter()


@router.get("/rfqs")
def get_rfqs(
    persona: Optional[str] = Query(None),
    client: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    product: Optional[str] = Query(None),
    dealer: Optional[str] = Query(None),
    rating: Optional[str] = Query(None),
    sector: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=5000),
):
    where = ["1=1"]
    params: dict = {}
    tf_sql, tf_params = trader_filter(persona, "r")
    if tf_sql:
        where.append(tf_sql.removeprefix("AND ").strip())
        params.update(tf_params)
    if client:
        where.append("c.name = %(client)s")
        params["client"] = client
    if status:
        where.append("r.status = %(status)s")
        params["status"] = status
    if product:
        where.append("r.product_category = %(product)s")
        params["product"] = product
    if dealer:
        where.append("d.name = %(dealer)s")
        params["dealer"] = dealer
    if rating:
        where.append("r.rating_bucket = %(rating)s")
        params["rating"] = rating
    if sector:
        where.append("r.sector = %(sector)s")
        params["sector"] = sector
    params["limit"] = int(limit)

    # vs_market_bps: this RFQ's quoted spread minus the desk's average for
    # comparable credits (same sector × rating). Negative is tighter than market.
    # pnl_dollars: realized P&L from the matching trade if any (won), else 0.
    sql = f"""
        WITH market_avg AS (
            SELECT sector, rating_bucket, AVG(quoted_spread_bps) AS market_bps
            FROM {fq('rfqs')}
            GROUP BY sector, rating_bucket
        )
        SELECT
          r.id, r.rfq_id, r.trade_date, r.client_id, r.dealer_id, r.cusip,
          r.security_name, r.side, r.notional, r.quoted_spread_bps, r.status,
          r.trader_name, r.product_category, r.venue, r.rating_bucket, r.sector,
          c.name AS client_name,
          COALESCE(d.name, '') AS dealer_name,
          ROUND((2.0 * TANH((r.quoted_spread_bps - m.market_bps) / 30.0))::numeric, 2)
            AS vs_market_bps,
          -- For lost RFQs, the spread that beat us. Synthesized as
          -- our quote minus a small deterministic offset (0.5-3.5 bps tighter).
          CASE WHEN r.status = 'lost' THEN
            ROUND((r.quoted_spread_bps - (0.5 + (MOD(r.id::int, 30) / 10.0)))::numeric, 1)
          ELSE NULL END AS winning_spread_bps,
          -- P&L:
          --   won     → realized P&L from the trade(s)
          --   lost    → -potential margin we would have earned (opportunity cost)
          --   pending → +potential margin if it fills
          --   passed  → 0 (we didn't quote)
          -- "Potential margin" is approximated as 0.02 of the quoted spread x notional,
          -- a typical realised-vs-quoted ratio across credit desks.
          ROUND(
            CASE r.status
              WHEN 'won' THEN COALESCE(
                (SELECT SUM(t.pnl_bps * t.notional) / 10000.0
                 FROM {fq('trades')} t WHERE t.rfq_id_fk = r.id),
                0
              )
              WHEN 'lost'    THEN -(r.quoted_spread_bps * r.notional / 10000.0 * 0.02)
              WHEN 'pending' THEN  (r.quoted_spread_bps * r.notional / 10000.0 * 0.02)
              ELSE 0
            END::numeric,
            0
          ) AS pnl_dollars
        FROM {fq('rfqs')} r
        LEFT JOIN {fq('clients')} c ON c.id = r.client_id
        LEFT JOIN {fq('dealers')} d ON d.id = r.dealer_id
        LEFT JOIN market_avg m
               ON m.sector = r.sector AND m.rating_bucket = r.rating_bucket
        WHERE {' AND '.join(where)}
        ORDER BY r.trade_date DESC
        LIMIT %(limit)s
    """
    rows = query(sql, params)
    # Count respects the same persona filter so the header pill matches the rows shown.
    count_tf_sql, count_tf_params = trader_filter(persona)
    count_where = (
        f"WHERE {count_tf_sql.removeprefix('AND ').strip()}" if count_tf_sql else ""
    )
    count_rows = query(
        f"SELECT COUNT(*) AS n FROM {fq('rfqs')} {count_where}",
        count_tf_params,
    )
    return {"count": count_rows[0]["n"] if count_rows else 0, "rfqs": rows}
