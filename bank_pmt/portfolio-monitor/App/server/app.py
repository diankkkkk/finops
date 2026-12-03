"""Ironshore Portfolio Monitor Hub - FastAPI backend."""

import os
import sys
import logging
from pathlib import Path

_server_dir = str(Path(__file__).resolve().parent)
if _server_dir not in sys.path:
    sys.path.insert(0, _server_dir)

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

env_path = Path(__file__).resolve().parent.parent / ".env.local"
if env_path.exists():
    load_dotenv(env_path)

# Remove deploy-only env vars that confuse the Databricks SDK
for _k in ("DATABRICKS_AUTH_TYPE", "DATABRICKS_CONFIG_PROFILE"):
    os.environ.pop(_k, None)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Ironshore Portfolio Monitor Hub", version="0.1.0")

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-portfolio-monitor", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    logger.warning("dbdemos tracker not enabled: %s", e)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from routers import portfolio, scoring, jobs, agent  # noqa: E402

app.include_router(portfolio.router)
app.include_router(scoring.router)
app.include_router(jobs.router)
app.include_router(agent.router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/debug")
def debug():
    import traceback
    from services import data_service

    info = {
        "host": data_service._host(),
        "warehouse_id": data_service._warehouse_id(),
        "catalog": data_service.CATALOG,
        "has_token": bool(data_service._token()),
    }
    try:
        rows = data_service.query("SELECT 1 AS test_col")
        info["query_test"] = "OK"
        info["query_result"] = rows
    except Exception as e:
        info["query_test"] = "FAILED"
        info["query_error"] = str(e)
        info["query_traceback"] = traceback.format_exc()
    return info


# Serve React static files in production
client_build = Path(__file__).resolve().parent.parent / "client" / "build"
client_public = Path(__file__).resolve().parent.parent / "client" / "public"
if client_build.exists():
    app.mount("/assets", StaticFiles(directory=str(client_build / "assets")), name="assets")

    if client_public.exists():
        for public_file in client_public.iterdir():
            if public_file.is_file():
                route_path = f"/{public_file.name}"

                async def serve_public_file(file_path: Path = public_file):
                    return FileResponse(str(file_path))

                app.add_api_route(route_path, serve_public_file, methods=["GET"], include_in_schema=False)

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        file_path = client_build / full_path
        if file_path.exists() and file_path.is_file():
            return FileResponse(str(file_path))
        return FileResponse(str(client_build / "index.html"))
