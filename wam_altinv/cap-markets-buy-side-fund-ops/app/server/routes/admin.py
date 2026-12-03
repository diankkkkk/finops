"""Admin endpoints: /admin/refresh-data, /admin/refresh-status.

The demo data is static; "refresh" simply clears the server-side response cache
so the UI re-queries. Kept async-friendly to match the frontend's poll pattern.
"""

import logging
from fastapi import APIRouter
from server.routes._shared import _cache_clear

logger = logging.getLogger(__name__)

router = APIRouter()

_refresh_state = {"status": "idle"}


@router.post("/admin/refresh-data")
async def refresh_data():
    """Clear cached responses so the UI re-queries the latest data."""
    _cache_clear()
    _refresh_state["status"] = "completed"
    return {"status": "started"}


@router.get("/admin/refresh-status")
async def refresh_status():
    """Return refresh status (completes immediately since it's a cache clear)."""
    status = _refresh_state["status"]
    _refresh_state["status"] = "idle"
    return {"status": "completed" if status in ("completed", "idle") else status}
