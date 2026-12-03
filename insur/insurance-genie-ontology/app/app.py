"""Acme Mutual P&C Genie Ontology demo — FastAPI backend.

Serves the React SPA and every ontology surface. Two things about this app are deliberate and worth
knowing before changing anything:

**It calls Databricks as the signed-in viewer, never as the app's service principal.** Databricks Apps
forwards the user's OAuth token in `X-Forwarded-Access-Token`; every SQL and Genie call uses it. That is
required for three reasons: the ABAC demo is only real if row filters and column masks apply to the
person looking at the screen (FR-7); Genie usage by *users* is free through 2026-01-31 while service
principal usage is billed (NFR-10); and an app that queries as a service principal shows every viewer
identical data, which is exactly the failure this demo argues against.

**Every route degrades rather than blanking.** A failed call returns the error and the SQL it attempted,
so the surface can render the failure next to whatever still works (NFR-02). No route raises past here.
"""
from __future__ import annotations

import asyncio
import functools
import logging
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from server import dbx, genie, ontology

app = FastAPI(title="Acme Mutual P&C — Genie Ontology")

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-insurance-genie-ontology", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    logging.getLogger(__name__).warning("dbdemos tracker not enabled: %s", e)

@app.on_event("startup")
async def _warm_on_startup():
    """Pre-run the canonical Ask-Genie A/B in the background using the service principal, so the first
    viewer to open that tab sees the result instantly instead of waiting ~15s for a live Genie call.
    Fire-and-forget; a failure here just means the tab falls back to on-demand Run live."""
    async def _go():
        tok = dbx.sp_bearer()
        if not tok:
            return
        try:
            await genie.ab_compare(tok, question=ontology.CENTRAL_QUESTION)
        except Exception:  # noqa: BLE001
            pass
    asyncio.create_task(_go())


FRONTEND_DIR = Path(__file__).parent / "frontend" / "dist"


def _token(req: Request) -> str:
    """The viewer's token inside Databricks Apps; the local profile's token otherwise.

    Falling back to the SDK locally is what lets the whole app be driven from a laptop during
    development without pretending to be a service principal in production.
    """
    fwd = req.headers.get("X-Forwarded-Access-Token")
    if fwd:
        return fwd
    from databricks.sdk import WorkspaceClient

    # No forwarded token (local dev, or a call path without the header): use the ambient SDK auth
    # chain. Inside a Databricks App that resolves to the app's service principal; locally it reads
    # DATABRICKS_CONFIG_PROFILE / env. Passing a hardcoded profil="default" breaks the in-container SP.
    profile = os.environ.get("DATABRICKS_CONFIG_PROFILE")
    w = WorkspaceClient(profile=profile) if profile else WorkspaceClient()
    auth = w.config.authenticate()
    return (auth or {}).get("Authorization", "").replace("Bearer ", "")


def _ok(payload: Any) -> JSONResponse:
    return JSONResponse(content=payload)


def _guard(fn):
    """Wrap a route so an unexpected exception becomes a rendered error, not a 500 white screen.

    `functools.wraps` is not cosmetic here: FastAPI builds each route's request model by inspecting the
    handler's SIGNATURE. Without it, the wrapper's (*args, **kwargs) becomes the signature and FastAPI
    demands query parameters literally named `args` and `kwargs` on every route.
    """
    @functools.wraps(fn)
    async def inner(*args, **kwargs):
        try:
            return await fn(*args, **kwargs)
        except Exception as exc:                                  # noqa: BLE001
            return JSONResponse(
                status_code=200,
                content={"error": f"{type(exc).__name__}: {exc}"[:400],
                         "hint": "The surface should render this message rather than blanking."},
            )
    return inner


# ----------------------------------------------------------------------------------- meta / identity

