"""Scene 4 — Audit-ready NAV pack + approval workflow: /nav-pack/*

The generated NAV pack (final NAV, lineage summary, break-resolution log,
performance summary), four-eyes approval, and on-approve distribution.
"""

import asyncio
import logging
from fastapi import APIRouter, Path, Query
from pydantic import BaseModel
from typing import Optional
from server.routes._shared import run_query, FQ, safe_filter

logger = logging.getLogger(__name__)

router = APIRouter()

# In-memory record of packs approved during the demo session.
_approved_packs: set[str] = set()


@router.get("/nav-pack/list")
async def list_nav_packs(period: Optional[str] = Query(None)):
    """Return NAV packs for a period (latest month if unspecified)."""
    period_clause_lb = f"'{safe_filter(period)}'" if period else "(SELECT MAX(period) FROM nav_pack)"
    period_clause_wh = f"'{safe_filter(period)}'" if period else f"(SELECT MAX(period) FROM {FQ}.nav_pack)"

    rows = await run_query(
        f"""SELECT p.pack_id, p.fund_id, f.fund_name, f.strategy, p.period,
                   p.final_nav_usd, p.prior_nav_usd, p.nav_per_share, p.breaks_resolved,
                   p.breaks_open, p.lineage_source_count, p.model_version, p.status,
                   p.prepared_by, p.distribution_targets
            FROM nav_pack p JOIN funds f ON p.fund_id = f.fund_id
            WHERE p.period = {period_clause_lb}
            ORDER BY p.final_nav_usd DESC""",
        f"""SELECT p.pack_id, p.fund_id, f.fund_name, f.strategy, p.period,
                   p.final_nav_usd, p.prior_nav_usd, p.nav_per_share, p.breaks_resolved,
                   p.breaks_open, p.lineage_source_count, p.model_version, p.status,
                   p.prepared_by, p.distribution_targets
            FROM {FQ}.nav_pack p JOIN {FQ}.funds f ON p.fund_id = f.fund_id
            WHERE p.period = {period_clause_wh}
            ORDER BY p.final_nav_usd DESC""",
    )
    return [
        {
            "pack_id": r["pack_id"],
            "fund_id": r["fund_id"],
            "fund_name": r["fund_name"],
            "strategy": r["strategy"],
            "period": r["period"],
            "final_nav_usd": float(r["final_nav_usd"] or 0),
            "prior_nav_usd": float(r["prior_nav_usd"] or 0),
            "nav_per_share": float(r["nav_per_share"] or 0),
            "breaks_resolved": int(r["breaks_resolved"] or 0),
            "breaks_open": int(r["breaks_open"] or 0),
            "lineage_source_count": int(r["lineage_source_count"] or 0),
            "model_version": r["model_version"],
            "status": "approved" if r["pack_id"] in _approved_packs else r["status"],
            "prepared_by": r["prepared_by"],
            "distribution_targets": [t.strip() for t in (r["distribution_targets"] or "").split(";") if t.strip()],
        }
        for r in rows
    ]


