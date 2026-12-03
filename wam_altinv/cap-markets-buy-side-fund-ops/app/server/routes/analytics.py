"""Analytics — native-rendered fund-operations dashboard datasets: /analytics

Mirrors the governed AI/BI (Lakeview) dashboard content, but served as JSON so
the React app can render it natively with Recharts (no iframe/embed-token/CSP
dependency). Also exposes a correctly-scoped Lakeview embed token for the
"Open in Databricks" / optional embed path.
"""

import asyncio
import base64
import json as _json
import logging
import os
import urllib.parse

import aiohttp
from fastapi import APIRouter
from server.routes._shared import run_query, FQ, _cache_get, _cache_set
from server.config import DASHBOARD_ID, WORKSPACE_ID

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/analytics")
async def get_analytics():
    """Return all datasets needed to render the analytics dashboard natively."""
    cached = _cache_get("analytics")
    if cached:
        return cached

    (nav_by_fund, break_trend, break_type_mix, break_kpis, active_return, nav_kpis) = await asyncio.gather(
        # NAV by fund
        run_query(
            "SELECT fund_name, strategy, nav_usd, nav_diff_bps, recon_status FROM vw_fund_ops_summary ORDER BY nav_usd DESC",
            f"SELECT fund_name, strategy, nav_usd, nav_diff_bps, recon_status FROM {FQ}.vw_fund_ops_summary ORDER BY nav_usd DESC",
        ),
        # Break trend by day (last 30)
        run_query(
            """SELECT CAST(as_of_date AS VARCHAR) AS as_of_date, COUNT(*) AS total,
                      SUM(CASE WHEN resolution_source = 'AI' THEN 1 ELSE 0 END) AS ai_resolved,
                      SUM(CASE WHEN status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks
               FROM recon_breaks GROUP BY as_of_date ORDER BY as_of_date""",
            f"""SELECT CAST(as_of_date AS STRING) AS as_of_date, COUNT(*) AS total,
                      SUM(CASE WHEN resolution_source = 'AI' THEN 1 ELSE 0 END) AS ai_resolved,
                      SUM(CASE WHEN status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks
               FROM {FQ}.recon_breaks GROUP BY as_of_date ORDER BY as_of_date""",
        ),
        # Break type mix
        run_query(
            "SELECT break_type, COUNT(*) AS cnt FROM recon_breaks GROUP BY break_type ORDER BY cnt DESC",
            f"SELECT break_type, COUNT(*) AS cnt FROM {FQ}.recon_breaks GROUP BY break_type ORDER BY cnt DESC",
        ),
        # Break KPIs
        run_query(
            """SELECT SUM(CASE WHEN status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks,
                      SUM(CASE WHEN status = 'escalated' THEN 1 ELSE 0 END) AS escalated,
                      SUM(CASE WHEN status IN ('auto_resolved','resolved') THEN 1 ELSE 0 END) AS resolved,
                      SUM(CASE WHEN resolution_source = 'AI' THEN 1 ELSE 0 END) AS ai_resolved
               FROM recon_breaks""",
            f"""SELECT SUM(CASE WHEN status IN ('open','escalated') THEN 1 ELSE 0 END) AS open_breaks,
                      SUM(CASE WHEN status = 'escalated' THEN 1 ELSE 0 END) AS escalated,
                      SUM(CASE WHEN status IN ('auto_resolved','resolved') THEN 1 ELSE 0 END) AS resolved,
                      SUM(CASE WHEN resolution_source = 'AI' THEN 1 ELSE 0 END) AS ai_resolved
               FROM {FQ}.recon_breaks""",
        ),
        # Active return by fund (latest period)
        run_query(
            """SELECT fund_name, active_bps FROM vw_attribution_summary
               WHERE period = (SELECT MAX(period) FROM vw_attribution_summary) ORDER BY active_bps DESC""",
            f"""SELECT fund_name, active_bps FROM {FQ}.vw_attribution_summary
               WHERE period = (SELECT MAX(period) FROM {FQ}.vw_attribution_summary) ORDER BY active_bps DESC""",
        ),
        # NAV KPIs
        run_query(
            "SELECT SUM(nav_usd) AS total_nav, COUNT(*) AS fund_count, AVG(ABS(nav_diff_bps)) AS avg_abs_diff_bps FROM vw_fund_ops_summary",
            f"SELECT SUM(nav_usd) AS total_nav, COUNT(*) AS fund_count, AVG(ABS(nav_diff_bps)) AS avg_abs_diff_bps FROM {FQ}.vw_fund_ops_summary",
        ),
    )

    bk = break_kpis[0] if break_kpis else {}
    resolved = int(bk.get("resolved") or 0)
    ai_resolved = int(bk.get("ai_resolved") or 0)
    nk = nav_kpis[0] if nav_kpis else {}

    result = {
        "kpis": {
            "total_nav": float(nk.get("total_nav") or 0),
            "fund_count": int(nk.get("fund_count") or 0),
            "avg_abs_diff_bps": float(nk.get("avg_abs_diff_bps") or 0),
            "open_breaks": int(bk.get("open_breaks") or 0),
            "escalated": int(bk.get("escalated") or 0),
            "machine_resolution_pct": round(ai_resolved / resolved * 100, 1) if resolved else 0,
        },
        "nav_by_fund": [
            {"fund_name": r["fund_name"], "strategy": r["strategy"],
             "nav_usd": float(r["nav_usd"] or 0), "nav_diff_bps": float(r["nav_diff_bps"] or 0),
             "recon_status": r["recon_status"]}
            for r in nav_by_fund
        ],
        "break_trend": [
            {"as_of_date": str(r["as_of_date"]), "total": int(r["total"] or 0),
             "ai_resolved": int(r["ai_resolved"] or 0), "open_breaks": int(r["open_breaks"] or 0)}
            for r in break_trend
        ][-30:],
        "break_type_mix": [
            {"break_type": r["break_type"], "count": int(r["cnt"] or 0)} for r in break_type_mix
        ],
        "active_return": [
            {"fund_name": r["fund_name"], "active_bps": float(r["active_bps"] or 0)} for r in active_return
        ],
    }
    _cache_set("analytics", result)
    return result


