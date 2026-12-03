"""Buy-Side CFO Demo Hub — FastAPI backend.

Serves the built React SPA and a small set of JSON endpoints. The hub is a launcher: its only
data is a governed `demo_registry` Unity Catalog table (which demos exist, their live app URLs,
status, and the Databricks products each showcases). Cards render from that table, so adding or
retiring a demo is a row change, not a code change.
"""
import logging
import os
from fastapi import FastAPI, Request, HTTPException
from starlette.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import db, config

app = FastAPI(title="Buy-Side CFO Demo Hub")

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    if os.environ.get("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-buy-side-cfo-hub", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    logging.getLogger(__name__).warning("dbdemos tracker not enabled: %s", e)

FRONTEND_DIST = os.path.join(os.path.dirname(__file__), "..", "frontend", "static")

# Fallback registry — used only if the UC table is unavailable, so the hub never renders blank
# (e.g. first boot before setup runs, or a warehouse hiccup). The table is the source of truth.
_FALLBACK_DEMOS = [
    {"slug": "cap-markets-buy-side-fund-ops", "card_no": 1,
     "title": "Fund Operations", "persona": "Fund Operations · COO",
     "tagline": "NAV, reconciliation & performance attribution",
     "description": "Real-time NAV, multi-custodian reconciliation, and performance attribution on "
                    "one governed dataset — breaks detected automatically and every number traceable "
                    "to its source.",
     "app_url": "", "status": "live",
     "powered_by": "Unity Catalog,Delta Lake,Lakeflow,AI/BI"},
    {"slug": "cap-markets-lp-reporting", "card_no": 2,
     "title": "LP / Investor Reporting", "persona": "Investor Relations · Fund Reporting",
     "tagline": "Governed, multi-agent LP investor letters",
     "description": "Bespoke, compliant LP letters generated from the same governed data that "
                    "produced the NAV — with full chain of custody from source to delivered "
                    "document, and no separate reconciliation.",
     "app_url": "", "status": "live",
     "powered_by": "Delta Sharing,Unity Catalog,Agent Bricks,Genie"},
    {"slug": "meridian-fpa-buy-side", "card_no": 3,
     "title": "FP&A & Forecasting", "persona": "FP&A · Finance",
     "tagline": "Explain every variance, forecast, and decide",
     "description": "Governed assumptions, live actuals, strategy-level unit economics, and "
                    "AI-driven forecasting and scenarios — variance to action in minutes, not a "
                    "multi-week close.",
     "app_url": "", "status": "live",
     "powered_by": "AI/BI,Genie,Delta Lake,Model Serving"},
]


@app.get("/api/health")
def health():
    return {"status": "ok", "catalog": config.CATALOG, "schema": config.SCHEMA, "is_app": config.IS_APP}


@app.get("/api/me")
def me(request: Request):
    """Signed-in Databricks user, from the Apps identity headers; demo persona fallback locally."""
    h = request.headers
    email = (h.get("x-forwarded-email") or h.get("x-forwarded-preferred-username")
             or h.get("x-forwarded-user") or "")
    name = h.get("x-forwarded-name") or _display_name(email)
    if not email:
        return {"name": "CFO Office", "email": None, "initials": "CF", "authenticated": False}
    initials = "".join(w[0] for w in name.split()[:2]).upper() or "CF"
    return {"name": name, "email": email, "initials": initials, "authenticated": True}


def _display_name(email: str) -> str:
    if not email or "@" not in email:
        return "CFO Office"
    parts = [p for p in email.split("@", 1)[0].replace("_", ".").replace("-", ".").split(".") if p]
    return " ".join(p.capitalize() for p in parts) or "CFO Office"


@app.get("/api/demos")
def demos():
    """The demo suite, from the governed registry table (falls back to the built-in list if the
    table isn't reachable). Each row is a card: title, tagline, live app URL, status, products."""
    rows = None
    try:
        rows = db.query(
            f"SELECT card_no, slug, title, persona, tagline, description, app_url, status, "
            f"powered_by FROM {config.fq('demo_registry')} ORDER BY card_no")
    except Exception:
        rows = None
    if not rows:
        rows = _FALLBACK_DEMOS
    demos = []
    for r in rows:
        pb = r.get("powered_by") or ""
        demos.append({
            "card_no": r.get("card_no"),
            "slug": r.get("slug"),
            "title": r.get("title"),
            "persona": r.get("persona"),
            "tagline": r.get("tagline"),
            "description": r.get("description"),
            "app_url": r.get("app_url") or "",
            "status": (r.get("status") or "live").lower(),
            "powered_by": [t.strip() for t in pb.split(",") if t.strip()],
        })
    return {"demos": demos, "source": "registry" if rows is not _FALLBACK_DEMOS else "fallback"}


@app.get("/api/workspace-links")
def workspace_links():
    """Deep-links into the Databricks assets behind the hub — the governed registry schema and
    the SQL editor — so a viewer can inspect what powers it."""
    host = config.host()
    links = []
    if host:
        cat, sch = config.CATALOG, config.SCHEMA
        links.append({"key": "uc_schema", "label": "Unity Catalog schema", "detail": f"{cat}.{sch}",
                      "url": f"{host}/explore/data/{cat}/{sch}",
                      "note": "The governed demo registry behind these cards."})
        links.append({"key": "sql_editor", "label": "Open in SQL editor", "detail": f"{cat}.{sch}",
                      "url": f"{host}/sql/editor", "note": "Query the registry directly."})
    return {"host": host, "links": links}


# --- static SPA -----------------------------------------------------------------------
if os.path.isdir(FRONTEND_DIST):
    app.mount("/assets", StaticFiles(directory=os.path.join(FRONTEND_DIST, "assets")), name="assets")


@app.get("/{full_path:path}")
def spa(full_path: str):
    index = os.path.join(FRONTEND_DIST, "index.html")
    if not os.path.isfile(index):
        raise HTTPException(status_code=404, detail="Frontend not built. Run `npm run build`.")
    return FileResponse(index)
