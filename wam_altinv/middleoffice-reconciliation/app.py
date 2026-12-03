"""Middle-Office Reconciliation — Python FastAPI backend + React static frontend.

Serves the Vite-built React app as static files and provides JSON API endpoints
that mirror the backend.py query logic.
"""

import asyncio
import logging
import os
import sys
import time
from pathlib import Path

# backend.py is co-located in this app's source dir. Ensure this dir is on the
# path (Databricks Apps runs from a different cwd) and import it directly — no
# fragile fallback to the Dash app's directory.
sys.path.insert(0, str(Path(__file__).parent))
import backend as be
print("✓ Loaded backend.py")

from fastapi import FastAPI, HTTPException, Request, Body
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
import json

app = FastAPI()

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-middleoffice-reconciliation", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    logging.getLogger(__name__).warning("dbdemos tracker not enabled: %s", e)

# Gzip API + static responses. The data JSON is highly repetitive (short field
# names, enum-y values), so it compresses ~5-10x: the trade-map payload (up to
# ~5MB uncompressed at full book) drops to ~600KB and the blotter (~726KB) to
# ~80KB — the app's two heaviest responses. minimum_size skips the tiny ones.
#
# CRUCIAL: gzip must NOT touch the SSE stream — it buffers the whole response to
# compress it, which collapses token-by-token delivery into one dump at the end.
# So we scope GZip to skip the streaming endpoint (a thin ASGI shim that only
# activates the middleware for non-stream paths).
_gzip = GZipMiddleware(app, minimum_size=1024)

def _view_from_scope(scope):
    """Parse ?view= out of the raw ASGI query string (bytes), default 'live'."""
    from urllib.parse import parse_qs
    qs = parse_qs((scope.get("query_string") or b"").decode("latin-1"))
    return (qs.get("view") or ["live"])[0]

class _SelectiveGzip:
    """Route HTTP requests for the SSE stream straight to the app (no gzip, so it
    streams token-by-token); everything else goes through gzip. Non-HTTP scopes
    (lifespan/websocket) pass to the raw app so startup/shutdown still fire.

    ALSO sets the per-request recon view here (pure ASGI → same task/context as the
    endpoint, so the ContextVar propagates reliably; BaseHTTPMiddleware would run
    the endpoint in a different task and the set() wouldn't be seen). ?view=eod
    reads the FROZEN end-of-day snapshot; anything else reads the LIVE streaming
    schema. Each request runs in its own copied context, so this never leaks."""
    def __init__(self, app_, gz):
        self.app_ = app_; self.gz = gz
    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            try:
                be.set_view(_view_from_scope(scope))
            except Exception:
                pass
            if "next-best-action-stream" not in scope.get("path", ""):
                await self.gz(scope, receive, send)
            else:
                await self.app_(scope, receive, send)
        else:
            await self.app_(scope, receive, send)

app_asgi = _SelectiveGzip(app, _gzip)


@app.on_event("startup")
async def _thread_pool():
    """Endpoints hand blocking warehouse calls to asyncio.to_thread, so requests overlap
    instead of queueing on the event loop. The default pool on a 2-vCPU app is ~6
    threads, fewer than the ~9 reads a page load fires at once."""
    from concurrent.futures import ThreadPoolExecutor
    asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=16))


@app.on_event("startup")
async def _warm_boot():
    """Warm caches at boot in a background thread. In LIVE mode the app reads from
    Reyden per request (no snapshot), so we just seed the clock + wake the RT
    warehouse; in snapshot mode we build the in-memory book. Non-fatal either way."""
    import threading
    def _load():
        try:
            if not be:
                return
            if getattr(be, "SERVING_MODE", "live") == "live":
                # wake Reyden + seed the clock so the first user request is warm
                be.get_sim_clock()
                be._rt_query(f"SELECT 1 FROM {be.FQ_READ}.trade_recon_summary LIMIT 1")
            else:
                be._snapshot()
                be.get_sim_clock()
        except Exception as e:
            import sys
            print(f"[WARN] boot warm failed (will lazy-load): {e}", file=sys.stderr, flush=True)
    threading.Thread(target=_load, daemon=True).start()

@app.on_event("startup")
async def _live_feed():
    """Start the reaper that stops the pipeline and producer once no tab has the app open."""
    if be:
        be.start_live_reaper()

