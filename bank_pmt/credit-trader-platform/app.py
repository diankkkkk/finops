"""Credit Trader — FastAPI entry point.

Serves /api/* routes and (in production) the built React SPA from frontend/dist.
"""
from __future__ import annotations

import os
import logging
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

from server.routes import (
    rfqs, trades, metrics, briefing, citations, trace, chat, charts, drilldown,
    alerts, links,
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("credit-trader")

app = FastAPI(title="Credit Trader", version="0.1.0")

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-credit-trader-platform", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    log.warning("dbdemos tracker not enabled: %s", e)

app.include_router(rfqs.router, prefix="/api", tags=["rfqs"])
app.include_router(trades.router, prefix="/api", tags=["trades"])
app.include_router(metrics.router, prefix="/api", tags=["metrics"])
app.include_router(briefing.router, prefix="/api", tags=["briefing"])
app.include_router(citations.router, prefix="/api", tags=["citations"])
app.include_router(trace.router, prefix="/api", tags=["trace"])
app.include_router(chat.router, prefix="/api", tags=["chat"])
app.include_router(charts.router, prefix="/api", tags=["charts"])
app.include_router(drilldown.router, prefix="/api", tags=["drilldown"])
app.include_router(alerts.router, prefix="/api", tags=["alerts"])
app.include_router(links.router, prefix="/api", tags=["links"])


@app.get("/api/health")
def health():
    return {"status": "ok"}


# Static frontend (when built) — must be mounted last so /api/* takes precedence.
FRONTEND_DIR = os.path.join(os.path.dirname(__file__), "frontend", "dist")
if os.path.isdir(FRONTEND_DIR):
    app.mount("/assets", StaticFiles(directory=os.path.join(FRONTEND_DIR, "assets")), name="assets")

    @app.get("/{full_path:path}")
    async def spa(full_path: str):
        # Don't shadow API routes
        if full_path.startswith("api/"):
            return JSONResponse({"detail": "not found"}, status_code=404)
        index = os.path.join(FRONTEND_DIR, "index.html")
        if os.path.isfile(index):
            return FileResponse(index)
        return JSONResponse({"detail": "frontend not built"}, status_code=503)
else:
    log.warning("frontend/dist not found — only /api endpoints will respond. Run `npm run build` in frontend/.")