@router.get("/dashboard/embed-token")
async def dashboard_embed_token():
    """Mint a dashboard-scoped embed token (3-step OAuth flow) for the optional
    inline AI/BI embed / 'Open in Databricks'. The Analytics tab renders natively
    and does not depend on this, but it's here for completeness."""
    from server.config import get_auth_headers, get_workspace_host, _get_workspace_client

    host = get_workspace_host()
    w = _get_workspace_client()
    client_id = w.config.client_id or os.environ.get("DATABRICKS_CLIENT_ID", "")
    client_secret = w.config.client_secret or os.environ.get("DATABRICKS_CLIENT_SECRET", "")

    try:
        async with aiohttp.ClientSession() as session:
            # Step 1: all-APIs token
            if client_id and client_secret:
                basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
                async with session.post(
                    f"{host}/oidc/v1/token",
                    headers={"Content-Type": "application/x-www-form-urlencoded", "Authorization": f"Basic {basic}"},
                    data=urllib.parse.urlencode({"grant_type": "client_credentials", "scope": "all-apis"}),
                ) as resp:
                    body = await resp.json()
                    if resp.status != 200:
                        return {"error": f"Step 1 failed: {body}"}
                    all_apis_token = body["access_token"]
            else:
                all_apis_token = get_auth_headers().get("Authorization", "").replace("Bearer ", "")

            # Step 2: tokeninfo → authorization_details
            async with session.get(
                f"{host}/api/2.0/lakeview/dashboards/{DASHBOARD_ID}/published/tokeninfo?external_viewer_id=fund-ops-viewer",
                headers={"Authorization": f"Bearer {all_apis_token}"},
            ) as resp:
                body = await resp.json()
                if resp.status != 200:
                    return {"error": f"Step 2 failed: {body}"}
                auth_details = body.get("authorization_details")
                embed_scope = body.get("scope", "")
                custom_claim = body.get("custom_claim", "")

            # Step 3: exchange for scoped token
            if not (client_id and client_secret):
                return {"error": "no client credentials for step 3"}
            basic = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
            form = {"grant_type": "client_credentials", "scope": embed_scope,
                    "authorization_details": _json.dumps(auth_details)}
            if custom_claim:
                form["custom_claim"] = custom_claim
            async with session.post(
                f"{host}/oidc/v1/token",
                headers={"Content-Type": "application/x-www-form-urlencoded", "Authorization": f"Basic {basic}"},
                data=urllib.parse.urlencode(form),
            ) as resp:
                body = await resp.json()
                if resp.status != 200:
                    return {"error": f"Step 3 failed: {body}"}
                embed_token = body["access_token"]
    except Exception as e:
        logger.warning(f"embed-token flow failed: {e}")
        return {"error": str(e)}

    return {"token": embed_token, "instanceUrl": host, "workspaceId": WORKSPACE_ID, "dashboardId": DASHBOARD_ID}
