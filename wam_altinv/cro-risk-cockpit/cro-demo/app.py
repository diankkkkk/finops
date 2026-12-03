"""
Global Risk Cockpit — FastAPI entry point.
Serves the React frontend as static files and the /api/* routes.
"""
import logging
import os
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from server.db import get_pool, close_pool  # noqa: F401 (async shims for lifespan)
from server.routes import portfolio, risk, alerts, stress, news, chat, analytics, limits, backtesting, whatif, cio, prices, signals, trades, rates, lineage, liquidity, irrbb, regulatory, op_risk, capital, ccar, cro


async def _warehouse_keepalive(interval_sec: int = 270) -> None:
    """Background task: ping the SQL warehouse every ~4.5 min so it doesn't
    auto-stop. Eliminates the 5–15 s cold-start tax on the first chat/Genie
    query after an idle window. Serverless warehouses idle out after ~10 min
    by default; 270 s comfortably beats that.
    """
    import asyncio
    import server.db as _db_mod
    while True:
        await asyncio.sleep(interval_sec)
        try:
            # Synchronous call, but it's cheap (single `SELECT 1`).
            _db_mod.sql("SELECT 1 AS keepalive")
        except Exception as e:
            print(f"[keepalive] warehouse ping failed (will retry in {interval_sec}s): {e}")


