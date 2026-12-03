"""GLASS BOX -- the app exposes its own Databricks backend as navigable links.

Method principle 3: "single story, glass box into the backend." The sibling app
does this with a "Tech Stack" nav entry; this is the equivalent, plus the honest
NAV-provenance statement the Phase 0 gate required.
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import APIRouter

REPO = next((p for p in Path(__file__).resolve().parents
             if (p / "config" / "demo_config.py").exists()),
            Path(__file__).resolve().parents[3])
sys.path.insert(0, str(REPO))
from server.config import SCHEMA, PERIOD, glass_box_links   # noqa: E402
from server.sql_client import query                          # noqa: E402

router = APIRouter(tags=["glassbox"])

# The exact wording agreed in DATA_CONTRACT.md. True in BOTH environments -- we do
# not claim a live feed from the Fund Operations app while reading a local copy.
NAV_PROVENANCE = (
    "Fund NAV is owned and calculated by Fund Operations. This app consumes it, and "
    "every LP figure traces back to it. In this environment the Fund Operations "
    "tables are a faithful local copy; in the CFO Hub deployment they are the same "
    "governed tables the Fund Operations app publishes."
)


@router.get("/glassbox")
def glassbox():
    counts = query(f"""
        SELECT (SELECT COUNT(*) FROM {SCHEMA}.side_letter_chunks)        AS vector_chunks,
               (SELECT COUNT(*) FROM {SCHEMA}.audit_chain_of_custody)    AS audit_events,
               (SELECT COUNT(*) FROM {SCHEMA}.lp_capital_calls)          AS capital_calls,
               (SELECT COUNT(*) FROM {SCHEMA}.lp_distributions)          AS distributions
    """)
    return {
        "links": glass_box_links(),
        "counts": counts[0] if counts else {},
        "nav_provenance": NAV_PROVENANCE,
        "governed_functions": ["fn_dpi", "fn_rvpi", "fn_tvpi", "fn_moic", "fn_xirr"],
        "semantic_views": [
            "vw_lp_capital_account", "vw_lp_performance", "vw_lp_fee_reconciliation",
            "vw_lp_requirements_matrix", "vw_schedule_of_investments",
            "vw_lp_chain_of_custody", "vw_lp_expenses",
        ],
        "note": ("Metrics have ONE implementation: these UC functions. Genie, the "
                 "agents and this app all call them."),
    }


@router.get("/lineage/{account_id}")
def lineage(account_id: str):
    """Nodes + edges for the lineage DAG (rendered with @xyflow/react, as the
    sibling app does). Terminates in the fund-ops tables it consumes."""
    nodes = [
        {"id": "fundops_nav", "label": "fund_ops.nav_daily", "layer": "upstream"},
        {"id": "commitments", "label": "lp_commitments", "layer": "upstream"},
        {"id": "calls", "label": "lp_capital_calls", "layer": "generated"},
        {"id": "dists", "label": "lp_distributions", "layer": "generated"},
        {"id": "accounts", "label": "lp_capital_accounts", "layer": "generated"},
        {"id": "perf", "label": "lp_performance", "layer": "generated"},
        {"id": "fns", "label": "fn_dpi / fn_rvpi / fn_tvpi / fn_xirr", "layer": "governed"},
        {"id": "view", "label": "vw_lp_capital_account", "layer": "semantic"},
        {"id": "agents", "label": "4 agents + supervisor", "layer": "agent"},
        {"id": "artifact", "label": "report_artifacts", "layer": "output"},
        {"id": "audit", "label": "audit_chain_of_custody", "layer": "governance"},
    ]
    edges = [
        ("fundops_nav", "accounts"), ("commitments", "calls"), ("commitments", "dists"),
        ("calls", "accounts"), ("dists", "accounts"), ("accounts", "perf"),
        ("fns", "perf"), ("perf", "view"), ("accounts", "view"),
        ("view", "agents"), ("agents", "artifact"), ("agents", "audit"),
    ]
    return {"account_id": account_id,
            "nodes": nodes,
            "edges": [{"source": s, "target": t} for s, t in edges]}
