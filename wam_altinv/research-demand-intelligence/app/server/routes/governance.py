"""Unity Catalog governance API — the entitled vs governed client view.

Shows, side by side, what the research desk sees on the account table (real
client names, all regions) versus what an un-entitled business-side principal
sees (PII masked to a stable pseudonym, rows desk-restricted to region = NAM).
The reduction and masking are enforced by Unity Catalog column-mask + row-filter
functions applied to the governed account table, not in the app.

Queries the demo schema via the StatementExecutionAPI (same pattern as demand.py).
"""
from fastapi import APIRouter

from ..config import UDP
from ..sql import run_query

router = APIRouter()

# Shared projection for both sides so the comparison is column-for-column.
_COLS = "account_id, client_name, segment, region, tier"

# A fixed, recognizable sample. A0001 (Meridian Capital) anchors the hero name;
# the rest are mixed regions so the entitled side visibly spans the full book.
_SAMPLE_IDS = "'A0001','A0061','A0062','A0063','A0064','A0065','A0066','A0067'"


@router.get("/governance")
def governance():
    """Entitled (DimAccount) vs governed business-side (dim_account_business).

    Returns a fixed 8-row sample for each side (column-for-column comparable),
    plus the full row counts so the UI can show the 160 -> 41 row-filter effect.
    """
    entitled = run_query(
        f"""
        SELECT {_COLS}
        FROM {UDP}.DimAccount
        WHERE account_id IN ({_SAMPLE_IDS})
        ORDER BY account_id
        """
    )
    business = run_query(
        f"""
        SELECT {_COLS}
        FROM {UDP}.dim_account_business
        ORDER BY account_id
        LIMIT 8
        """
    )
    entitled_count = run_query(f"SELECT COUNT(*) AS c FROM {UDP}.DimAccount")[0]["c"]
    business_count = run_query(
        f"SELECT COUNT(*) AS c FROM {UDP}.dim_account_business"
    )[0]["c"]

    return {
        "entitled": entitled,
        "business": business,
        "entitled_count": entitled_count,
        "business_count": business_count,
    }
