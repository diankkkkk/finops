"""Fund Operations Hub -- FastAPI entry point."""

import os
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from server.routes import router
from server.sql_client import execute_sql
from server.config import USE_LAKEBASE

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# Log environment info at startup
logger.info(f"DATABRICKS_APP_NAME: {os.environ.get('DATABRICKS_APP_NAME', 'not set')}")
logger.info(f"DATABRICKS_HOST: {os.environ.get('DATABRICKS_HOST', 'not set')}")
logger.info(f"DATABRICKS_WAREHOUSE_ID: {os.environ.get('DATABRICKS_WAREHOUSE_ID', 'not set')}")
logger.info(f"DATABRICKS_TOKEN set: {bool(os.environ.get('DATABRICKS_TOKEN'))}")
logger.info(f"DATABRICKS_CLIENT_ID set: {bool(os.environ.get('DATABRICKS_CLIENT_ID'))}")
logger.info(f"DATABRICKS_CLIENT_SECRET set: {bool(os.environ.get('DATABRICKS_CLIENT_SECRET'))}")
logger.info(f"USE_LAKEBASE: {USE_LAKEBASE}")

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize Lakebase pool and warm up SQL warehouse on startup — in parallel."""
    import asyncio

    async def init_lakebase():
        if USE_LAKEBASE:
            from server.lakebase_client import init_pool, is_available, execute_write
            await init_pool()
            if is_available():
                logger.info("Lakebase pool ready — using Lakebase for queries")
                # Idempotently ensure the feedback table exists. It is NOT part of
                # the UC→Lakebase sync (which drops non-UC tables), so we create it
                # here on startup. The app SP owns objects it creates in `public`.
                try:
                    await execute_write(
                        """CREATE TABLE IF NOT EXISTS feedback (
                               feedback_id BIGSERIAL PRIMARY KEY,
                               created_at TIMESTAMPTZ DEFAULT now(),
                               rating INT,
                               comment TEXT,
                               page_context TEXT,
                               user_email TEXT
                           )"""
                    )
                    logger.info("Feedback table ready")
                except Exception as e:
                    logger.warning(f"Could not ensure feedback table: {e}")
            else:
                logger.warning("Lakebase pool not available — falling back to SQL Warehouse")

    async def warmup_warehouse():
        logger.info("Warming up SQL warehouse...")
        try:
            await execute_sql("SELECT 1 AS warmup")
            logger.info("SQL warehouse warmup complete.")
        except Exception as e:
            logger.warning(f"SQL warehouse warmup failed (non-fatal): {e}")

    # Run both in parallel for faster startup
    await asyncio.gather(init_lakebase(), warmup_warehouse())

    # Warm the Unity Catalog metadata cache in the background so the first
    # visit to the Catalog/Lineage tabs is instant (queries are slow cold).
    async def warm_catalog():
        try:
            from server.routes.catalog import catalog_tables, catalog_lineage
            await asyncio.gather(catalog_tables(), catalog_lineage())
            logger.info("Catalog metadata cache warmed.")
        except Exception as e:
            logger.warning(f"Catalog warm failed (non-fatal): {e}")
    asyncio.create_task(warm_catalog())

    yield

    # Shutdown: close Lakebase pool
    if USE_LAKEBASE:
        from server.lakebase_client import close_pool
        await close_pool()


app = FastAPI(title="Fund Operations Hub", version="1.0.0", lifespan=lifespan)

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-cap-markets-buy-side-fund-ops", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    logging.getLogger(__name__).warning("dbdemos tracker not enabled: %s", e)


# Global error handler for API routes
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error on {request.url}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"error": str(exc)},
    )


# Middleware: set per-request query engine + AI model from headers
from server.routes import _query_engine
from server.routes._shared import _ai_model, AI_MODELS
from starlette.middleware.base import BaseHTTPMiddleware

class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # Query engine toggle
        engine = request.headers.get("X-Query-Engine", "lakebase").lower()
        engine_token = _query_engine.set(engine)
        # AI model toggle
        model = request.headers.get("X-AI-Model", "databricks-claude-sonnet-4-6")
        if model not in AI_MODELS:
            model = "databricks-claude-sonnet-4-6"
        model_token = _ai_model.set(model)
        try:
            response = await call_next(request)
            return response
        finally:
            _query_engine.reset(engine_token)
            _ai_model.reset(model_token)

app.add_middleware(RequestContextMiddleware)

# Register API routes
app.include_router(router)

# FINS Canada Demo Centre — usage telemetry (no-op unless DEMO_CENTRE_PGHOST set)
from demo_usage_telemetry import add_usage_telemetry
add_usage_telemetry(app)


# Serve React frontend (built assets)
frontend_dist = Path(__file__).parent / "frontend" / "dist"

if frontend_dist.exists():
    logger.info(f"Serving frontend from: {frontend_dist}")

    # Serve static assets (JS, CSS, images)
    assets_dir = frontend_dist / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    # Serve any other static files in dist root (favicon, etc.)
    @app.get("/vite.svg")
    async def vite_svg():
        f = frontend_dist / "vite.svg"
        if f.exists():
            return FileResponse(str(f))

    @app.get("/harbor-logo.svg")
    async def harbor_logo():
        f = frontend_dist / "harbor-logo.svg"
        if f.exists():
            return FileResponse(str(f), media_type="image/svg+xml")

    # SPA fallback -- serve index.html for all non-API routes
    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        # Don't catch API routes
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"error": "Not found"})
        return FileResponse(str(frontend_dist / "index.html"))
else:
    logger.warning(f"Frontend dist not found at: {frontend_dist}")

    @app.get("/")
    async def root():
        return {"message": "Fund Operations Hub API. Frontend not built yet."}


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
