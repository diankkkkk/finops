"""Config / navigation endpoints: /config, /query-engine, /current-user, /periods, /funds, /departments."""

import logging
from fastapi import APIRouter, Request
from server.routes._shared import run_query, FQ, _query_engine
from server.config import get_workspace_host, WORKSPACE_ID, DASHBOARD_ID, GENIE_SPACE_ID, CATALOG, SCHEMA, USE_LAKEBASE, IS_DATABRICKS_APP

logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Frontend config endpoint — serves workspace-specific values to the UI
# ---------------------------------------------------------------------------

@router.get("/config")
async def get_frontend_config():
    """Return workspace config for frontend components (URLs, IDs)."""
    host = get_workspace_host()
    return {
        "workspaceUrl": host,
        "workspaceId": WORKSPACE_ID,
        "dashboardId": DASHBOARD_ID,
        "genieSpaceId": GENIE_SPACE_ID,
        "catalog": CATALOG,
        "schema": SCHEMA,
    }


@router.get("/query-engine")
async def get_query_engine_status():
    """Return current engine capabilities."""
    lakebase_available = False
    if USE_LAKEBASE:
        try:
            from server.lakebase_client import is_available
            lakebase_available = is_available()
        except Exception:
            pass
    return {"lakebase_available": lakebase_available, "default": "lakebase"}


# ---------------------------------------------------------------------------
# Current user identity (from Databricks Apps proxy headers)
# ---------------------------------------------------------------------------

@router.get("/current-user")
async def get_current_user(request: Request):
    """Return the logged-in user's display name from Databricks Apps headers."""
    email = (
        request.headers.get("X-Forwarded-Email")
        or request.headers.get("X-Forwarded-Preferred-Username")
        or request.headers.get("X-Forwarded-User")
        or ""
    )
    # Derive display name from email: ralph.laite@databricks.com → Ralph Laite
    display_name = ""
    if email:
        local = email.split("@")[0]  # ralph.laite
        parts = local.replace("_", ".").replace("-", ".").split(".")
        display_name = " ".join(p.capitalize() for p in parts if p)

    return {"email": email, "display_name": display_name}



# ---------------------------------------------------------------------------
# Navigation Endpoints
# ---------------------------------------------------------------------------

@router.get("/periods")
async def get_periods():
    """Return list of available YYYY-MM attribution periods."""
    rows = await run_query(
        "SELECT DISTINCT period FROM performance_attribution ORDER BY period DESC",
        f"SELECT DISTINCT period FROM {FQ}.performance_attribution ORDER BY period DESC",
    )
    return [r["period"] for r in rows]


@router.get("/funds")
async def get_funds():
    """Return list of funds."""
    rows = await run_query(
        "SELECT fund_id, fund_name, strategy, fund_type, aum_millions, status FROM funds ORDER BY aum_millions DESC",
        f"SELECT fund_id, fund_name, strategy, fund_type, aum_millions, status FROM {FQ}.funds ORDER BY aum_millions DESC",
    )
    return rows


@router.get("/strategies")
async def get_strategies():
    """Return list of distinct strategies."""
    rows = await run_query(
        "SELECT DISTINCT strategy FROM funds ORDER BY strategy",
        f"SELECT DISTINCT strategy FROM {FQ}.funds ORDER BY strategy",
    )
    return [r["strategy"] for r in rows]