@app.get("/api/whoami")
@_guard
async def whoami(req: Request):
    """Who the backend is acting as. Surfaced in the UI because the ABAC demo depends on it."""
    token = _token(req)
    status, me = await dbx.api_get(token, "/api/2.0/preview/scim/v2/Me")
    forwarded = bool(req.headers.get("X-Forwarded-Access-Token"))
    # The Apps proxy sends the signed-in user's identity as headers, which needs no API call and no OAuth
    # scope. The SCIM lookup above can be refused for the viewer's scoped token (the app is granted only
    # the sql and genie scopes), so the header is the reliable source of the name and SCIM only adds the
    # display name when it is available.
    header_user = (req.headers.get("X-Forwarded-Email")
                   or req.headers.get("X-Forwarded-Preferred-Username")
                   or req.headers.get("X-Forwarded-User"))
    return _ok({
        "user": ((me or {}).get("userName") if status == 200 else None) or header_user,
        "display_name": (me or {}).get("displayName") if status == 200 else None,
        "acting_as": "viewer (forwarded OAuth token)" if forwarded else "local profile",
        "warehouse_id": dbx.WAREHOUSE_ID,
        "catalog": dbx.CATALOG,
        "schema": dbx.SCHEMA,
        "raw_prefix": dbx.RAW_PREFIX,
        "workspace_host": dbx.HOST,
        "synthetic_data_notice":
            "All figures are synthetic and illustrative. Not actuarial work product; reserve figures "
            "carry no actuarial opinion.",
    })


@app.get("/api/links")
@_guard
async def links(req: Request):
    """Deep links to the real workspace assets behind the demo (dashboard, tables, Genie Agents).

    The demo is a window onto things that exist in the product, so each surface can open them. A link is
    omitted rather than guessed when its asset is not known. Nothing workspace-specific is configured: the
    Genie Agents come from the agent registry and the dashboard from the asset registry, both written by
    the build job (notebooks 07 and 09), so the ids are found at run time.
    """
    from urllib.parse import quote

    token = _token(req)
    explore = f"{dbx.HOST}/explore/data/{quote(dbx.CATALOG, safe='')}/{quote(dbx.SCHEMA, safe='')}"
    reg = await genie.registry(token)
    agents = [
        {"title": a.get("agent_title"), "kind": a.get("agent_kind"),
         "url": dbx.ws_url(f"/genie/rooms/{quote(str(a['space_id']), safe='')}")}
        for a in reg.get("agents", []) if a.get("space_id")
    ]
    dash = await dbx.run_sql(
        token, f"SELECT asset_id FROM {dbx.FQ}.ontology_assets WHERE asset_kind = 'dashboard' LIMIT 1")
    dashboard_url = None
    if dash.ok and dash.rows and dash.rows[0].get("asset_id"):
        dashboard_url = dbx.ws_url(f"/dashboardsv3/{quote(str(dash.rows[0]['asset_id']), safe='')}/published")
    return _ok({
        "workspace_host": dbx.HOST,
        "schema_url": dbx.ws_url(f"/explore/data/{quote(dbx.CATALOG, safe='')}/{quote(dbx.SCHEMA, safe='')}"),
        "explore_base": explore,
        "dashboard_url": dashboard_url,
        "genie_one_url": dbx.ws_url("/one"),
        "agents": agents,
        "error": reg.get("error"),
    })


# -------------------------------------------------------------------------------- the demo surfaces

@app.get("/api/ladder")
@_guard
async def get_ladder(req: Request):
    """Nine rungs of ontology maturity, one question, live values at each."""
    return _ok(await ontology.ladder(_token(req)))


@app.get("/api/roulette")
@_guard
async def get_roulette(req: Request,
                       sub_lob: str | None = Query(default=None),
                       year: int | None = Query(default=None)):
    """Every loss-ratio basis for one segment — the cold open."""
    return _ok(await ontology.roulette(_token(req), sub_lob, year))


@app.get("/api/domains")
@_guard
async def get_domains(req: Request):
    return _ok(await ontology.domains(_token(req)))


@app.get("/api/metric-views")
@_guard
async def get_metric_views(req: Request):
    return _ok(await ontology.metric_views(_token(req)))


@app.get("/api/pages")
@_guard
async def get_pages(req: Request):
    return _ok(await ontology.pages(_token(req)))


@app.get("/api/trust")
@_guard
async def get_trust(req: Request):
    return _ok(await ontology.trust(_token(req)))


