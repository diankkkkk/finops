"""LP / Investor Reporting Hub -- FastAPI entry point.

Matches the sibling fund-ops app's shape: FastAPI serving a prebuilt React
frontend from StaticFiles, with /api routes. Lakebase-primary with SQL-warehouse
fallback is the sibling's pattern; this app currently uses the warehouse path.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from server.config import SCHEMA, PERIOD, HERO_ACCOUNT, COMPARE_ACCOUNT, WAREHOUSE_ID
from server.routes import router

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)
logger.info("schema=%s period=%s warehouse=%s", SCHEMA, PERIOD, WAREHOUSE_ID)

app = FastAPI(title="LP / Investor Reporting Hub")

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-cap-markets-lp-reporting", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    logging.getLogger(__name__).warning("dbdemos tracker not enabled: %s", e)
app.include_router(router)


@app.get("/api/health")
def health():
    return {"status": "ok", "schema": SCHEMA, "period": PERIOD,
            "hero_account": HERO_ACCOUNT, "compare_account": COMPARE_ACCOUNT}


@app.exception_handler(Exception)
async def unhandled(request, exc):
    logger.exception("unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"error": str(exc)[:300]})


DIST = Path(__file__).parent / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        return FileResponse(DIST / "index.html")
