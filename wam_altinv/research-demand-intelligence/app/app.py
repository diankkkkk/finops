"""ACME AI Demo Suite — Demo 1: Research Workspace.

FastAPI backend serving the React SPA and an /api surface backed by the
serverless SQL warehouse and the ACME Market Research Genie space.
"""
import logging
import os

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from server.config import (
    BRAND_NAME,
    CATALOG,
    DEFAULT_ANALYST_ID,
    GENIE_SPACE_ID,
    UDP,
    get_workspace_host,
)
from server.routes import briefs, data, demand, genie, governance, models

app = FastAPI(title=f"{BRAND_NAME} Research Workspace")

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-research-demand-intelligence", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    logging.getLogger(__name__).warning("dbdemos tracker not enabled: %s", e)

app.include_router(data.router, prefix="/api")
app.include_router(demand.router, prefix="/api")
app.include_router(genie.router, prefix="/api")
app.include_router(models.router, prefix="/api")
app.include_router(briefs.router, prefix="/api")
app.include_router(governance.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok", "analyst_id": DEFAULT_ANALYST_ID, "genie_space": GENIE_SPACE_ID}


@app.get("/api/config")
def config():
    """Environment-derived config the frontend renders (no values baked into the
    React build). Everything here follows the deployed catalog / workspace."""
    host = get_workspace_host()
    # Human-friendly workspace name, e.g. https://my-workspace.cloud... -> my-workspace
    workspace_name = host.replace("https://", "").replace("http://", "").split(".")[0]
    return {
        "analyst_id": DEFAULT_ANALYST_ID,
        "brand_name": BRAND_NAME,
        "catalog": CATALOG,
        "volume_root": f"/Volumes/{UDP.replace('.', '/')}/briefs",
        "workspace_host": host,
        "workspace_name": workspace_name,
    }


# Serve the built React frontend.
_FRONTEND = os.path.join(os.path.dirname(__file__), "frontend", "dist")
if os.path.isdir(_FRONTEND):
    app.mount(
        "/assets",
        StaticFiles(directory=os.path.join(_FRONTEND, "assets")),
        name="assets",
    )

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        return FileResponse(os.path.join(_FRONTEND, "index.html"))
