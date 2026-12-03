"""Scene 3 — Performance attribution with full lineage: /attribution/*

Return decomposition (allocation / selection / interaction) vs benchmark, with
sector/security drill-down and lineage back to trade + pricing + benchmark data.
"""

import asyncio
import logging
from fastapi import APIRouter, Path, Query
from typing import Optional
from server.routes._shared import run_query, FQ, safe_filter

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/attribution/summary")
async def get_attribution_summary(
    period: Optional[str] = Query(None),
    group_by: str = Query("fund"),
):
    """Return attribution for a period (latest if unspecified), grouped by
    fund (default), strategy, or portfolio_manager."""
    period_clause_lb = f"'{safe_filter(period)}'" if period else "(SELECT MAX(period) FROM vw_attribution_summary)"
    period_clause_wh = f"'{safe_filter(period)}'" if period else f"(SELECT MAX(period) FROM {FQ}.vw_attribution_summary)"

    if group_by == "fund":
        # Fund-level: return per-fund rows directly from the view.
        rows = await run_query(
            f"""SELECT fund_id, fund_name, strategy, portfolio_manager, period, benchmark_name,
                       allocation_bps, selection_bps, interaction_bps, active_bps,
                       portfolio_return_pct, benchmark_return_pct
                FROM vw_attribution_summary
                WHERE period = {period_clause_lb}
                ORDER BY active_bps DESC""",
            f"""SELECT fund_id, fund_name, strategy, portfolio_manager, period, benchmark_name,
                       allocation_bps, selection_bps, interaction_bps, active_bps,
                       portfolio_return_pct, benchmark_return_pct
                FROM {FQ}.vw_attribution_summary
                WHERE period = {period_clause_wh}
                ORDER BY active_bps DESC""",
        )
        return [
            {
                "group_by": "fund",
                "group_id": r["fund_id"],
                "group_label": r["fund_name"],
                "fund_id": r["fund_id"],
                "fund_name": r["fund_name"],
                "strategy": r["strategy"],
                "portfolio_manager": r["portfolio_manager"],
                "period": r["period"],
                "benchmark_name": r["benchmark_name"],
                "allocation_bps": float(r["allocation_bps"] or 0),
                "selection_bps": float(r["selection_bps"] or 0),
                "interaction_bps": float(r["interaction_bps"] or 0),
                "active_bps": float(r["active_bps"] or 0),
                "portfolio_return_pct": float(r["portfolio_return_pct"] or 0),
                "benchmark_return_pct": float(r["benchmark_return_pct"] or 0),
            }
            for r in rows
        ]

    # Aggregate by strategy or portfolio_manager (average active bps across funds).
    dim = "portfolio_manager" if group_by == "portfolio_manager" else "strategy"
    rows = await run_query(
        f"""SELECT {dim} AS grp, COUNT(DISTINCT fund_id) AS fund_count,
                   SUM(allocation_bps) AS allocation_bps, SUM(selection_bps) AS selection_bps,
                   SUM(interaction_bps) AS interaction_bps, SUM(active_bps) AS active_bps,
                   AVG(portfolio_return_pct) AS portfolio_return_pct,
                   AVG(benchmark_return_pct) AS benchmark_return_pct
            FROM vw_attribution_summary
            WHERE period = {period_clause_lb}
            GROUP BY {dim} ORDER BY active_bps DESC""",
        f"""SELECT {dim} AS grp, COUNT(DISTINCT fund_id) AS fund_count,
                   SUM(allocation_bps) AS allocation_bps, SUM(selection_bps) AS selection_bps,
                   SUM(interaction_bps) AS interaction_bps, SUM(active_bps) AS active_bps,
                   AVG(portfolio_return_pct) AS portfolio_return_pct,
                   AVG(benchmark_return_pct) AS benchmark_return_pct
            FROM {FQ}.vw_attribution_summary
            WHERE period = {period_clause_wh}
            GROUP BY {dim} ORDER BY active_bps DESC""",
    )
    return [
        {
            "group_by": group_by,
            "group_id": r["grp"],
            "group_label": r["grp"],
            "fund_count": int(r["fund_count"] or 0),
            "allocation_bps": float(r["allocation_bps"] or 0),
            "selection_bps": float(r["selection_bps"] or 0),
            "interaction_bps": float(r["interaction_bps"] or 0),
            "active_bps": float(r["active_bps"] or 0),
            "portfolio_return_pct": float(r["portfolio_return_pct"] or 0),
            "benchmark_return_pct": float(r["benchmark_return_pct"] or 0),
        }
        for r in rows
    ]


