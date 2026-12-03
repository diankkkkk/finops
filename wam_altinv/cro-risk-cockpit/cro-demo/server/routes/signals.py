"""Risk Signals route — pre-calculated AI-driven alerts tied to portfolio impact.

Reads from the `risk_signals` Delta table. Production deployment would have a
Lakeflow Job generating these nightly from market events + position-level
DV01/CS01 lookup; the demo serves seeded rows.
"""
import json
from typing import Optional

from fastapi import APIRouter, Query

import server.db as _db

router = APIRouter()


@router.get("/api/signals")
def get_signals(
    fund_id: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),  # critical | warning | info
    limit: int = Query(20),
):
    """Return active risk signals, newest first."""
    where_parts = []
    params: dict = {}
    if fund_id:
        where_parts.append("fund_id = :fund_id")
        params["fund_id"] = fund_id
    if severity:
        where_parts.append("severity = :severity")
        params["severity"] = severity
    where = "WHERE " + " AND ".join(where_parts) if where_parts else ""

    try:
        rows = _db.sql(
            f"""
            SELECT signal_id, fund_id, signal_type, severity, headline,
                   source_event, source_kind,
                   calculated_impact_usd, impact_direction,
                   affected_positions, affected_count,
                   valid_at, generated_by, generated_at, acknowledged
            FROM risk_signals
            {where}
            ORDER BY
              CASE severity WHEN 'critical' THEN 1 WHEN 'warning' THEN 2 ELSE 3 END,
              generated_at DESC
            LIMIT {limit}
            """,
            params or None,
        )
        # Parse the JSON affected_positions column for each row
        for r in rows:
            ap = r.get("affected_positions")
            if isinstance(ap, str):
                try:
                    r["affected_positions"] = json.loads(ap)
                except Exception:
                    r["affected_positions"] = []
        return {"signals": rows}
    except Exception as e:
        print(f"[signals] live query failed: {e}")
        return {"signals": [], "error": str(e)}
