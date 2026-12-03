"""Scene 1 — Fund Operations Dashboard: /fund-ops/*

Real-time NAV across all funds, break counts, reconciliation status, and
NAV lineage drill-down (every component traced to its source system).
"""

import asyncio
import logging
import re
from typing import Optional
from fastapi import APIRouter, Path, Query
from server.routes._shared import run_query, FQ, _cache_get, _cache_set, safe_filter

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/fund-ops/dashboard")
async def get_dashboard():
    """Return the consolidated Fund Operations dashboard (Scene 1)."""
    cached = _cache_get("fund-ops-dashboard")
    if cached:
        return cached

    summary_rows, break_kpi_rows = await asyncio.gather(
        run_query(
            """SELECT fund_id, fund_name, strategy, aum_millions, base_currency,
                      custodian_name, accounting_system, as_of_date,
                      nav_usd, prior_nav_usd, daily_change_usd, daily_change_pct,
                      custodian_nav_usd, nav_diff_usd, nav_diff_bps, nav_per_share,
                      open_breaks, resolved_breaks, escalated_breaks, recon_status
               FROM vw_fund_ops_summary ORDER BY nav_usd DESC""",
            f"""SELECT fund_id, fund_name, strategy, aum_millions, base_currency,
                      custodian_name, accounting_system, as_of_date,
                      nav_usd, prior_nav_usd, daily_change_usd, daily_change_pct,
                      custodian_nav_usd, nav_diff_usd, nav_diff_bps, nav_per_share,
                      open_breaks, resolved_breaks, escalated_breaks, recon_status
               FROM {FQ}.vw_fund_ops_summary ORDER BY nav_usd DESC""",
        ),
        run_query(
            """SELECT
                 SUM(CASE WHEN status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks,
                 SUM(CASE WHEN status = 'escalated' THEN 1 ELSE 0 END) AS escalated_breaks,
                 SUM(CASE WHEN status IN ('auto_resolved','resolved') THEN 1 ELSE 0 END) AS resolved_breaks,
                 SUM(CASE WHEN resolution_source = 'AI' THEN 1 ELSE 0 END) AS ai_resolved,
                 SUM(CASE WHEN is_material AND status IN ('open','escalated') THEN 1 ELSE 0 END) AS material_open,
                 SUM(CASE WHEN status IN ('open','escalated') THEN amount_usd ELSE 0 END) AS dollar_at_risk,
                 AVG(CASE WHEN status IN ('auto_resolved','resolved') THEN aging_hours END) AS avg_resolution_hours
               FROM recon_breaks""",
            f"""SELECT
                 SUM(CASE WHEN status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks,
                 SUM(CASE WHEN status = 'escalated' THEN 1 ELSE 0 END) AS escalated_breaks,
                 SUM(CASE WHEN status IN ('auto_resolved','resolved') THEN 1 ELSE 0 END) AS resolved_breaks,
                 SUM(CASE WHEN resolution_source = 'AI' THEN 1 ELSE 0 END) AS ai_resolved,
                 SUM(CASE WHEN is_material AND status IN ('open','escalated') THEN 1 ELSE 0 END) AS material_open,
                 SUM(CASE WHEN status IN ('open','escalated') THEN amount_usd ELSE 0 END) AS dollar_at_risk,
                 AVG(CASE WHEN status IN ('auto_resolved','resolved') THEN aging_hours END) AS avg_resolution_hours
               FROM {FQ}.recon_breaks""",
        ),
    )

    funds = [
        {
            "fund_id": r["fund_id"],
            "fund_name": r["fund_name"],
            "strategy": r["strategy"],
            "aum_millions": float(r["aum_millions"] or 0),
            "currency": r["base_currency"],
            "custodian": r["custodian_name"],
            "accounting_system": r["accounting_system"],
            "as_of_date": str(r["as_of_date"]),
            "nav_usd": float(r["nav_usd"] or 0),
            "prior_nav_usd": float(r["prior_nav_usd"] or 0),
            "daily_change_usd": float(r["daily_change_usd"] or 0),
            "daily_change_pct": float(r["daily_change_pct"] or 0),
            "custodian_nav_usd": float(r["custodian_nav_usd"] or 0),
            "nav_diff_usd": float(r["nav_diff_usd"] or 0),
            "nav_diff_bps": float(r["nav_diff_bps"] or 0),
            "nav_per_share": float(r["nav_per_share"] or 0),
            "open_breaks": int(r["open_breaks"] or 0),
            "resolved_breaks": int(r["resolved_breaks"] or 0),
            "escalated_breaks": int(r["escalated_breaks"] or 0),
            "recon_status": r["recon_status"],
        }
        for r in summary_rows
    ]

    total_nav = sum(f["nav_usd"] for f in funds)
    total_custodian_nav = sum(f["custodian_nav_usd"] for f in funds)
    clean = sum(1 for f in funds if f["recon_status"] == "clean")
    bk = break_kpi_rows[0] if break_kpi_rows else {}
    resolved = int(bk.get("resolved_breaks") or 0)
    ai_resolved = int(bk.get("ai_resolved") or 0)

    # AUM reconciled (clean funds) vs pending (breaks_open / escalated) — dollars
    aum_reconciled = sum(f["nav_usd"] for f in funds if f["recon_status"] == "clean")
    aum_pending = sum(f["nav_usd"] for f in funds if f["recon_status"] != "clean")

    # NAV daily change % (portfolio-level: Σ daily change / Σ prior NAV)
    total_prior = sum(f["prior_nav_usd"] for f in funds)
    total_daily_change = sum(f["daily_change_usd"] for f in funds)
    nav_daily_change_pct = (total_daily_change / total_prior * 100) if total_prior else 0.0

    # NAV reconciliation variance vs custodian: total |internal − custodian| ($)
    # and AUM-weighted bps (|diff| / NAV * 10000).
    recon_variance_usd = sum(abs(f["nav_diff_usd"]) for f in funds)
    recon_variance_bps = (recon_variance_usd / total_nav * 10000) if total_nav else 0.0

    # Active return vs benchmark — AUM-weighted, latest period (from fund_returns).
    ar_rows = await run_query(
        """SELECT r.fund_id, r.active_return_bps, f.aum_millions
           FROM fund_returns r JOIN funds f ON r.fund_id = f.fund_id
           WHERE r.period = (SELECT MAX(period) FROM fund_returns)""",
        f"""SELECT r.fund_id, r.active_return_bps, f.aum_millions
           FROM {FQ}.fund_returns r JOIN {FQ}.funds f ON r.fund_id = f.fund_id
           WHERE r.period = (SELECT MAX(period) FROM {FQ}.fund_returns)""",
    )
    ar_wsum = sum(float(r["active_return_bps"] or 0) * float(r["aum_millions"] or 0) for r in ar_rows)
    ar_aum = sum(float(r["aum_millions"] or 0) for r in ar_rows)
    active_return_bps = (ar_wsum / ar_aum) if ar_aum else 0.0

    # Break count by custodian (open + escalated, latest date)
    cust_rows = await run_query(
        """SELECT c.custodian_name,
                  SUM(CASE WHEN b.status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks,
                  SUM(CASE WHEN b.status = 'escalated' THEN 1 ELSE 0 END) AS escalated
           FROM recon_breaks b JOIN custodians c ON b.custodian_id = c.custodian_id
           GROUP BY c.custodian_name ORDER BY open_breaks DESC""",
        f"""SELECT c.custodian_name,
                  SUM(CASE WHEN b.status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks,
                  SUM(CASE WHEN b.status = 'escalated' THEN 1 ELSE 0 END) AS escalated
           FROM {FQ}.recon_breaks b JOIN {FQ}.custodians c ON b.custodian_id = c.custodian_id
           GROUP BY c.custodian_name ORDER BY open_breaks DESC""",
    )

    result = {
        "as_of_date": funds[0]["as_of_date"] if funds else None,
        "kpis": {
            "total_nav": total_nav,
            "total_custodian_nav": total_custodian_nav,
            "nav_reconciled_pct": (clean / len(funds) * 100) if funds else 0,
            "aum_reconciled": aum_reconciled,
            "aum_pending": aum_pending,
            "fund_count": len(funds),
            "clean_funds": clean,
            "open_breaks": int(bk.get("open_breaks") or 0),
            "escalated_breaks": int(bk.get("escalated_breaks") or 0),
            "resolved_breaks": resolved,
            "material_open": int(bk.get("material_open") or 0),
            "machine_resolution_pct": (ai_resolved / resolved * 100) if resolved else 0,
            # CFO integrity metrics
            "nav_daily_change_pct": nav_daily_change_pct,
            "recon_variance_usd": recon_variance_usd,
            "recon_variance_bps": recon_variance_bps,
            "aum_reconciled_pct": (aum_reconciled / total_nav * 100) if total_nav else 0,
            "dollar_at_risk": float(bk.get("dollar_at_risk") or 0),
            "avg_resolution_hours": float(bk.get("avg_resolution_hours") or 0),
            "sla_hours": 24,
            "active_return_bps": active_return_bps,
        },
        "breaks_by_custodian": [
            {"custodian": r["custodian_name"], "open_breaks": int(r["open_breaks"] or 0), "escalated": int(r["escalated"] or 0)}
            for r in cust_rows
        ],
        "funds": funds,
    }
    _cache_set("fund-ops-dashboard", result)
    return result


