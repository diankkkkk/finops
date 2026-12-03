"""KPI drill-down endpoint.

Returns a 30-day daily series + breakdowns by sector and venue for the
selected KPI. Used by the click-to-expand drawer behind each tile.
"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException

from ..config import fq, trader_filter
from ..db import query

router = APIRouter()


# How each KPI is computed for series / breakdown queries.
# Each entry maps the KPI key (sent by the UI) to a SQL fragment that
# evaluates to the metric value within whatever GROUP BY the caller uses.
METRIC_SQL = {
    "win_rate": (
        "ROUND((100.0 * SUM(CASE WHEN status='won' THEN 1 ELSE 0 END) "
        "/ NULLIF(COUNT(*),0))::numeric, 1)",
        "%",
    ),
    "hit_ratio": (
        "ROUND((100.0 * SUM(CASE WHEN status='won' THEN 1 ELSE 0 END) "
        "/ NULLIF(SUM(CASE WHEN status IN ('won','lost') THEN 1 ELSE 0 END),0))::numeric, 1)",
        "%",
    ),
    "avg_spread": (
        "ROUND((AVG(quoted_spread_bps))::numeric, 1)",
        " bps",
    ),
    "total_volume": (
        "ROUND((SUM(notional)/1e6)::numeric, 1)",
        " $M",
    ),
    "active_rfqs": (
        "COUNT(*)::int",
        "",
    ),
}


PNL_SERIES_SQL = """
SELECT (t.trade_date::date)::text AS day,
       ROUND((SUM(t.pnl_bps * t.notional / 10000.0) / 1000)::numeric, 1) AS value
FROM {trades} t
WHERE t.trade_date >= CURRENT_DATE - INTERVAL '30 days'
GROUP BY (t.trade_date::date)
ORDER BY (t.trade_date::date)
"""

PNL_BY_DIM_SQL = """
SELECT r.{dim} AS bucket,
       ROUND((SUM(t.pnl_bps * t.notional / 10000.0) / 1000)::numeric, 1) AS value
FROM {trades} t
JOIN {rfqs} r ON r.id = t.rfq_id_fk
WHERE t.trade_date >= CURRENT_DATE - INTERVAL '30 days'
GROUP BY r.{dim}
ORDER BY value DESC NULLS LAST
LIMIT 7
"""


def _series(kpi: str, persona: str | None) -> list[dict]:
    if kpi == "total_pnl":
        # PNL_SERIES_SQL queries trades; filter by joining rfqs.
        tf_sql, tf_params = trader_filter(persona, "r")
        return query(
            f"""
            SELECT (t.trade_date::date)::text AS day,
                   ROUND((SUM(t.pnl_bps * t.notional / 10000.0) / 1000)::numeric, 1)
                       AS value
            FROM {fq('trades')} t
            JOIN {fq('rfqs')} r ON r.id = t.rfq_id_fk
            WHERE t.trade_date >= CURRENT_DATE - INTERVAL '30 days'
            {tf_sql}
            GROUP BY (t.trade_date::date)
            ORDER BY (t.trade_date::date)
            """,
            tf_params,
        )
    expr, _ = METRIC_SQL[kpi]
    tf_sql, tf_params = trader_filter(persona)
    return query(
        f"""
        SELECT (trade_date::date)::text AS day, {expr} AS value
        FROM {fq('rfqs')}
        WHERE trade_date >= CURRENT_DATE - INTERVAL '30 days'
        {tf_sql}
        GROUP BY (trade_date::date)
        ORDER BY (trade_date::date)
        """,
        tf_params,
    )


def _breakdown(kpi: str, dim: str, persona: str | None) -> list[dict]:
    if dim not in {"sector", "venue", "rating_bucket"}:
        raise HTTPException(400, "bad dim")
    if kpi == "total_pnl":
        tf_sql, tf_params = trader_filter(persona, "r")
        return query(
            f"""
            SELECT r.{dim} AS bucket,
                   ROUND((SUM(t.pnl_bps * t.notional / 10000.0) / 1000)::numeric, 1)
                       AS value
            FROM {fq('trades')} t
            JOIN {fq('rfqs')} r ON r.id = t.rfq_id_fk
            WHERE t.trade_date >= CURRENT_DATE - INTERVAL '30 days'
            {tf_sql}
            GROUP BY r.{dim}
            ORDER BY value DESC NULLS LAST
            LIMIT 7
            """,
            tf_params,
        )
    expr, _ = METRIC_SQL[kpi]
    tf_sql, tf_params = trader_filter(persona)
    return query(
        f"""
        SELECT {dim} AS bucket, {expr} AS value
        FROM {fq('rfqs')}
        WHERE trade_date >= CURRENT_DATE - INTERVAL '30 days'
        {tf_sql}
        GROUP BY {dim}
        ORDER BY value DESC NULLS LAST
        LIMIT 7
        """,
        tf_params,
    )


@router.get("/drilldown")
def drilldown(kpi: str, persona: Optional[str] = None):
    kpi = kpi.lower()
    if kpi != "total_pnl" and kpi not in METRIC_SQL:
        raise HTTPException(404, f"unknown kpi: {kpi}")
    unit = " $K" if kpi == "total_pnl" else METRIC_SQL[kpi][1]
    return {
        "kpi": kpi,
        "unit": unit,
        "series": _series(kpi, persona),
        "by_sector": _breakdown(kpi, "sector", persona),
        "by_venue": _breakdown(kpi, "venue", persona),
        "by_rating": _breakdown(kpi, "rating_bucket", persona),
    }
