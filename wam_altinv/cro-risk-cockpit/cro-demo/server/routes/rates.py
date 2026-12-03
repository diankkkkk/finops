"""Rates / yield curve route — drives the Yield Curve Snapshot panel.

Returns today's curve plus the 1d / 1w / 30d change at each tenor, along with
the fund's DV01 exposure at each tenor (when fund_id is provided).
"""
from typing import Optional
from fastapi import APIRouter, Query
import server.db as _db

router = APIRouter()


@router.get("/api/rates/snapshot")
def rates_snapshot(
    fund_id:  Optional[str] = Query(None),
    currency: Optional[str] = Query(None),
):
    """Return the latest curve points + 1d / 1w / 30d change + fund DV01 exposure.

    When `currency` is supplied, only that currency is returned (e.g. CAD-only
    for a CAD-focused book). Otherwise all 5 are returned.
    """
    where_ccy = "AND currency = :ccy" if currency else ""
    params: dict = {}
    if currency:
        params["ccy"] = currency

    try:
        # Today's curve point + change vs 1 day ago, 7 days ago, 30 days ago
        curve = _db.sql(
            f"""
            WITH latest AS (
                SELECT MAX(calc_date) AS d FROM yield_curves
            ),
            today AS (
                SELECT y.currency, y.tenor, y.tenor_yr, y.rate_pct AS rate_today, y.calc_date
                FROM yield_curves y JOIN latest ON y.calc_date = latest.d
                WHERE 1=1 {where_ccy}
            ),
            d1 AS (
                SELECT y.currency, y.tenor, y.rate_pct AS rate_1d
                FROM yield_curves y JOIN latest ON y.calc_date = latest.d - INTERVAL 1 DAYS
            ),
            d7 AS (
                SELECT y.currency, y.tenor, y.rate_pct AS rate_7d
                FROM yield_curves y JOIN latest ON y.calc_date = latest.d - INTERVAL 7 DAYS
            ),
            d30 AS (
                SELECT y.currency, y.tenor, y.rate_pct AS rate_30d
                FROM yield_curves y JOIN latest ON y.calc_date = latest.d - INTERVAL 30 DAYS
            )
            SELECT t.currency, t.tenor, t.tenor_yr, t.rate_today, t.calc_date,
                   d1.rate_1d, d7.rate_7d, d30.rate_30d
            FROM today t
            LEFT JOIN d1  ON d1.currency  = t.currency AND d1.tenor  = t.tenor
            LEFT JOIN d7  ON d7.currency  = t.currency AND d7.tenor  = t.tenor
            LEFT JOIN d30 ON d30.currency = t.currency AND d30.tenor = t.tenor
            ORDER BY t.currency, t.tenor_yr
            """,
            params or None,
        )
    except Exception as e:
        print(f"[rates] curve query failed: {e}")
        return {"as_of": None, "curves": [], "fund_dv01": [], "error": str(e)}

    # Compute change in basis points
    out_curves = []
    for r in curve:
        rt   = float(r.get("rate_today")) if r.get("rate_today") is not None else None
        r1   = float(r.get("rate_1d"))    if r.get("rate_1d")    is not None else None
        r7   = float(r.get("rate_7d"))    if r.get("rate_7d")    is not None else None
        r30  = float(r.get("rate_30d"))   if r.get("rate_30d")   is not None else None
        out_curves.append({
            "currency":     r.get("currency"),
            "tenor":        r.get("tenor"),
            "tenor_yr":     float(r.get("tenor_yr") or 0),
            "rate_pct":     rt,
            "change_1d_bp":  None if (rt is None or r1 is None)  else round((rt - r1) * 100, 1),
            "change_7d_bp":  None if (rt is None or r7 is None)  else round((rt - r7) * 100, 1),
            "change_30d_bp": None if (rt is None or r30 is None) else round((rt - r30) * 100, 1),
        })

    # Fund DV01 exposure by maturity_bucket × currency, if fund_id provided
    fund_dv01 = []
    if fund_id:
        try:
            fund_dv01 = _db.sql(
                """
                SELECT maturity_bucket, currency,
                       ROUND(SUM(dv01), 0) AS total_dv01,
                       COUNT(*)            AS n_positions
                FROM positions
                WHERE fund_id = :fund_id AND dv01 IS NOT NULL
                GROUP BY maturity_bucket, currency
                ORDER BY currency, CASE maturity_bucket
                    WHEN '2Y' THEN 1 WHEN '5Y' THEN 2
                    WHEN '10Y' THEN 3 WHEN '30Y' THEN 4 ELSE 5 END
                """,
                {"fund_id": fund_id},
            )
        except Exception as e:
            print(f"[rates] fund DV01 query failed: {e}")
            fund_dv01 = []

    as_of = curve[0].get("calc_date") if curve else None
    return {"as_of": str(as_of) if as_of else None, "curves": out_curves, "fund_dv01": fund_dv01}
