import os
import time
import threading
import urllib.request
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

from server.db import pool
from server.routes import (
    overview, payments, transaction360, aml, liquidity,
    reconciliation, genie, architecture, demo,
)


def _warmup():
    """Warm the SQL warehouse, then prefill the query cache via self-requests so the
    first real page load is fast instead of paying warehouse cold-start + query time."""
    from server.lakehouse import warm_warehouse
    for attempt in range(3):
        try:
            warm_warehouse()
            break
        except Exception as e:
            print(f"[warmup] warehouse warm attempt {attempt + 1} failed: {e}")
            time.sleep(3)
    # Prefill response/query cache by hitting our own read endpoints (best-effort).
    time.sleep(1)
    port = os.environ.get("DATABRICKS_APP_PORT") or os.environ.get("PORT") or "8000"
    for path in ("/api/overview", "/api/aml", "/api/liquidity", "/api/reconciliation", "/api/payments"):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=45).read()
        except Exception as e:
            print(f"[warmup] prefill {path} failed: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        pool.open(wait=True, timeout=30.0)
    except Exception as e:
        print(f"[startup] Lakebase pool open failed (operational state will be limited): {e}")
    threading.Thread(target=_warmup, daemon=True).start()
    yield
    try:
        pool.close()
    except Exception:
        pass


app = FastAPI(title="Atlas Global Bank — Tokenized Deposit Control Tower", lifespan=lifespan)

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-banking-tokenized-deposit", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    print(f"[startup] dbdemos tracker not enabled: {e}")

for r in (overview, payments, transaction360, aml, liquidity,
          reconciliation, genie, architecture, demo):
    app.include_router(r.router, prefix="/api")


@app.get("/api/health")
def health():
    return {"status": "ok", "app": "tokenized-deposit-control-tower"}


@app.exception_handler(Exception)
async def unhandled(request, exc):
    return JSONResponse(status_code=500, content={"error": str(exc)})


# ---- serve the React frontend ----
frontend_dir = os.path.join(os.path.dirname(__file__), "frontend", "dist")
if os.path.exists(frontend_dir):
    assets = os.path.join(frontend_dir, "assets")
    if os.path.exists(assets):
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}")
    async def spa(full_path: str):
        candidate = os.path.join(frontend_dir, full_path)
        if full_path and os.path.isfile(candidate):
            return FileResponse(candidate)
        return FileResponse(os.path.join(frontend_dir, "index.html"))