@router.get("/attribution/detail/{fund_id}")
async def get_attribution_detail(fund_id: str = Path(...), period: Optional[str] = Query(None)):
    """Return sector-level attribution drill-down for a fund + period."""
    fund_id = safe_filter(fund_id)
    period_clause_lb = f"'{safe_filter(period)}'" if period else \
        f"(SELECT MAX(period) FROM performance_attribution WHERE fund_id = '{fund_id}')"
    period_clause_wh = f"'{safe_filter(period)}'" if period else \
        f"(SELECT MAX(period) FROM {FQ}.performance_attribution WHERE fund_id = '{fund_id}')"

    sectors, header = await asyncio.gather(
        run_query(
            f"""SELECT sector, allocation_effect_bps, selection_effect_bps,
                       interaction_effect_bps, total_active_bps
                FROM performance_attribution
                WHERE fund_id = '{fund_id}' AND period = {period_clause_lb}
                ORDER BY total_active_bps DESC""",
            f"""SELECT sector, allocation_effect_bps, selection_effect_bps,
                       interaction_effect_bps, total_active_bps
                FROM {FQ}.performance_attribution
                WHERE fund_id = '{fund_id}' AND period = {period_clause_wh}
                ORDER BY total_active_bps DESC""",
        ),
        run_query(
            f"""SELECT fund_name, strategy, period, benchmark_name,
                       portfolio_return_pct, benchmark_return_pct, active_bps
                FROM vw_attribution_summary
                WHERE fund_id = '{fund_id}' AND period = {period_clause_lb}""",
            f"""SELECT fund_name, strategy, period, benchmark_name,
                       portfolio_return_pct, benchmark_return_pct, active_bps
                FROM {FQ}.vw_attribution_summary
                WHERE fund_id = '{fund_id}' AND period = {period_clause_wh}""",
        ),
    )

    h = header[0] if header else {}
    return {
        "fund_id": fund_id,
        "fund_name": h.get("fund_name"),
        "strategy": h.get("strategy"),
        "period": h.get("period"),
        "benchmark_name": h.get("benchmark_name"),
        "portfolio_return_pct": float(h.get("portfolio_return_pct") or 0),
        "benchmark_return_pct": float(h.get("benchmark_return_pct") or 0),
        "active_bps": float(h.get("active_bps") or 0),
        "sectors": [
            {
                "sector": r["sector"],
                "allocation_bps": float(r["allocation_effect_bps"] or 0),
                "selection_bps": float(r["selection_effect_bps"] or 0),
                "interaction_bps": float(r["interaction_effect_bps"] or 0),
                "total_bps": float(r["total_active_bps"] or 0),
            }
            for r in sectors
        ],
    }


@router.get("/attribution/securities/{fund_id}")
async def get_security_attribution(
    fund_id: str = Path(...),
    sector: str = Query(...),
    period: Optional[str] = Query(None),
):
    """Return security-level selection attribution for a fund + sector + period."""
    fund_id = safe_filter(fund_id)
    sector = safe_filter(sector)
    period_clause_lb = f"'{safe_filter(period)}'" if period else \
        f"(SELECT MAX(period) FROM security_attribution WHERE fund_id = '{fund_id}')"
    period_clause_wh = f"'{safe_filter(period)}'" if period else \
        f"(SELECT MAX(period) FROM {FQ}.security_attribution WHERE fund_id = '{fund_id}')"
    rows = await run_query(
        f"""SELECT security_id, ticker, security_name, selection_effect_bps
            FROM security_attribution
            WHERE fund_id = '{fund_id}' AND sector = '{sector}' AND period = {period_clause_lb}
            ORDER BY selection_effect_bps DESC""",
        f"""SELECT security_id, ticker, security_name, selection_effect_bps
            FROM {FQ}.security_attribution
            WHERE fund_id = '{fund_id}' AND sector = '{sector}' AND period = {period_clause_wh}
            ORDER BY selection_effect_bps DESC""",
    )
    return [
        {
            "security_id": r["security_id"],
            "ticker": r["ticker"],
            "security_name": r["security_name"],
            "selection_bps": float(r["selection_effect_bps"] or 0),
        }
        for r in rows
    ]