async def _llama_keepalive(interval_sec: int = 270) -> None:
    """Background task: send a 1-token ping to the Llama 3.3 70B serving
    endpoint every ~4.5 min. Foundation Model APIs scale-to-zero when idle —
    the first invocation after a cold window pays a ~3–5 s warmup. A
    minimal periodic ping holds the replica warm at near-zero DBU cost
    (max_tokens=1, temperature=0).

    Uses the app SP token (M2M) since this runs outside of any user request.
    """
    import asyncio
    import os
    import requests as _req
    import server.db as _db_mod

    model = "databricks-meta-llama-3-3-70b-instruct"
    payload = {
        "messages": [{"role": "user", "content": "."}],
        "max_tokens": 1,
        "temperature": 0,
    }
    while True:
        await asyncio.sleep(interval_sec)
        try:
            token = _db_mod._get_token()
            if not token:
                token = os.environ.get("DATABRICKS_TOKEN", "")
            if not token:
                continue
            host = os.environ.get(
                "DATABRICKS_HOST",
                "fevm-serverless-stable-suresh.cloud.databricks.com",
            )
            if not host.startswith("http"):
                host = f"https://{host}"
            r = _req.post(
                f"{host.rstrip('/')}/serving-endpoints/{model}/invocations",
                headers={"Authorization": f"Bearer {token}",
                         "Content-Type": "application/json"},
                json=payload,
                timeout=15,
            )
            r.raise_for_status()
        except Exception as e:
            print(f"[keepalive] llama ping failed (will retry in {interval_sec}s): {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio
    import server.db as _db_mod
    # Always preload the mock store so per-request fallback works without a cold-start delay.
    import server.mock_store  # noqa: F401
    # Probe at startup, but DO NOT lock the app into mock mode for its lifetime.
    # Each route uses per-request try/except → live → mock fallback, so the app
    # auto-recovers as soon as the warehouse wakes up.
    _db_mod.IS_MOCK = False
    try:
        await get_pool()
        print("Databricks SQL warehouse reachable — serving live Delta Lake data.")
    except Exception as e:
        print(f"Warning: warehouse probe failed at startup ({e}); per-request fallback is enabled, "
              "the app will self-heal once the warehouse is reachable.")

    # Fire the warehouse + Llama keep-alive tasks so subsequent chats don't
    # cold-start. Both run every 270 s.
    keepalive_warehouse = asyncio.create_task(_warehouse_keepalive())
    keepalive_llama     = asyncio.create_task(_llama_keepalive())
    print("Keep-alive tasks started (warehouse + Llama, interval=270s).")

    try:
        yield
    finally:
        for t in (keepalive_warehouse, keepalive_llama):
            t.cancel()
            try:
                await t
            except (asyncio.CancelledError, Exception):
                pass
        await close_pool()


app = FastAPI(title="Global Risk Cockpit", lifespan=lifespan)

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-cro-risk-cockpit", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    logging.getLogger(__name__).warning("dbdemos tracker not enabled: %s", e)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Diagnostic endpoint — exposes Lakebase chat connectivity
@app.get("/api/_debug/chat")
async def debug_chat(request: Request):
    import os, time, uuid
    out = {
        "user_email": (
            request.headers.get("x-forwarded-email")
            or request.headers.get("x-forwarded-preferred-username")
            or "MISSING"
        ),
        "client_id_set": bool(os.environ.get("DATABRICKS_CLIENT_ID")),
    }
    try:
        from server import chat_store
        out["import_chat_store"] = "ok"
    except Exception as e:
        out["import_chat_store"] = f"FAIL: {type(e).__name__}: {e}"
        return out

    try:
        tok = chat_store._mint_credential()
        out["lakebase_credential"] = "obtained" if tok else "empty"
    except Exception as e:
        out["lakebase_credential"] = f"FAIL: {type(e).__name__}: {str(e)[:300]}"
        return out

    try:
        with chat_store._connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT current_user, current_database()")
            row = cur.fetchone()
            out["pg_current_user"] = row[0]
            out["pg_database"] = row[1]
    except Exception as e:
        out["pg_connect"] = f"FAIL: {type(e).__name__}: {str(e)[:400]}"
        return out

    try:
        test_conv = f"debug-{int(time.time())}-{uuid.uuid4().hex[:6]}"
        chat_store.ensure_conversation(test_conv, out["user_email"], "TEST_FUND")
        chat_store.save_message(test_conv, out["user_email"], "TEST_FUND", "user", "debug ping")
        out["save_message"] = "ok"
        msgs = chat_store.load_history(out["user_email"], test_conv)
        out["load_history_count"] = len(msgs)
    except Exception as e:
        out["save_message"] = f"FAIL: {type(e).__name__}: {str(e)[:400]}"
    return out


# Diagnostic endpoint — exposes auth + DB connectivity state
@app.get("/api/_debug/auth")
async def debug_auth():
    import os
    import server.db as _db_mod
    out = {
        "is_mock":          _db_mod.IS_MOCK,
        "host":             _db_mod._get_host(),
        "warehouse_id":     _db_mod.WAREHOUSE_ID,
        "env": {
            "DATABRICKS_HOST":          os.environ.get("DATABRICKS_HOST", ""),
            "DATABRICKS_CLIENT_ID":     "set" if os.environ.get("DATABRICKS_CLIENT_ID") else "missing",
            "DATABRICKS_CLIENT_SECRET": "set" if os.environ.get("DATABRICKS_CLIENT_SECRET") else "missing",
            "DATABRICKS_TOKEN":         "set" if os.environ.get("DATABRICKS_TOKEN") else "missing",
            "DATABRICKS_APP_PORT":      os.environ.get("DATABRICKS_APP_PORT", ""),
        },
    }
    # Try to get a token
    try:
        tok = _db_mod._get_token()
        out["token"] = "obtained" if tok else "empty"
        out["token_len"] = len(tok)
    except Exception as e:
        out["token"] = f"error: {e}"
    # Try a live probe
    try:
        rows = _db_mod.sql("SELECT COUNT(*) AS n FROM fund_metrics WHERE fund_id LIKE 'SCOTIA_%'")
        out["live_probe"] = "ok"
        out["scotia_funds_in_db"] = rows[0]["n"] if rows else 0
    except Exception as e:
        out["live_probe"] = f"error: {type(e).__name__}: {str(e)[:300]}"
    return out


# API routes
app.include_router(portfolio.router)
app.include_router(risk.router)
app.include_router(alerts.router)
app.include_router(stress.router)
app.include_router(news.router)
app.include_router(chat.router)
app.include_router(analytics.router)
app.include_router(limits.router)
app.include_router(backtesting.router)
app.include_router(whatif.router)
app.include_router(cio.router)
app.include_router(prices.router)
app.include_router(signals.router)
app.include_router(trades.router)
app.include_router(rates.router)
app.include_router(lineage.router)
app.include_router(liquidity.router)
app.include_router(irrbb.router)
app.include_router(regulatory.router)
app.include_router(op_risk.router)
app.include_router(capital.router)
app.include_router(ccar.router)
app.include_router(cro.router)

# React frontend — serve from frontend/dist after build
FRONTEND_DIST = Path(__file__).parent / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")

    @app.get("/")
    async def serve_index():
        return FileResponse(str(FRONTEND_DIST / "index.html"))

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            return {"detail": "Not found"}
        static_file = FRONTEND_DIST / full_path
        if static_file.exists() and static_file.is_file():
            return FileResponse(str(static_file))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
else:
    @app.get("/")
    async def root():
        return {
            "message": "Global Risk Cockpit API is running",
            "note": "Run 'cd frontend && npm run build' to serve the UI",
            "docs": "/docs",
        }


if __name__ == "__main__":
    port = int(os.environ.get("DATABRICKS_APP_PORT", os.environ.get("PORT", 8000)))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=False)
