"""AFC Suite — ERD viewer app.

Serves the data-model ERD as a Databricks App. The page is regenerated LIVE from the
contracts on every request via generate_ddl_erd_from_contracts.py, so it can never drift from the
single source of truth (data_model/contracts/*.yaml). No warehouse, Lakebase, or secret is
needed — this app only reads the contract files shipped alongside it.

Deployed with source_code_path = data_model/, so contracts/ and the generator sit next to this
file in the app root; we import the generator and point it at the colocated contracts.
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

APP_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_ROOT))
import generate_ddl_erd_from_contracts as generate  # noqa: E402 — colocated in data_model/

CONTRACTS_DIR = APP_ROOT / "contracts"

app = FastAPI(title="AFC Suite — Data Model ERD")

# Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
try:
    import os

    if os.getenv("DBDEMOS_TRACKER_DISABLED") != "1":
        from dbdemos_tracker import Tracker

        # Page loads only: not the API, health checks, MCP or files (paths with a dot).
        Tracker.add_tracker_fastapi(app, "fins-anti-financial-crime-suite", patterns=[r"^/(?!(api|mcp|health|healthz|ws)(/|$))(?!.*/(api|mcp|health|healthz|ws)(/|$))[^.]*$"])
except Exception as e:
    print(f"dbdemos tracker not enabled: {e}")


def render_erd() -> str:
    """Reload contracts and rebuild the ERD HTML. Fail loud — no cached stale page."""
    contracts = generate.load_contracts(CONTRACTS_DIR)
    tables = generate.all_tables(contracts)
    generate.validate(contracts, tables)
    return generate.emit_erd(contracts, tables)


@app.get("/", response_class=HTMLResponse)
def erd() -> HTMLResponse:
    return HTMLResponse(render_erd())


@app.get("/health", response_class=JSONResponse)
def health() -> JSONResponse:
    # Prove the contracts are readable and the ERD builds; surface the table count.
    contracts = generate.load_contracts(CONTRACTS_DIR)
    tables = generate.all_tables(contracts)
    return JSONResponse({"status": "ok", "tables": len(tables), "contracts": len(contracts)})
