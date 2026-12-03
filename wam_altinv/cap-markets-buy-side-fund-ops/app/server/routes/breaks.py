"""Scene 2 — AI-powered break detection & resolution: /breaks/*

The break queue, AI classification + proposed resolution, one-click approve,
and break-trend analytics.
"""

import asyncio
import logging
from fastapi import APIRouter, Path, Query
from pydantic import BaseModel
from typing import Optional
from server.routes._shared import run_query, FQ, _cache_get, _cache_set, safe_filter

logger = logging.getLogger(__name__)

router = APIRouter()

# In-memory record of breaks approved during the demo session (the underlying
# data is read-only; this lets the UI reflect a one-click approval immediately).
_approved_breaks: set[str] = set()

# Which source system each break type reconciles against (for the lineage trail).
_BREAK_SOURCE = {
    "pricing": "Pricing Source (Bloomberg BVAL / ICE)",
    "position": "Custodian Position Feed",
    "cash": "Custodian Cash Feed",
    "corporate_action": "Corporate Action Master",
}


def _build_lineage(r) -> list:
    """Assemble a data-lineage trail for a break from existing fields:
    internal record → source feed → custodian → reconciliation exception."""
    btype = r["break_type"]
    trail = [
        {"stage": "Internal record", "detail": f"{r['fund_name']} fund accounting"},
        {"stage": "Source feed", "detail": _BREAK_SOURCE.get(btype, "Source system")},
        {"stage": "Custodian", "detail": r["custodian_name"]},
        {"stage": "Reconciliation", "detail": f"{btype.replace('_',' ').title()} break — {r['root_cause']}"},
    ]
    if r["security_id"]:
        trail.insert(1, {"stage": "Security", "detail": r["security_id"]})
    return trail


@router.get("/breaks/summary")
async def get_break_summary():
    """Return aggregate break metrics (Scene 2 header + State Street framing)."""
    cached = _cache_get("breaks-summary")
    if cached:
        return cached

    by_status, by_type, resolved_stats = await asyncio.gather(
        run_query(
            "SELECT status, COUNT(*) AS cnt FROM recon_breaks GROUP BY status",
            f"SELECT status, COUNT(*) AS cnt FROM {FQ}.recon_breaks GROUP BY status",
        ),
        run_query(
            "SELECT break_type, COUNT(*) AS cnt FROM recon_breaks GROUP BY break_type",
            f"SELECT break_type, COUNT(*) AS cnt FROM {FQ}.recon_breaks GROUP BY break_type",
        ),
        run_query(
            """SELECT
                 SUM(CASE WHEN status IN ('auto_resolved','resolved') THEN 1 ELSE 0 END) AS resolved,
                 SUM(CASE WHEN resolution_source = 'AI' THEN 1 ELSE 0 END) AS ai_resolved,
                 ROUND(AVG(CASE WHEN resolution_source = 'AI' THEN aging_hours END)::numeric, 2) AS avg_ai_hours,
                 ROUND(AVG(confidence)::numeric, 3) AS avg_confidence
               FROM recon_breaks""",
            f"""SELECT
                 SUM(CASE WHEN status IN ('auto_resolved','resolved') THEN 1 ELSE 0 END) AS resolved,
                 SUM(CASE WHEN resolution_source = 'AI' THEN 1 ELSE 0 END) AS ai_resolved,
                 ROUND(AVG(CASE WHEN resolution_source = 'AI' THEN aging_hours END), 2) AS avg_ai_hours,
                 ROUND(AVG(confidence), 3) AS avg_confidence
               FROM {FQ}.recon_breaks""",
        ),
    )

    status_map = {r["status"]: int(r["cnt"]) for r in by_status}
    rs = resolved_stats[0] if resolved_stats else {}
    resolved = int(rs.get("resolved") or 0)
    ai_resolved = int(rs.get("ai_resolved") or 0)

    # Reflect session approvals (the underlying tables are SELECT-only for the app SP):
    # move approved breaks out of open/escalated into resolved.
    approved_n = len(_approved_breaks)
    open_total = max(status_map.get("open", 0) + status_map.get("escalated", 0) - approved_n, 0)
    resolved += approved_n

    result = {
        "by_status": status_map,
        "by_type": {r["break_type"]: int(r["cnt"]) for r in by_type},
        "open": open_total,
        "escalated": status_map.get("escalated", 0),
        "resolved": resolved,
        "ai_resolved": ai_resolved,
        "machine_resolution_pct": round(ai_resolved / resolved * 100, 1) if resolved else 0,
        "avg_ai_resolution_hours": float(rs.get("avg_ai_hours") or 0),
        "avg_confidence": float(rs.get("avg_confidence") or 0),
    }
    # Not cached: the count must reflect live approvals; the query is cheap.
    return result


