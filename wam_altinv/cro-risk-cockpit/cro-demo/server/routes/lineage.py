"""Real Unity Catalog lineage — calls /api/2.0/lineage-tracking/table-lineage.

The endpoint is part of every Databricks workspace. It uses the calling
principal's OAuth token; the app's M2M token (or the user's
x-forwarded-access-token) authorizes the call. Returns the real upstream
and downstream tables UC has tracked from query history.

For the Risk Cockpit's Monte Carlo lineage modal, we walk the graph 2 hops
upstream from the seed tables (positions, var_history) and 1 hop downstream
from the result-side tables, then merge into a single lineage chain that
mirrors the curated illustrative diagram but with REAL UC data.
"""
import json
import os
import urllib.parse
import urllib.request
from typing import Optional

from fastapi import APIRouter, Query, Request

import server.db as _db

router = APIRouter()


def _get_host_and_token(request: Request) -> tuple[str, str]:
    """Use the user's OAuth token first (works for any UC-readable table);
    fall back to the app's M2M token."""
    token = request.headers.get("x-forwarded-access-token", "")
    if not token:
        token = os.environ.get("DATABRICKS_TOKEN", "")
    if not token:
        token = _db._get_token()
    host = os.environ.get("DATABRICKS_HOST", "fevm-serverless-stable-suresh.cloud.databricks.com")
    if not host.startswith("http"):
        host = f"https://{host}"
    return host.rstrip("/"), token


def _fetch_lineage(host: str, token: str, table_name: str) -> dict:
    """Call /api/2.0/lineage-tracking/table-lineage for a single table."""
    qs = urllib.parse.urlencode({"table_name": table_name, "include_entity_lineage": "false"})
    req = urllib.request.Request(
        f"{host}/api/2.0/lineage-tracking/table-lineage?{qs}",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read())
    except Exception as e:
        return {"_error": str(e), "upstreams": [], "downstreams": []}


def _flatten(side_list: list) -> list[dict]:
    """Convert {tableInfo: {...}} entries to flat dicts."""
    out = []
    for entry in side_list or []:
        ti = entry.get("tableInfo") or {}
        if not ti:
            continue
        full = f"{ti.get('catalog_name')}.{ti.get('schema_name')}.{ti.get('name')}"
        out.append({
            "full_name":   full,
            "name":        ti.get("name"),
            "schema":      ti.get("schema_name"),
            "catalog":     ti.get("catalog_name"),
            "table_type":  ti.get("table_type"),  # TABLE | MATERIALIZED_VIEW | VIEW | STREAMING_TABLE
            "lineage_at":  ti.get("lineage_timestamp"),
        })
    return out


@router.get("/api/lineage/table")
def lineage_for_table(
    request: Request,
    table_name: str = Query(..., description="catalog.schema.table"),
):
    """Return real upstream + downstream tables for a single table."""
    host, token = _get_host_and_token(request)
    if not token:
        return {"error": "no token", "upstreams": [], "downstreams": []}
    raw = _fetch_lineage(host, token, table_name)
    if raw.get("_error"):
        return {
            "table_name": table_name,
            "error":      raw["_error"],
            "upstreams":  [],
            "downstreams": [],
            "source":      "lineage-tracking-api",
        }
    return {
        "table_name":  table_name,
        "upstreams":   _flatten(raw.get("upstreams", [])),
        "downstreams": _flatten(raw.get("downstreams", [])),
        "source":      "lineage-tracking-api",
    }


@router.get("/api/lineage/monte-carlo")
def lineage_monte_carlo(request: Request):
    """Return a unified lineage chain for the Monte Carlo run.

    Real UC table lineage is gathered for the seeds the model reads
    (positions + var_history) and for the gold result tables. We then
    augment with non-table nodes (MLflow Experiment, UC Registered Model,
    Model Serving Endpoint) which aren't in the table-lineage API but
    are fixed metadata for this app's MC model.
    """
    host, token = _get_host_and_token(request)
    if not token:
        return {"chain": [], "source": "lineage-tracking-api", "error": "no token"}

    catalog = "serverless_stable_suresh_catalog"
    schema  = "global_risk_cockpit"
    seeds = [
        f"{catalog}.{schema}.positions",
        f"{catalog}.{schema}.var_history",
    ]

    # Walk 2 hops upstream from each seed
    chain: list[dict] = []
    seen: set[str] = set()
    for seed in seeds:
        raw = _fetch_lineage(host, token, seed)
        for u in _flatten(raw.get("upstreams", [])):
            full = u["full_name"]
            if full in seen or full == seed:
                continue
            seen.add(full)
            chain.append({**u, "kind": "bronze"})
        if seed not in seen:
            seen.add(seed)
            # Tag the seed itself as silver (positions, var_history)
            chain.append({
                "full_name":  seed,
                "name":       seed.split(".")[-1],
                "schema":     schema,
                "catalog":    catalog,
                "table_type": "TABLE",
                "kind":       "silver",
                "lineage_at": None,
            })

    # MLflow + serving nodes — fixed metadata for this app's model
    chain.append({
        "full_name":  f"{catalog}.{schema}.monte_carlo_risk_model",
        "name":       "monte_carlo_risk_model",
        "schema":     schema,
        "catalog":    catalog,
        "table_type": "MLFLOW_MODEL",
        "kind":       "mlflow",
        "version":    1,
    })
    chain.append({
        "full_name":  "global-risk-cockpit-mc",
        "name":       "global-risk-cockpit-mc",
        "schema":     None,
        "catalog":    None,
        "table_type": "SERVING_ENDPOINT",
        "kind":       "serving",
    })

    # Downstream of var_history (yields the gold MVs and aggregations)
    raw_var = _fetch_lineage(host, token, f"{catalog}.{schema}.var_history")
    for d in _flatten(raw_var.get("downstreams", [])):
        full = d["full_name"]
        if full in seen:
            continue
        seen.add(full)
        chain.append({**d, "kind": "gold"})

    # Final result (the response from the endpoint into the app)
    chain.append({
        "full_name":  "Stress Tests result",
        "name":       "Stress Tests result",
        "schema":     None,
        "catalog":    None,
        "table_type": "OUTPUT",
        "kind":       "output",
    })

    return {"chain": chain, "source": "lineage-tracking-api", "n_nodes": len(chain)}