# Add CORS middleware to allow cross-origin requests from the React app
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins (Databricks Apps handles auth at ingress)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================================
# JSON API endpoints (mirror backend.py queries)
# ============================================================

@app.get("/data/health")
@app.get("/health")
@app.get("/kpis-health")
async def health(request: Request):
    """Health check - accessible from multiple paths to debug routing."""
    headers_str = "\n".join([f"{k}: {v}" for k, v in request.headers.items()])
    with open("/tmp/health-check.log", "a") as f:
        f.write(f"Health check called at {time.time()}\n")
        f.write(f"Headers:\n{headers_str}\n\n")
    return {"status": "ok", "timestamp": time.time()}

@app.get("/data/links")
async def get_links():
    """Deployment-resolved deep-links for the header (workspace + resource ids vary per
    deployment, so these are resolved at runtime, never hardcoded). Empty string = hide."""
    if not be:
        return {}
    try:
        return {"pipeline_url": be.get_pipeline_url(), "genie_tables": be.get_genie_tables(),
                "source_tables": be.get_source_tables(),
                "workflow_enabled": be.LAKEBASE_CONFIGURED}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/data/kpis")
async def get_kpis(as_of: str = None, status: str = None, asset_class: str = None,
                   search: str = None, pod: str = None, currency: str = None):
    """Return all KPIs: trades, reconciled, breaks, etc. With ?as_of= (an ISO ts
    or the sentinel 'now'), scoped to trades arrived by then (builds up 8am→close).
    Also accepts the same filters as the blotter (status/asset_class/pod/currency/
    search) so every filter drives the headline BANs too."""
    if not be:
        return {"error": "Backend not available"}
    try:
        result = await asyncio.to_thread(be.get_kpis,
            as_of=as_of,
            status_filter=status if status != "ALL" else None,
            asset_filter=asset_class if asset_class != "ALL" else None,
            search=search,
            pod_filter=pod if pod not in ("ALL", "") else None,
            currency_filter=currency if currency not in ("ALL", "", None) else None,
        )
        return result if result else {"debug": "get_kpis returned empty"}
    except Exception as e:
        import sys
        import traceback
        err_msg = f"[ERROR] get_kpis failed: {e}\n{traceback.format_exc()}"
        print(err_msg, file=sys.stderr, flush=True)
        return {"error": str(e), "traceback": traceback.format_exc()}

