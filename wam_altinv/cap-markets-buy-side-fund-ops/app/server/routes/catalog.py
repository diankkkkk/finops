"""In-app Unity Catalog browser + Data Lineage: /catalog/*

Renders the governed data estate INSIDE the app (no Databricks link-out required):
  - /catalog/tables        -> tables & views in the demo schema (row counts, cols, descriptions)
  - /catalog/table/{name}  -> column list + a small preview
  - /catalog/lineage       -> source-system -> Delta table -> view -> NAV flow (nodes + edges)

Uses only SP-guaranteed access (SHOW TABLES / DESCRIBE / COUNT / SELECT on the demo
schema + the existing vw_nav_lineage) — no system.* dependency.
"""

import asyncio
import logging
from fastapi import APIRouter, Path
from server.routes._shared import run_query, FQ, _cache_get, _cache_set, safe_filter

logger = logging.getLogger(__name__)

router = APIRouter()

# Curated descriptions + object kind for the demo estate (governed data catalog).
CATALOG_META = {
    # Reference / dimension tables
    "custodians": ("table", "Global custodians (State Street, BNY Mellon, Northern Trust, Citco)"),
    "accounting_systems": ("table", "Fund accounting systems (Geneva, SimCorp, Charles River)"),
    "pricing_sources": ("table", "Market-data & evaluated pricing sources (Bloomberg, ICE, Markit…)"),
    "benchmarks": ("table", "Performance benchmarks (MSCI World, S&P 500, HFRI…)"),
    "funds": ("table", "Fund master — strategy, custodian, accounting system, PM, AUM"),
    "securities": ("table", "Security master — ticker, asset class, sector, pricing source"),
    # Facts
    "nav_daily": ("table", "Daily NAV per fund — internal vs custodian, diff bps, recon status"),
    "nav_components": ("table", "NAV decomposed into governed inputs, each tagged to its source system"),
    "positions": ("table", "Holdings snapshot — internal vs custodian valuation per security"),
    "recon_breaks": ("table", "Reconciliation exceptions — type, severity, AI classification, resolution"),
    "performance_attribution": ("table", "Monthly return decomposition by fund & sector (alloc/select/interaction)"),
    "security_attribution": ("table", "Security-level selection effect within each sector"),
    "fund_returns": ("table", "Monthly portfolio vs benchmark returns and active return"),
    "nav_pack": ("table", "Month-end NAV packs — final NAV, approval status, distribution"),
    "nav_pack_approvals": ("table", "Four-eyes approval records per NAV pack"),
    # Views
    "vw_fund_ops_summary": ("view", "Latest NAV by fund + open/resolved break counts + recon status"),
    "vw_break_queue": ("view", "Reconciliation breaks enriched with fund & custodian names"),
    "vw_nav_lineage": ("view", "NAV components joined to their resolved source-system names"),
    "vw_attribution_summary": ("view", "Attribution aggregated by fund / strategy / PM / period"),
    "vw_nav_trend": ("view", "Daily internal vs custodian NAV series per fund"),
}
KNOWN = set(CATALOG_META.keys())


@router.get("/catalog/tables")
async def catalog_tables():
    """List tables & views in the demo schema with row counts + column counts.

    Column counts come from a SINGLE information_schema query for the whole
    schema (not one DESCRIBE per object); row counts are one cheap COUNT(*) per
    object, all issued concurrently. Result is cached (and warmed on startup).
    """
    cached = _cache_get("catalog-tables")
    if cached:
        return cached

    # One query for every object's column count in the schema.
    async def col_counts() -> dict:
        try:
            rows = await run_query(
                "SELECT table_name, COUNT(*) AS c FROM information_schema.columns GROUP BY table_name",
                f"SELECT table_name, COUNT(*) AS c FROM {FQ.split('.')[0]}.information_schema.columns "
                f"WHERE table_schema = '{FQ.split('.')[1]}' GROUP BY table_name",
            )
            return {r["table_name"]: int(r["c"] or 0) for r in rows}
        except Exception as e:
            logger.warning(f"catalog column-count query failed: {e}")
            return {}

    async def row_count(name: str) -> tuple[str, int]:
        try:
            r = await run_query(f'SELECT COUNT(*) AS c FROM "{name}"', f"SELECT COUNT(*) AS c FROM {FQ}.{name}")
            return name, (int(r[0]["c"]) if r else 0)
        except Exception as e:
            logger.warning(f"catalog row-count failed for {name}: {e}")
            return name, 0

    cols_map, *rc_pairs = await asyncio.gather(
        col_counts(), *[row_count(n) for n in CATALOG_META]
    )
    rows_map = dict(rc_pairs)

    results = [
        {"name": n, "kind": CATALOG_META[n][0], "description": CATALOG_META[n][1],
         "row_count": rows_map.get(n, 0), "column_count": cols_map.get(n, 0)}
        for n in CATALOG_META
    ]
    tables = [r for r in results if r["kind"] == "table"]
    views = [r for r in results if r["kind"] == "view"]
    out = {"catalog_schema": FQ, "tables": tables, "views": views,
           "table_count": len(tables), "view_count": len(views)}
    _cache_set("catalog-tables", out)
    return out