@router.get("/attribution/lineage/{fund_id}")
async def get_attribution_lineage(fund_id: str = Path(...), sector: str = Query(...)):
    """Return the trade data, pricing source, and benchmark that produced a
    fund+sector attribution line item — Scene 3 lineage panel."""
    fund_id = safe_filter(fund_id)
    sector = safe_filter(sector)

    bench, positions = await asyncio.gather(
        run_query(
            f"""SELECT bm.benchmark_name, bm.description
                FROM funds f JOIN benchmarks bm ON f.benchmark_id = bm.benchmark_id
                WHERE f.fund_id = '{fund_id}'""",
            f"""SELECT bm.benchmark_name, bm.description
                FROM {FQ}.funds f JOIN {FQ}.benchmarks bm ON f.benchmark_id = bm.benchmark_id
                WHERE f.fund_id = '{fund_id}'""",
        ),
        run_query(
            f"""SELECT s.ticker, s.security_name, p.quantity, p.price_internal,
                       p.market_value_internal, ps.source_name AS pricing_source
                FROM positions p
                JOIN securities s ON p.security_id = s.security_id
                LEFT JOIN pricing_sources ps ON p.pricing_source_id = ps.pricing_source_id
                WHERE p.fund_id = '{fund_id}' AND p.sector = '{sector}'
                ORDER BY p.market_value_internal DESC LIMIT 8""",
            f"""SELECT s.ticker, s.security_name, p.quantity, p.price_internal,
                       p.market_value_internal, ps.source_name AS pricing_source
                FROM {FQ}.positions p
                JOIN {FQ}.securities s ON p.security_id = s.security_id
                LEFT JOIN {FQ}.pricing_sources ps ON p.pricing_source_id = ps.pricing_source_id
                WHERE p.fund_id = '{fund_id}' AND p.sector = '{sector}'
                ORDER BY p.market_value_internal DESC LIMIT 8""",
        ),
    )
    b = bench[0] if bench else {}
    pricing_sources = sorted({r["pricing_source"] for r in positions if r.get("pricing_source")})
    return {
        "fund_id": fund_id,
        "sector": sector,
        "benchmark_name": b.get("benchmark_name"),
        "benchmark_description": b.get("description"),
        "pricing_sources": pricing_sources,
        "trades": [
            {
                "ticker": r["ticker"],
                "security_name": r["security_name"],
                "quantity": float(r["quantity"] or 0),
                "price_internal": float(r["price_internal"] or 0),
                "market_value": float(r["market_value_internal"] or 0),
                "pricing_source": r["pricing_source"],
            }
            for r in positions
        ],
    }


@router.get("/attribution/history/{fund_id}")
async def get_attribution_history(fund_id: str = Path(...)):
    """Return the fund's monthly portfolio vs benchmark return history."""
    fund_id = safe_filter(fund_id)
    rows = await run_query(
        f"""SELECT period, portfolio_return_pct, benchmark_return_pct, active_return_bps
            FROM fund_returns WHERE fund_id = '{fund_id}' ORDER BY period""",
        f"""SELECT period, portfolio_return_pct, benchmark_return_pct, active_return_bps
            FROM {FQ}.fund_returns WHERE fund_id = '{fund_id}' ORDER BY period""",
    )
    return [
        {
            "period": r["period"],
            "portfolio_return_pct": float(r["portfolio_return_pct"] or 0),
            "benchmark_return_pct": float(r["benchmark_return_pct"] or 0),
            "active_return_bps": float(r["active_return_bps"] or 0),
        }
        for r in rows
    ]