@app.get("/api/scorecard")
@_guard
async def get_scorecard(req: Request):
    return _ok(await ontology.scorecard(_token(req)))


@app.get("/api/architecture")
@_guard
async def get_architecture(req: Request):
    """Tables + layers + domain tags, FK edges, metric-view sources, and page references — the data
    behind the Background tab's detailed ER / architecture diagram."""
    return _ok(await ontology.architecture(_token(req)))


@app.get("/api/explainer/drift")
@_guard
async def get_drift(req: Request):
    """The four divergent BI-layer readings versus the one governed answer (U11's anchor visual)."""
    return _ok(await ontology.definition_drift(_token(req)))


# ------------------------------------------------------------------------------------- Genie A/B

@app.get("/api/agents")
@_guard
async def get_agents(req: Request):
    return _ok(await genie.registry(_token(req)))


@app.post("/api/genie/ask")
@_guard
async def genie_ask(req: Request):
    """Ask one agent one question. Returns the prose, the SQL, and any Page citation.

    The SQL is always returned, including on the ungoverned side. Showing the query an agent actually
    ran is the difference between demonstrating a system and asking an audience to trust one.
    """
    body = await req.json()
    return _ok(await genie.ask(
        _token(req),
        space_id=body.get("space_id"),
        question=body.get("question") or ontology.CENTRAL_QUESTION,
        conversation_id=body.get("conversation_id"),
    ))


@app.post("/api/genie/ab")
@_guard
async def genie_ab(req: Request):
    """The same question to the governed and the ungoverned agent, concurrently."""
    body = await req.json()
    return _ok(await genie.ab_compare(
        _token(req),
        question=body.get("question") or ontology.CENTRAL_QUESTION,
        cached_only=bool(body.get("cached_only")),
        force=bool(body.get("force")),
    ))


@app.post("/api/cache/clear")
@_guard
async def cache_clear(req: Request):
    """Drop cached results. Useful mid-demo after a data rebuild."""
    ontology.clear_cache()
    return _ok({"cleared": True})


# --------------------------------------------------------------------------------- warm-up / health

@app.get("/api/health")
@_guard
async def health(req: Request):
    """Confirms the warehouse answers. The runbook's pre-flight check hits this first."""
    res = await dbx.run_sql(_token(req), "SELECT 1 AS ok")
    return _ok({"warehouse_responding": res.ok, "elapsed_ms": res.elapsed_ms, "error": res.error})


@app.post("/api/warmup")
@_guard
async def warmup(req: Request):
    """Pre-compute every cached surface so the first interaction is not the slow one (NFR-01)."""
    token = _token(req)
    started = asyncio.get_event_loop().time()
    await asyncio.gather(
        ontology.ladder(token), ontology.roulette(token), ontology.domains(token),
        ontology.metric_views(token), ontology.pages(token), ontology.trust(token),
        ontology.scorecard(token), ontology.definition_drift(token), ontology.architecture(token),
        # Pre-run the canonical Ask-Genie A/B so that tab is instant in the demo (it is the slowest
        # surface — ~15s of live NL->SQL). This makes warmup take longer, but warmup runs ahead of time.
        genie.ab_compare(token, question=ontology.CENTRAL_QUESTION),
        return_exceptions=True,
    )
    return _ok({"warmed": True, "elapsed_ms": int((asyncio.get_event_loop().time() - started) * 1000)})


# ------------------------------------------------------------------------------------- static SPA

if FRONTEND_DIR.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def spa(full_path: str):
        # Anything not an API route falls through to the SPA so client-side routing works on reload.
        candidate = FRONTEND_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIR / "index.html")
else:
    @app.get("/")
    async def no_frontend():
        return JSONResponse({
            "status": "backend up, frontend not built",
            "build": "cd app/frontend && npm install && npm run build",
            "api": ["/api/whoami", "/api/ladder", "/api/roulette", "/api/domains",
                    "/api/metric-views", "/api/pages", "/api/trust", "/api/scorecard",
                    "/api/agents", "/api/explainer/drift", "/api/health"],
        })