@router.get("/catalog/table/{name}")
async def catalog_table(name: str = Path(...)):
    """Return column metadata + a small preview for one table/view."""
    if name not in KNOWN:
        return {"error": "unknown object"}
    cached = _cache_get(f"catalog-table-{name}")
    if cached:
        return cached
    kind, desc = CATALOG_META[name]

    # DESCRIBE + preview run concurrently instead of serially.
    cols, preview_rows = await asyncio.gather(
        run_query(f"DESCRIBE {name}", f"DESCRIBE TABLE {FQ}.{name}"),
        run_query(f"SELECT * FROM {name} LIMIT 25", f"SELECT * FROM {FQ}.{name} LIMIT 25"),
    )
    columns = []
    for r in cols:
        cname = r.get("col_name") or r.get("column_name")
        ctype = r.get("data_type") or r.get("col_type") or ""
        if cname and not str(cname).startswith("#") and str(cname).strip():
            columns.append({"name": cname, "type": ctype})

    preview = [{k: (str(v) if v is not None else None) for k, v in row.items()} for row in preview_rows]

    out = {"name": name, "kind": kind, "description": desc, "columns": columns, "preview": preview}
    _cache_set(f"catalog-table-{name}", out)
    return out


@router.get("/catalog/lineage")
async def catalog_lineage():
    """Return a source→Delta→view→NAV lineage graph (nodes + edges) plus the
    NAV-component source breakdown aggregated across funds."""
    cached = _cache_get("catalog-lineage")
    if cached:
        return cached

    # Aggregate NAV components by source system (from the existing lineage view).
    comp_rows = await run_query(
        """SELECT source_kind, source_name, component_name, SUM(value_usd) AS total
           FROM vw_nav_lineage
           WHERE as_of_date = (SELECT MAX(as_of_date) FROM vw_nav_lineage)
           GROUP BY source_kind, source_name, component_name ORDER BY source_kind, source_name""",
        f"""SELECT source_kind, source_name, component_name, SUM(value_usd) AS total
           FROM {FQ}.vw_nav_lineage
           WHERE as_of_date = (SELECT MAX(as_of_date) FROM {FQ}.vw_nav_lineage)
           GROUP BY source_kind, source_name, component_name ORDER BY source_kind, source_name""",
    )
    component_sources = [
        {"source_kind": r["source_kind"], "source_name": r["source_name"],
         "component_name": r["component_name"], "total_usd": float(r["total"] or 0)}
        for r in comp_rows
    ]

    # Curated lineage graph: layered nodes + edges (source → ingestion → delta → view → app).
    nodes = [
        {"id": "src_pricing", "layer": 0, "kind": "source", "label": "Pricing Sources", "detail": "Bloomberg BVAL · ICE · Markit"},
        {"id": "src_custodian", "layer": 0, "kind": "source", "label": "Custodian Feeds", "detail": "State Street · BNY · Northern Trust · Citco"},
        {"id": "src_accounting", "layer": 0, "kind": "source", "label": "Accounting Systems", "detail": "Geneva · SimCorp · Charles River"},
        {"id": "lakeflow", "layer": 1, "kind": "ingest", "label": "Lakeflow", "detail": "Overnight feed ingestion & streaming"},
        {"id": "positions", "layer": 2, "kind": "delta", "label": "positions", "detail": "Delta table"},
        {"id": "nav_components", "layer": 2, "kind": "delta", "label": "nav_components", "detail": "Delta table"},
        {"id": "nav_daily", "layer": 2, "kind": "delta", "label": "nav_daily", "detail": "Delta table"},
        {"id": "recon_breaks", "layer": 2, "kind": "delta", "label": "recon_breaks", "detail": "Delta table"},
        {"id": "vw_nav_lineage", "layer": 3, "kind": "view", "label": "vw_nav_lineage", "detail": "Governed view"},
        {"id": "vw_fund_ops_summary", "layer": 3, "kind": "view", "label": "vw_fund_ops_summary", "detail": "Governed view"},
        {"id": "nav", "layer": 4, "kind": "output", "label": "Displayed NAV", "detail": "Fund Operations Hub"},
    ]
    edges = [
        {"from": "src_pricing", "to": "lakeflow"}, {"from": "src_custodian", "to": "lakeflow"}, {"from": "src_accounting", "to": "lakeflow"},
        {"from": "lakeflow", "to": "positions"}, {"from": "lakeflow", "to": "nav_components"}, {"from": "lakeflow", "to": "recon_breaks"},
        {"from": "positions", "to": "nav_daily"}, {"from": "nav_components", "to": "nav_daily"},
        {"from": "nav_components", "to": "vw_nav_lineage"},
        {"from": "nav_daily", "to": "vw_fund_ops_summary"}, {"from": "recon_breaks", "to": "vw_fund_ops_summary"},
        {"from": "vw_nav_lineage", "to": "nav"}, {"from": "vw_fund_ops_summary", "to": "nav"},
    ]
    out = {"nodes": nodes, "edges": edges, "component_sources": component_sources,
           "governance": "Every hop is governed in Unity Catalog with full column-level lineage."}
    _cache_set("catalog-lineage", out)
    return out