@router.get("/fund-ops/nav-lineage/{fund_id}")
async def get_nav_lineage(fund_id: str = Path(...), as_of_date: Optional[str] = Query(None)):
    """Return the NAV component lineage for a fund — Scene 1 drill-down.

    Point-in-time: with ?as_of_date=YYYY-MM-DD, reconstructs the NAV build-up as it
    stood on that governed business date (stored history — the durable pattern that
    survives VACUUM, per SEC 17a-4 / FINRA recordkeeping). Defaults to the latest date.
    """
    fund_id = safe_filter(fund_id)
    # Validate the optional date to a strict YYYY-MM-DD literal.
    date_pred_lb = f"(SELECT MAX(as_of_date) FROM vw_nav_lineage WHERE fund_id = '{fund_id}')"
    date_pred_wh = f"(SELECT MAX(as_of_date) FROM {FQ}.vw_nav_lineage WHERE fund_id = '{fund_id}')"
    if as_of_date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", as_of_date):
        date_pred_lb = f"DATE '{as_of_date}'"
        date_pred_wh = f"DATE '{as_of_date}'"
    rows = await run_query(
        f"""SELECT component_name, component_type, value_usd, source_name, source_kind,
                   CAST(source_timestamp AS VARCHAR) AS source_timestamp,
                   CAST(as_of_date AS VARCHAR) AS as_of_date
            FROM vw_nav_lineage
            WHERE fund_id = '{fund_id}' AND as_of_date = {date_pred_lb}
            ORDER BY ABS(value_usd) DESC""",
        f"""SELECT component_name, component_type, value_usd, source_name, source_kind,
                   CAST(source_timestamp AS STRING) AS source_timestamp,
                   CAST(as_of_date AS STRING) AS as_of_date
            FROM {FQ}.vw_nav_lineage
            WHERE fund_id = '{fund_id}' AND as_of_date = {date_pred_wh}
            ORDER BY ABS(value_usd) DESC""",
    )
    components = [
        {
            "component_name": r["component_name"],
            "component_type": r["component_type"],
            "value_usd": float(r["value_usd"] or 0),
            "source_name": r["source_name"],
            "source_kind": r["source_kind"],
            "source_timestamp": str(r["source_timestamp"]),
        }
        for r in rows
    ]
    resolved_date = str(rows[0]["as_of_date"]) if rows else as_of_date
    return {"fund_id": fund_id, "as_of_date": resolved_date,
            "components": components, "total": sum(c["value_usd"] for c in components)}


