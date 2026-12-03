"""App config -- resolves through the repo's single config surface.

CLAUDE.md rule 1: no catalog/schema literal here. The app reads env vars that
app.yml sets from DAB variables, with config/demo_config.py as the fallback so
local runs work without a bundle.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

def _find_root(start: Path) -> Path:
    """Locate the dir containing config/demo_config.py.

    The repo layout is app/server/config.py -> repo root is 3 up. The DEPLOYED
    layout is flat (app.py, server/, config/, lib/, agents/ all at the app root),
    where it is 2 up. Walking up rather than counting parents makes the same code
    correct in both.
    """
    for p in [start, *start.parents]:
        if (p / "config" / "demo_config.py").exists():
            return p
    return start


REPO = _find_root(Path(__file__).resolve().parent)
sys.path.insert(0, str(REPO))
from config.demo_config import CONFIG  # noqa: E402

WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID") or CONFIG.warehouse_id
SCHEMA = CONFIG.fq_schema
PERIOD = CONFIG.reporting_period
PERIOD_END = CONFIG.period_end
HERO_FUND = CONFIG.hero_fund_id
HERO_ACCOUNT = os.environ.get("LPR_HERO_ACCOUNT", f"{HERO_FUND}-LP02")
# LP07 (Concord Fund-of-Funds) is the comparison, not LP05: it differs from the
# hero on SIX dimensions (template custom_excel vs pdf_bespoke, fee basis
# committed_capital vs net_asset_value, no MFN, 100% catch-up, no co-invest
# rights, plus SFDR obligations). LP05 shares the hero's template and fee basis,
# which would make the side-by-side look similar and undercut the whole point.
COMPARE_ACCOUNT = os.environ.get("LPR_COMPARE_ACCOUNT", f"{HERO_FUND}-LP07")

# Lakebase is primary in the sibling app; we fall back to the SQL warehouse.
USE_LAKEBASE = os.environ.get("LPR_USE_LAKEBASE", "false").lower() == "true"

HOST = os.environ.get("DATABRICKS_HOST", "")

def workspace_url(path: str) -> str:
    h = HOST.rstrip("/")
    if h and not h.startswith("http"):
        h = f"https://{h}"
    return f"{h}/{path.lstrip('/')}" if h else ""

# Glass-box deep links (method principle 3: expose the backend)
def glass_box_links() -> dict:
    cat, sch = CONFIG.catalog, CONFIG.schema
    return {
        "unity_catalog_schema": workspace_url(f"explore/data/{cat}/{sch}"),
        "vector_index": workspace_url(f"explore/data/{cat}/{sch}/{CONFIG.vs_index}"),
        "audit_table": workspace_url(f"explore/data/{cat}/{sch}/audit_chain_of_custody"),
        "lineage": workspace_url(f"explore/data/{cat}/{sch}/vw_lp_chain_of_custody"),
        "warehouse": workspace_url(f"sql/warehouses/{WAREHOUSE_ID}"),
        # Option B: the fund-ops foundation (PRD 1) is a faithful copy materialized
        # into THIS schema, so the lineage terminus lives here, not in a separate
        # fund-ops schema. Point at our copy so the link resolves.
        "upstream_fund_ops": workspace_url(f"explore/data/{cat}/{sch}/nav_daily"),
    }