@router.get("/breaks/queue")
async def get_break_queue(
    status: Optional[str] = Query(None),
    break_type: Optional[str] = Query(None),
    fund_id: Optional[str] = Query(None),
    limit: int = Query(200),
):
    """Return the break management queue, optionally filtered.

    Default (no status filter): ALL currently-open/escalated breaks (the canonical
    open inventory — matches the dashboard KPI) PLUS breaks resolved in the last
    7 days for recent-activity context. A status filter overrides this window.
    """
    if status:
        s = safe_filter(status)
        filters = [f"status = '{s}'"]
        filters_wh = [f"status = '{s}'"]
    else:
        filters = ["(status IN ('open','escalated') OR as_of_date >= "
                   "(SELECT MAX(as_of_date) FROM vw_break_queue) - INTERVAL '7 days')"]
        filters_wh = ["(status IN ('open','escalated') OR as_of_date >= "
                      "DATE_SUB((SELECT MAX(as_of_date) FROM " + FQ + ".vw_break_queue), 7))"]
    if break_type:
        b = safe_filter(break_type)
        filters.append(f"break_type = '{b}'")
        filters_wh.append(f"break_type = '{b}'")
    if fund_id:
        f = safe_filter(fund_id)
        filters.append(f"fund_id = '{f}'")
        filters_wh.append(f"fund_id = '{f}'")

    where_lb = "WHERE " + " AND ".join(filters)
    where_wh = "WHERE " + " AND ".join(filters_wh)

    rows = await run_query(
        f"""SELECT break_id, fund_id, fund_name, strategy, custodian_name,
                   CAST(as_of_date AS VARCHAR) AS as_of_date, break_type, predicted_type,
                   confidence, security_id, amount_usd, is_material, severity, status,
                   root_cause, proposed_resolution, resolution_source, resolved_by,
                   CAST(detected_at AS VARCHAR) AS detected_at, aging_hours, audit_trail
            FROM vw_break_queue {where_lb}
            ORDER BY CASE status WHEN 'escalated' THEN 0 WHEN 'open' THEN 1 ELSE 2 END,
                     amount_usd DESC LIMIT {int(limit)}""",
        f"""SELECT break_id, fund_id, fund_name, strategy, custodian_name,
                   CAST(as_of_date AS STRING) AS as_of_date, break_type, predicted_type,
                   confidence, security_id, amount_usd, is_material, severity, status,
                   root_cause, proposed_resolution, resolution_source, resolved_by,
                   CAST(detected_at AS STRING) AS detected_at, aging_hours, audit_trail
            FROM {FQ}.vw_break_queue {where_wh}
            ORDER BY CASE status WHEN 'escalated' THEN 0 WHEN 'open' THEN 1 ELSE 2 END,
                     amount_usd DESC LIMIT {int(limit)}""",
    )
    out = []
    for r in rows:
        bid = r["break_id"]
        approved = bid in _approved_breaks
        status_val = "resolved" if approved else r["status"]
        # An approved break is resolved — drop it from an explicit open/escalated filter.
        if approved and status in ("open", "escalated"):
            continue
        out.append({
            "break_id": bid,
            "fund_id": r["fund_id"],
            "fund_name": r["fund_name"],
            "strategy": r["strategy"],
            "custodian": r["custodian_name"],
            "as_of_date": str(r["as_of_date"]),
            "break_type": r["break_type"],
            "predicted_type": r["predicted_type"],
            "confidence": float(r["confidence"] or 0),
            "security_id": r["security_id"],
            "amount_usd": float(r["amount_usd"] or 0),
            "is_material": bool(r["is_material"]),
            "severity": r["severity"],
            "status": status_val,
            "root_cause": r["root_cause"],
            "proposed_resolution": r["proposed_resolution"],
            "resolution_source": "human" if bid in _approved_breaks else r["resolution_source"],
            "resolved_by": r["resolved_by"],
            "detected_at": str(r["detected_at"]),
            "aging_hours": float(r["aging_hours"] or 0),
            "audit_trail": r["audit_trail"],
            "lineage": _build_lineage(r),
        })
    return out