@app.get("/data/blotter")
async def get_blotter(status: str = None, asset_class: str = None, search: str = None,
                      pod: str = None, currency: str = None, as_of: str = None):
    """Trade blotter with optional filters (status, asset class, source pod, currency, search).
    ?as_of= scopes to trades arrived by then."""
    if not be:
        return {"error": "Backend not available"}
    try:
        return await asyncio.to_thread(be.get_blotter,
            status_filter=status if status != "ALL" else None,
            asset_filter=asset_class if asset_class != "ALL" else None,
            search=search,
            pod_filter=pod if pod not in ("ALL", "") else None,
            currency_filter=currency if currency not in ("ALL", "", None) else None,
            as_of=as_of,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/data/trade-map")
async def trade_map(as_of: str = None):
    """Compact all-trades feed for the Trade Map viz (id + status + group-by dims).
    ?as_of= scopes to trades arrived by then (map builds up with the clock)."""
    if not be:
        return {"error": "Backend not available"}
    try:
        return await asyncio.to_thread(be.get_trade_map, as_of=as_of)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/data/trade/{trade_id}")
async def get_trade_detail(trade_id: str):
    """Full trade detail bundle: trade metadata, checks, break detail, FIX messages,
    plus the 9th Settlement-Readiness check and the per-reason-code playbook
    (Owner / SLA / Executes-in chips) that the break-detail pane shows."""
    if not be:
        return {"error": "Backend not available"}
    try:
        bundle = await asyncio.to_thread(be.get_trade_bundle, trade_id)
        try:
            bundle["readiness"] = await asyncio.to_thread(be.get_trade_readiness, trade_id)
        except Exception:
            bundle["readiness"] = None
        try:
            bundle["playbook"] = await asyncio.to_thread(be.get_playbook)  # {reason_code: text} reference map
        except Exception:
            bundle["playbook"] = {}
        return bundle
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/data/anomaly-history")
async def get_anomaly_history(pod: str = None, as_of: str = None):
    """3-sigma control chart data (failure-rate history). With ?pod=, returns that
    pod's own per-pod daily series instead of the whole book. With ?as_of=, today's
    point reflects the intraday failure rate over trades arrived by then."""
    if not be:
        return {"error": "Backend not available"}
    try:
        return await asyncio.to_thread(be.get_anomaly_series, pod_filter=pod if pod not in ("ALL", "", None) else None, as_of=as_of)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/data/readiness-rail")
async def get_readiness_rail(pod: str = None, as_of: str = None):
    """Funding & inventory readiness. With ?pod=, re-scoped to that pod's trades.
    With ?as_of=, scoped to trades arrived by then."""
    if not be:
        return {"error": "Backend not available"}
    try:
        return await asyncio.to_thread(be.get_readiness_rail, pod_filter=pod, as_of=as_of)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/data/netting-summary")
async def get_netting_summary():
    """Net settlement obligations."""
    if not be:
        return {"error": "Backend not available"}
    try:
        return await asyncio.to_thread(be.get_netting_summary)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/data/pod-stats")
async def get_pod_stats(as_of: str = None):
    """Per-pod (source-pod) break-rate rollup for the multi-manager pod strip.
    ?as_of= scopes to trades arrived by then (distribution builds up)."""
    if not be:
        return {"error": "Backend not available"}
    try:
        return await asyncio.to_thread(be.get_pod_stats, as_of=as_of)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/data/next-best-action/{trade_id}/{domain}")
async def next_best_action(trade_id: str, domain: str):
    """AI-grounded next-best-action for a specific break (trade × domain).
    Assembles trade + check + break-detail server-side, then calls the FM."""
    if not be:
        return {"error": "Backend not available"}
    try:
        # Reuse the live trade bundle (RT/Reyden in live mode) instead of three
        # separate reads through the old Thrift connector on the original schema —
        # faster AND grounds the recommendation on the LIVE data the app shows.
        bundle = await asyncio.to_thread(be.get_trade_bundle, trade_id)
        trade = bundle.get("trade")
        check = next((c for c in bundle.get("checks", []) if c.get("domain") == domain), None)
        if not trade or not check:
            return {"action": None, "error": "trade/domain not found"}
        details = [d for d in bundle.get("break_detail", []) if d.get("domain") == domain]
        return {"action": await asyncio.to_thread(be.get_grounded_action, trade, check, details)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/data/next-best-action-stream/{trade_id}/{domain}")
async def next_best_action_stream(trade_id: str, domain: str):
    """Same AI recommendation, STREAMED as Server-Sent Events so the text renders
    token-by-token (<1s to first token vs ~4.5s to full text on Opus). Each SSE
    'data:' line carries one text delta; a final 'event: done' closes it. Falls
    back to a single 'data:' with the blocking result if streaming can't start."""
    if not be:
        raise HTTPException(status_code=503, detail="Backend not available")
    bundle = await asyncio.to_thread(be.get_trade_bundle, trade_id)
    trade = bundle.get("trade")
    check = next((c for c in bundle.get("checks", []) if c.get("domain") == domain), None)
    if not trade or not check:
        raise HTTPException(status_code=404, detail="trade/domain not found")
    details = [d for d in bundle.get("break_detail", []) if d.get("domain") == domain]

    def sse():
        import json as _j
        got = False
        try:
            for delta in be.stream_grounded_action(trade, check, details):
                got = True
                yield f"data: {_j.dumps(delta)}\n\n"
        except Exception as e:
            print(f"[WARN] NBA stream error: {e}", file=sys.stderr, flush=True)
        if not got:
            # streaming yielded nothing → fall back to the blocking generation
            try:
                txt = be.get_grounded_action(trade, check, details) or ""
                if txt:
                    yield f"data: {json.dumps(txt)}\n\n"
            except Exception:
                pass
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(sse(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

@app.get("/data/workflow/{trade_id}/{domain}")
async def get_workflow(trade_id: str, domain: str):
    """Get live workflow state for a break."""
    if not be:
        return {"error": "Backend not available"}
    try:
        return await asyncio.to_thread(be.get_workflow, trade_id, domain) or {}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/data/workflow/{trade_id}/{domain}")
async def update_workflow(trade_id: str, domain: str, status: str = None, owner: str = None):
    """Update workflow state (live write to Lakebase)."""
    if not be:
        return {"error": "Backend not available"}
    try:
        return await asyncio.to_thread(be.update_workflow, trade_id, domain, status=status, owner=owner) or {}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---- Remediation round-trip: mark a break remediated → event → pipeline → cleared ----
@app.get("/data/remediation-reason/{trade_id}/{domain}")
async def remediation_reason(trade_id: str, domain: str, order_id: str = None):
    """AI-prefilled, editable resolution note for the remediation box."""
    if not be:
        return {"error": "Backend not available"}
    try:
        return await asyncio.to_thread(be.suggest_remediation_reason, trade_id, domain, order_id=order_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/data/remediate/{trade_id}/{domain}")
async def remediate(request: Request, trade_id: str, domain: str, body: dict = Body(default={})):
    """Append a remediation event: the break clears once it bubbles through the
    pipeline into the `remediations` table (the app shows 'Remediating…' until then).
    The event is signed by the signed-in user (the Apps proxy forwards their email)."""
    if not be:
        return {"error": "Backend not available"}
    who = (body.get("remediated_by") or request.headers.get("x-forwarded-email")
           or request.headers.get("x-forwarded-preferred-username"))
    try:
        return await asyncio.to_thread(be.remediate_break, trade_id, domain,
                                  note=body.get("note"), kind=body.get("kind"),
                                  remediated_by=who)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/data/remediations/{trade_id}")
async def remediations_for_trade(trade_id: str):
    """Which domains of this trade have a remediation that has landed in the pipeline
    (so the UI can flip 'Remediating…' → 'Remediated ✓')."""
    if not be:
        return {"error": "Backend not available"}
    try:
        return await asyncio.to_thread(be.get_remediations_for_trade, trade_id) or {}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ============================================================
# Streaming ("Live" view): accelerated demo clock + live maturity
# ============================================================
@app.post("/data/live/heartbeat")
async def heartbeat():
    """Every open tab calls this: it keeps the pipeline and producer running while the
    app is in use and reports whether the live feed is up yet."""
    if not be:
        return {"managed": False}
    try:
        return await asyncio.to_thread(be.live_heartbeat)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/data/sim-clock")
async def sim_clock():
    """Current simulated clock + anchor fields (for the client-painted clock)."""
    try:
        return await asyncio.to_thread(be.get_sim_clock) or {}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# The /data/sim-clock/reset, /skip-to-close, and /pause endpoints were removed
# 2026-09-29. They drove the old fixed-day looped-replay model; the streaming clock is
# now derived from the data (max trade_ts) and ignores the anchor those wrote, so they
# were no-ops. GET /data/sim-clock (above) is still the live header clock.

@app.post("/data/admin/refresh-snapshot")
async def admin_refresh_snapshot():
    """Force-reload the in-memory book snapshot from the warehouse. Use after the
    underlying recon tables are regenerated so the app serves the new data without
    a redeploy."""
    try:
        return await asyncio.to_thread(be.reload_snapshot)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/data/ai-model")
async def ai_model_get():
    """Active FM endpoint + the LIVE list of pay-per-token chat models in this
    workspace (discovered from serving endpoints), for the admin selector."""
    try:
        models = await asyncio.to_thread(be.list_ai_models)
        return {"active": be.get_ai_model(),
                "models": [{"id": m[0], "label": m[1], "category": be._model_category(m[0])}
                           for m in models]}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/data/ai-model")
async def ai_model_set(model: str):
    """Set the active FM endpoint (admin selector)."""
    try:
        return {"active": await asyncio.to_thread(be.set_ai_model, model)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# ---- Genie: in-app natural-language Q&A over the recon data ----
from pydantic import BaseModel

class GenieAsk(BaseModel):
    question: str
    conversation_id: str | None = None

class GeniePoll(BaseModel):
    conversation_id: str
    message_id: str

@app.post("/data/genie/start")
async def genie_start(body: GenieAsk):
    """Kick off a Genie question and return {conversation_id, message_id} right
    away. The frontend then polls /data/genie/poll — questions can take 50s+,
    which would exceed the browser/ingress request timeout if we blocked here."""
    if not be:
        return {"error": "Backend not available"}
    try:
        return await asyncio.to_thread(be.genie_start, body.question, body.conversation_id)
    except Exception as e:
        import traceback
        return {"error": str(e), "traceback": traceback.format_exc()[:800]}

@app.post("/data/genie/poll")
async def genie_poll(body: GeniePoll):
    """Poll a Genie message once. Returns {status: pending|done|error, ...} with
    the flattened answer payload when done. Fast — safe to call every ~2s."""
    if not be:
        return {"error": "Backend not available"}
    try:
        return await asyncio.to_thread(be.genie_poll, body.conversation_id, body.message_id)
    except Exception as e:
        import traceback
        return {"status": "error", "error": str(e), "traceback": traceback.format_exc()[:800]}

@app.get("/data/source-query")
async def source_query(trade_id: str, domain: str):
    """Build a SQL-editor deep-link for "View source rows": upserts a reusable
    saved query with the SELECT behind this check for this trade and returns
    {url} pointing at /sql/editor/<id> (opens prefilled, one click from Run)."""
    if not be:
        return {"error": "Backend not available"}
    try:
        return await asyncio.to_thread(be.source_query_link, trade_id, domain)
    except Exception as e:
        import traceback
        return {"error": str(e), "traceback": traceback.format_exc()[:800]}

# ============================================================
# Serve static React build (AFTER all /api routes)
# ============================================================
dist_path = Path(__file__).parent / "dist"

@app.get("/")
async def serve_index():
    """Serve React index.html at the root."""
    index_path = dist_path / "index.html"
    if index_path.exists():
        return FileResponse(index_path, media_type="text/html")
    return {"error": "index.html not found"}

# Catch-all for static assets: the Databricks Apps proxy strips /assets/ prefix,
# so requests for /assets/index-XYZ.js arrive as /index-XYZ.js. This route serves
# those files from dist/ with correct content types.
@app.get("/{file_path:path}")
async def serve_static(file_path: str):
    """Serve static files from dist/ (catches assets after proxy rewrites /assets/)."""
    # Prevent directory traversal
    if ".." in file_path or file_path.startswith("/"):
        return {"error": "Invalid path"}

    # Resolve the request to a real file under dist/. Try the path as-is first,
    # then — critically — under dist/assets/. The Databricks Apps proxy rewrites
    # /assets/index-XYZ.js to /index-XYZ.js, so a bare bundle filename arrives
    # here and must map to dist/assets/index-XYZ.js. Without the assets/ fallback
    # the bundle is "not found" and we'd wrongly serve index.html AS javascript
    # (200 text/html) → the browser gets HTML where it expects JS → BLANK page.
    candidates = [dist_path / file_path]
    if "/" not in file_path:                      # bare filename (proxy stripped /assets/)
        candidates.append(dist_path / "assets" / file_path)

    file_full_path = None
    for cand in candidates:
        try:
            cand.resolve().relative_to(dist_path.resolve())   # stay within dist/
        except ValueError:
            continue
        if cand.exists() and cand.is_file():
            file_full_path = cand
            break

    if file_full_path is not None:
        # Infer content type based on extension
        suffix = file_full_path.suffix.lower()
        content_types = {
            '.js': 'application/javascript',
            '.css': 'text/css',
            '.json': 'application/json',
            '.html': 'text/html',
            '.svg': 'image/svg+xml',
            '.png': 'image/png',
            '.jpg': 'image/jpeg',
            '.gif': 'image/gif',
            '.woff': 'font/woff',
            '.woff2': 'font/woff2',
            '.ttf': 'font/ttf',
        }
        content_type = content_types.get(suffix, 'application/octet-stream')
        print(f"[DEBUG] Serving static: {file_path} ({suffix}) -> {file_full_path}")
        return FileResponse(file_full_path, media_type=content_type)

    # If not found in dist/, serve index.html (SPA fallback)
    index_path = dist_path / "index.html"
    if index_path.exists():
        print(f"[DEBUG] Fallback to index.html for: {file_path}")
        return FileResponse(index_path, media_type="text/html")

    return {"error": f"File not found: {file_path}"}

try:
    if dist_path.exists():
        print(f"✓ Found dist/ directory: {dist_path}")
        # Mount /assets as well for redundancy (in case proxy doesn't rewrite)
        app.mount("/assets", StaticFiles(directory=str(dist_path / "assets")), name="assets")
        print(f"✓ Mounted /assets -> {dist_path / 'assets'}")
    else:
        print(f"Warning: dist/ directory not found at {dist_path}")
except Exception as e:
    print(f"Error mounting static files: {e}")

if __name__ == "__main__":
    import uvicorn
    # Databricks Apps injects DATABRICKS_APP_PORT (fallback 8000).
    port = int(os.getenv("DATABRICKS_APP_PORT", os.getenv("PORT", "8000")))
    uvicorn.run(app, host="0.0.0.0", port=port)
