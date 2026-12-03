"""Semantic ontology for the treasury Gold layer.

Given the SQL Genie generated for an answer, we resolve which governed Unity
Catalog entities it touched and return their business definition + key measures,
so the app can show the "ontology" behind every Genie response.
"""
import os
import re
from typing import Optional

CATALOG = os.getenv("DATABRICKS_CATALOG", "bank_pmt")
SCHEMA = os.getenv("DATABRICKS_SCHEMA_CC", "cfo_banking_treasury")


def _workspace_host() -> str:
    """Workspace URL for deep links. Databricks Apps inject DATABRICKS_HOST;
    the default only applies when running fully standalone."""
    host = os.getenv("DATABRICKS_HOST", "https://fevm-fins-demo.cloud.databricks.com")
    if not host.startswith("http"):
        host = "https://" + host
    return host.rstrip("/")


_HOST = _workspace_host()

# entity (table) -> business definition. `derived_from` = upstream lineage.
ONTOLOGY = {
    "reg_capital_metrics": {
        "label": "Regulatory & Capital Metrics",
        "layer": "gold",
        "grain": "Current snapshot (1 row)",
        "description": "Headline liquidity & capital ratios for the bank.",
        "measures": ["lcr_pct", "nsfr_pct", "cet1_ratio_pct", "tier1_ratio_pct",
                     "total_capital_ratio_pct", "leverage_ratio_pct", "rwa_density_pct",
                     "uninsured_deposit_pct", "hqla_b", "total_deposits_b", "total_assets_b",
                     "nim_pct", "nii_12m_b"],
        "derived_from": ["fact_deposit", "fact_loan", "fact_security", "raw_funding", "raw_capital_structure"],
    },
    "loan_portfolio": {
        "label": "Loan Portfolio", "layer": "gold", "grain": "One row per loan type",
        "description": "Loan book by type with floating share, yield and risk weight.",
        "measures": ["balance_b", "pct_floating", "yield_pct", "risk_weight_pct"],
        "derived_from": ["fact_loan"],
    },
    "rwa_by_type": {
        "label": "Risk-Weighted Assets", "layer": "gold", "grain": "One row per risk type",
        "description": "RWA decomposed by credit / market / operational risk.",
        "measures": ["rwa_b"], "derived_from": ["fact_loan", "fact_security"],
    },
    "ccar_projection": {
        "label": "CCAR CET1 Projection", "layer": "gold", "grain": "Quarter × scenario",
        "description": "Nine-quarter CET1 path under supervisory scenarios.",
        "measures": ["cet1_pct"], "dimensions": ["quarter", "scenario"],
        "derived_from": ["reg_capital_metrics"],
    },
    "alco_limits": {
        "label": "ALCO Limit Utilization", "layer": "gold", "grain": "One row per limit",
        "description": "Risk-limit thresholds, current values, RAG status and owner.",
        "measures": ["utilization_pct"], "dimensions": ["limit_name", "status", "owner"],
        "derived_from": ["reg_capital_metrics"],
    },
    "funding_mix": {
        "label": "Funding Mix", "layer": "gold", "grain": "One row per funding source",
        "description": "Funding sources with balance and cost.",
        "measures": ["balance_b", "rate_pct"], "derived_from": ["fact_deposit", "raw_funding"],
    },
    "nii_sensitivity": {
        "label": "NII Rate Sensitivity", "layer": "gold", "grain": "One row per rate shock",
        "description": "12-month NII change under parallel rate shocks.",
        "measures": ["nii_change_b"], "dimensions": ["rate_shock"],
        "derived_from": ["fact_loan", "fact_deposit"],
    },
    "deposit_stability": {
        "label": "Deposit Stability", "layer": "gold", "grain": "One row per metric",
        "description": "Insured / uninsured / operational / core mix + concentration.",
        "measures": ["pct"], "dimensions": ["metric"], "derived_from": ["fact_deposit"],
    },
    "fact_deposit": {
        "label": "Deposit Subledger", "layer": "silver", "grain": "One row per account",
        "description": "Account-level deposit facts feeding the gold aggregates.",
        "measures": ["balance"], "dimensions": ["segment", "product", "is_insured"],
        "derived_from": ["raw_deposit_account"],
    },
    "fact_loan": {
        "label": "Loan Subledger", "layer": "silver", "grain": "One row per loan",
        "description": "Loan-level facts feeding the loan portfolio + RWA.",
        "measures": ["balance", "yield_pct"], "dimensions": ["loan_type", "is_floating"],
        "derived_from": ["raw_loan"],
    },
    "fact_security": {
        "label": "Securities", "layer": "silver", "grain": "One row per position",
        "description": "Investment positions with HQLA classification.",
        "measures": ["market_value", "hqla_factor"], "dimensions": ["asset_class", "hqla_level"],
        "derived_from": ["raw_security"],
    },
    # bronze source entities — used for lineage labels
    "raw_deposit_account": {"label": "Deposit accounts (source)", "layer": "bronze",
        "grain": "Generated subledger", "description": "Raw deposit subledger.", "measures": []},
    "raw_loan": {"label": "Loans (source)", "layer": "bronze", "grain": "Generated subledger",
        "description": "Raw loan subledger.", "measures": []},
    "raw_security": {"label": "Securities (source)", "layer": "bronze", "grain": "Generated positions",
        "description": "Raw securities positions.", "measures": []},
    "raw_funding": {"label": "Funding lines (source)", "layer": "bronze", "grain": "Wholesale funding",
        "description": "Wholesale funding + capital inputs.", "measures": []},
    "raw_capital_structure": {"label": "Capital structure (source)", "layer": "bronze",
        "grain": "Balance-sheet inputs", "description": "CET1 / AT1 / Tier 2 capital.", "measures": []},
}