@router.get("/fund-ops/nav-trend/{fund_id}")
async def get_nav_trend(fund_id: str = Path(...)):
    """Return the daily NAV trend (internal vs custodian) for a fund."""
    fund_id = safe_filter(fund_id)
    rows = await run_query(
        f"""SELECT CAST(as_of_date AS VARCHAR) AS as_of_date, nav_usd, custodian_nav_usd,
                   daily_change_pct, nav_diff_bps, recon_status
            FROM vw_nav_trend WHERE fund_id = '{fund_id}' ORDER BY as_of_date""",
        f"""SELECT CAST(as_of_date AS STRING) AS as_of_date, nav_usd, custodian_nav_usd,
                   daily_change_pct, nav_diff_bps, recon_status
            FROM {FQ}.vw_nav_trend WHERE fund_id = '{fund_id}' ORDER BY as_of_date""",
    )
    return [
        {
            "as_of_date": str(r["as_of_date"]),
            "nav_usd": float(r["nav_usd"] or 0),
            "custodian_nav_usd": float(r["custodian_nav_usd"] or 0),
            "daily_change_pct": float(r["daily_change_pct"] or 0),
            "nav_diff_bps": float(r["nav_diff_bps"] or 0),
            "recon_status": r["recon_status"],
        }
        for r in rows
    ]


@router.get("/fund-ops/positions/{fund_id}")
async def get_positions(fund_id: str = Path(...)):
    """Return the holdings snapshot for a fund (internal vs custodian valuation)."""
    fund_id = safe_filter(fund_id)
    rows = await run_query(
        f"""SELECT p.security_id, s.ticker, s.security_name, p.sector, p.quantity,
                   p.price_internal, p.price_custodian, p.market_value_internal,
                   p.market_value_custodian, ps.source_name AS pricing_source
            FROM positions p
            JOIN securities s ON p.security_id = s.security_id
            LEFT JOIN pricing_sources ps ON p.pricing_source_id = ps.pricing_source_id
            WHERE p.fund_id = '{fund_id}'
            ORDER BY p.market_value_internal DESC""",
        f"""SELECT p.security_id, s.ticker, s.security_name, p.sector, p.quantity,
                   p.price_internal, p.price_custodian, p.market_value_internal,
                   p.market_value_custodian, ps.source_name AS pricing_source
            FROM {FQ}.positions p
            JOIN {FQ}.securities s ON p.security_id = s.security_id
            LEFT JOIN {FQ}.pricing_sources ps ON p.pricing_source_id = ps.pricing_source_id
            WHERE p.fund_id = '{fund_id}'
            ORDER BY p.market_value_internal DESC""",
    )
    return [
        {
            "security_id": r["security_id"],
            "ticker": r["ticker"],
            "security_name": r["security_name"],
            "sector": r["sector"],
            "quantity": float(r["quantity"] or 0),
            "price_internal": float(r["price_internal"] or 0),
            "price_custodian": float(r["price_custodian"] or 0),
            "market_value_internal": float(r["market_value_internal"] or 0),
            "market_value_custodian": float(r["market_value_custodian"] or 0),
            "value_diff": float(r["market_value_internal"] or 0) - float(r["market_value_custodian"] or 0),
            "pricing_source": r["pricing_source"],
        }
        for r in rows
    ]