@router.get("/breaks/trend")
async def get_break_trend():
    """Return daily break counts by resolution channel (Scene 2 AIBI analytics)."""
    rows = await run_query(
        """SELECT CAST(as_of_date AS VARCHAR) AS as_of_date, COUNT(*) AS total,
                  SUM(CASE WHEN resolution_source = 'AI' THEN 1 ELSE 0 END) AS ai_resolved,
                  SUM(CASE WHEN resolution_source = 'human' THEN 1 ELSE 0 END) AS human_resolved,
                  SUM(CASE WHEN status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks
           FROM recon_breaks GROUP BY as_of_date ORDER BY as_of_date""",
        f"""SELECT CAST(as_of_date AS STRING) AS as_of_date, COUNT(*) AS total,
                  SUM(CASE WHEN resolution_source = 'AI' THEN 1 ELSE 0 END) AS ai_resolved,
                  SUM(CASE WHEN resolution_source = 'human' THEN 1 ELSE 0 END) AS human_resolved,
                  SUM(CASE WHEN status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks
           FROM {FQ}.recon_breaks GROUP BY as_of_date ORDER BY as_of_date""",
    )
    return [
        {
            "as_of_date": str(r["as_of_date"]),
            "total": int(r["total"] or 0),
            "ai_resolved": int(r["ai_resolved"] or 0),
            "human_resolved": int(r["human_resolved"] or 0),
            "open_breaks": int(r["open_breaks"] or 0),
        }
        for r in rows
    ]


class ResolveRequest(BaseModel):
    break_id: str


@router.post("/breaks/resolve")
async def resolve_break(req: ResolveRequest):
    """Accept the AI's proposed resolution for a break (one-click approve).

    The app SP has SELECT-only access to the governed tables, so we best-effort
    the DB writes (they succeed only where MODIFY is granted) and treat the
    in-memory approval set as authoritative for the session: the queue and
    summary endpoints move approved breaks into 'resolved'.
    """
    bid = safe_filter(req.break_id)
    _approved_breaks.add(req.break_id)

    # Persist to Lakebase (primary read path for the queue/summary views).
    try:
        from server.lakebase_client import is_available, execute_write
        if is_available():
            await execute_write(
                "UPDATE recon_breaks SET status = 'resolved', resolution_source = 'human', "
                "resolved_by = 'Operations Analyst' WHERE break_id = $1",
                [req.break_id],
            )
    except Exception as e:
        logger.warning(f"Lakebase break-resolve persist failed for {req.break_id}: {e}")

    # Persist to the governed Delta table via SQL Warehouse (source of truth).
    try:
        from server.sql_client import execute_sql
        await execute_sql(
            f"UPDATE {FQ}.recon_breaks SET status = 'resolved', resolution_source = 'human', "
            f"resolved_by = 'Operations Analyst' WHERE break_id = '{bid}'"
        )
    except Exception as e:
        logger.warning(f"Delta break-resolve persist failed for {req.break_id}: {e}")

    # Bust cached break/dashboard responses so counts reflect the approval.
    from server.routes._shared import _response_cache
    for key in ("breaks-summary", "fund-ops-dashboard"):
        _response_cache.pop(key, None)
    return {"break_id": req.break_id, "status": "resolved", "resolution_source": "human"}