def _table_url(name: str) -> str:
    return f"{_HOST}/explore/data/{CATALOG}/{SCHEMA}/{name}"


# --- real Unity Catalog lineage (from <schema>.lineage_edges), cached -----------
_LINEAGE_CACHE: Optional[dict] = None


def _load_real_lineage() -> dict:
    """target_table -> [{table, layer, url}] from the materialized UC lineage snapshot.
    Cached for the process; returns {} on any error so callers fall back to the curated map."""
    global _LINEAGE_CACHE
    if _LINEAGE_CACHE is not None:
        return _LINEAGE_CACHE
    edges: dict = {}
    try:
        import config
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient()
        r = w.statement_execution.execute_statement(
            warehouse_id=config.DATABRICKS_WAREHOUSE_ID,
            statement=f"SELECT target_table, source_table, source_layer FROM {CATALOG}.{SCHEMA}.lineage_edges",
            wait_timeout="30s",
        )
        for target, source, layer in (r.result.data_array or []):
            edges.setdefault(target, []).append(
                {"table": source, "label": ONTOLOGY.get(source, {}).get("label", source),
                 "layer": layer or ONTOLOGY.get(source, {}).get("layer", "bronze"), "url": _table_url(source)}
            )
    except Exception:
        edges = {}
    _LINEAGE_CACHE = edges
    return edges


def _lineage_for(name: str, meta: dict) -> tuple:
    """Return (lineage_list, source_flag). Prefer real UC lineage; fall back to curated map."""
    real = _load_real_lineage().get(name)
    if real:
        return sorted(real, key=lambda x: (x["layer"] != "gold", x["layer"] != "silver", x["table"])), "unity_catalog"
    curated = [
        {"table": up, "label": ONTOLOGY.get(up, {}).get("label", up),
         "layer": ONTOLOGY.get(up, {}).get("layer", "bronze"), "url": _table_url(up)}
        for up in meta.get("derived_from", [])
    ]
    return curated, "curated"


def ontology_for_sql(sql: Optional[str]) -> list:
    """Resolve the governed entities referenced by the generated SQL."""
    if not sql:
        return []
    lowered = sql.lower()
    out = []
    for name, meta in ONTOLOGY.items():
        if meta["layer"] == "bronze":
            continue  # bronze only surfaces as lineage, not a primary matched entity
        # match backticked or plain references, e.g. `treasury_cc`.`reg_capital_metrics`
        if re.search(rf"[.`\s]{re.escape(name)}[`\s(]", lowered) or lowered.endswith(name):
            lineage, lineage_source = _lineage_for(name, meta)
            out.append({
                "table": name,
                "fqn": f"{CATALOG}.{SCHEMA}.{name}",
                "url": _table_url(name),
                "column_base_url": _table_url(name),
                "label": meta["label"],
                "layer": meta["layer"],
                "grain": meta["grain"],
                "description": meta["description"],
                "measures": meta.get("measures", []),
                "dimensions": meta.get("dimensions", []),
                "lineage": lineage,
                "lineage_source": lineage_source,
            })
    return out