@router.get("/nav-pack/{pack_id}")
async def get_nav_pack(pack_id: str = Path(...)):
    """Return a full NAV pack: header, approvals, lineage summary, break log."""
    pack_id = safe_filter(pack_id)

    header, approvals = await asyncio.gather(
        run_query(
            f"""SELECT p.pack_id, p.fund_id, f.fund_name, f.strategy, c.custodian_name,
                       s.system_name AS accounting_system, p.period, p.final_nav_usd,
                       p.prior_nav_usd, p.nav_per_share, p.shares_outstanding,
                       p.breaks_resolved, p.breaks_open, p.lineage_source_count,
                       p.model_version, p.status, p.prepared_by, p.distribution_targets
                FROM nav_pack p
                JOIN funds f ON p.fund_id = f.fund_id
                JOIN custodians c ON f.custodian_id = c.custodian_id
                JOIN accounting_systems s ON f.system_id = s.system_id
                WHERE p.pack_id = '{pack_id}'""",
            f"""SELECT p.pack_id, p.fund_id, f.fund_name, f.strategy, c.custodian_name,
                       s.system_name AS accounting_system, p.period, p.final_nav_usd,
                       p.prior_nav_usd, p.nav_per_share, p.shares_outstanding,
                       p.breaks_resolved, p.breaks_open, p.lineage_source_count,
                       p.model_version, p.status, p.prepared_by, p.distribution_targets
                FROM {FQ}.nav_pack p
                JOIN {FQ}.funds f ON p.fund_id = f.fund_id
                JOIN {FQ}.custodians c ON f.custodian_id = c.custodian_id
                JOIN {FQ}.accounting_systems s ON f.system_id = s.system_id
                WHERE p.pack_id = '{pack_id}'""",
        ),
        run_query(
            f"""SELECT approver_role, approver_name, status,
                       CAST(decision_at AS VARCHAR) AS decision_at, comment
                FROM nav_pack_approvals WHERE pack_id = '{pack_id}'
                ORDER BY CASE approver_role WHEN 'Controller' THEN 0 ELSE 1 END""",
            f"""SELECT approver_role, approver_name, status,
                       CAST(decision_at AS STRING) AS decision_at, comment
                FROM {FQ}.nav_pack_approvals WHERE pack_id = '{pack_id}'
                ORDER BY CASE approver_role WHEN 'Controller' THEN 0 ELSE 1 END""",
        ),
    )

    if not header:
        return {"error": "pack not found"}
    h = header[0]

    fid = h["fund_id"]
    period = h["period"]
    # Lineage summary + break-resolution log + performance summary (parallel)
    lineage, break_log, perf = await asyncio.gather(
        run_query(
            f"""SELECT component_name, component_type, value_usd, source_name, source_kind,
                       CAST(source_timestamp AS VARCHAR) AS source_timestamp
                FROM vw_nav_lineage
                WHERE fund_id = '{fid}'
                  AND as_of_date = (SELECT MAX(as_of_date) FROM vw_nav_lineage WHERE fund_id = '{fid}')
                ORDER BY ABS(value_usd) DESC""",
            f"""SELECT component_name, component_type, value_usd, source_name, source_kind,
                       CAST(source_timestamp AS STRING) AS source_timestamp
                FROM {FQ}.vw_nav_lineage
                WHERE fund_id = '{fid}'
                  AND as_of_date = (SELECT MAX(as_of_date) FROM {FQ}.vw_nav_lineage WHERE fund_id = '{fid}')
                ORDER BY ABS(value_usd) DESC""",
        ),
        run_query(
            f"""SELECT break_id, break_type, amount_usd, status, resolution_source, resolved_by, root_cause
                FROM recon_breaks
                WHERE fund_id = '{fid}' AND CAST(as_of_date AS VARCHAR) LIKE '{period}%'
                  AND status IN ('auto_resolved','resolved')
                ORDER BY amount_usd DESC LIMIT 25""",
            f"""SELECT break_id, break_type, amount_usd, status, resolution_source, resolved_by, root_cause
                FROM {FQ}.recon_breaks
                WHERE fund_id = '{fid}' AND CAST(as_of_date AS STRING) LIKE '{period}%'
                  AND status IN ('auto_resolved','resolved')
                ORDER BY amount_usd DESC LIMIT 25""",
        ),
        run_query(
            f"""SELECT benchmark_name, active_bps, portfolio_return_pct, benchmark_return_pct
                FROM vw_attribution_summary WHERE fund_id = '{fid}' AND period = '{period}'""",
            f"""SELECT benchmark_name, active_bps, portfolio_return_pct, benchmark_return_pct
                FROM {FQ}.vw_attribution_summary WHERE fund_id = '{fid}' AND period = '{period}'""",
        ),
    )

    approved = pack_id in _approved_packs
    appr_out = []
    for a in approvals:
        status_val = a["status"]
        if approved and a["approver_role"] == "CFO":
            status_val = "approved"
        appr_out.append({
            "approver_role": a["approver_role"],
            "approver_name": a["approver_name"],
            "status": status_val,
            "decision_at": str(a["decision_at"]) if a["decision_at"] else None,
            "comment": a["comment"] or ("Approved via Fund Operations Hub." if status_val == "approved" and approved else a["comment"]),
        })

    return {
        "pack_id": h["pack_id"],
        "fund_id": h["fund_id"],
        "fund_name": h["fund_name"],
        "strategy": h["strategy"],
        "custodian": h["custodian_name"],
        "accounting_system": h["accounting_system"],
        "period": h["period"],
        "final_nav_usd": float(h["final_nav_usd"] or 0),
        "prior_nav_usd": float(h["prior_nav_usd"] or 0),
        "nav_per_share": float(h["nav_per_share"] or 0),
        "shares_outstanding": int(h["shares_outstanding"] or 0),
        "breaks_resolved": int(h["breaks_resolved"] or 0),
        "breaks_open": int(h["breaks_open"] or 0),
        "lineage_source_count": int(h["lineage_source_count"] or 0),
        "model_version": h["model_version"],
        "status": "approved" if approved else h["status"],
        "prepared_by": h["prepared_by"],
        "distribution_targets": [t.strip() for t in (h["distribution_targets"] or "").split(";") if t.strip()],
        "approvals": appr_out,
        "lineage": [
            {
                "component_name": r["component_name"],
                "component_type": r["component_type"],
                "value_usd": float(r["value_usd"] or 0),
                "source_name": r["source_name"],
                "source_kind": r["source_kind"],
                "source_timestamp": str(r["source_timestamp"]) if r["source_timestamp"] else None,
                "version": h["model_version"],
            }
            for r in lineage
        ],
        "break_log": [
            {
                "break_id": r["break_id"],
                "break_type": r["break_type"],
                "amount_usd": float(r["amount_usd"] or 0),
                "status": r["status"],
                "resolution_source": r["resolution_source"],
                "resolved_by": r["resolved_by"],
                "root_cause": r["root_cause"],
            }
            for r in break_log
        ],
        "performance_summary": ({
            "benchmark_name": perf[0]["benchmark_name"],
            "active_bps": float(perf[0]["active_bps"] or 0),
            "portfolio_return_pct": float(perf[0]["portfolio_return_pct"] or 0),
            "benchmark_return_pct": float(perf[0]["benchmark_return_pct"] or 0),
        } if perf else None),
    }


class ApproveRequest(BaseModel):
    pack_id: str


@router.post("/nav-pack/approve")
async def approve_nav_pack(req: ApproveRequest):
    """CFO four-eyes sign-off; on approval the pack is 'distributed' (demo)."""
    _approved_packs.add(req.pack_id)
    return {
        "pack_id": req.pack_id,
        "status": "approved",
        "distributed_to": ["Fund Administrator", "Auditor Data Room", "Board Reporting"],
    }
