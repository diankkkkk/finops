"""SCENE 3 -- Multi-agent report assembly ("Art of the Possible").

Returns per-agent timings so the UI renders four lanes progressing CONCURRENTLY.
The claim is "parallel vs two weeks serial"; the timings are the evidence.
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import APIRouter

REPO = next((p for p in Path(__file__).resolve().parents
             if (p / "config" / "demo_config.py").exists()),
            Path(__file__).resolve().parents[3])
sys.path.insert(0, str(REPO))
from server.config import SCHEMA, PERIOD, HERO_ACCOUNT      # noqa: E402
from server.sql_client import query                          # noqa: E402

router = APIRouter(tags=["scene3"])


@router.post("/assemble/{account_id}")
def assemble(account_id: str):
    """Run the supervisor + four specialists. Real concurrency, real timings."""
    sys.path.insert(0, str(REPO))
    from agents.specialists import supervisor
    a = supervisor(account_id)
    return {
        "account_id": a.account_id,
        "fund_id": a.fund_id,
        "status": a.status,                       # draft_ready | requires_review
        "escalations": a.escalations,
        "wall_time_s": round(a.wall_time_s, 2),
        "serial_time_s": round(a.serial_time_s, 2),
        "speedup": round(a.speedup, 2),
        "agents": [{
            "agent": r.agent,
            "status": r.status,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
            "elapsed_s": round(r.elapsed_s, 2),
            "note": r.note,
            "finding": r.payload.get("finding"),
            "reason": r.payload.get("reason"),
        } for r in a.results],
        "events": [{"actor": e.actor, "action": e.action, "object_ref": e.object_ref,
                    "occurred_at": e.occurred_at, "model_version": e.model_version}
                   for e in a.events],
    }


@router.get("/side-letter/{account_id}")
def side_letter(account_id: str):
    """THE 'BEFORE/AFTER' BEAT: the raw side-letter document next to the structured
    terms extracted from it. One artifact, shown twice, makes the whole
    bespoke-does-not-scale argument visible instead of narrated."""
    doc = query(f"""SELECT side_letter_id, document_name, execution_date, page_count, document_text
                    FROM {SCHEMA}.lp_side_letters WHERE account_id = '{account_id}'""")
    terms = query(f"""SELECT term_key, term_value, source_clause, extraction_confidence
                      FROM {SCHEMA}.lp_side_letter_terms
                      WHERE account_id = '{account_id}' ORDER BY source_clause, term_key""")
    return {"document": doc[0] if doc else {}, "extracted_terms": terms}


@router.get("/schedule-of-investments/{fund_id}")
def soi(fund_id: str):
    """ILPA section 4."""
    return {"rows": query(f"""
        SELECT company_name, sector, geography, security_type, entry_date, status,
               ROUND(cost_usd, 2) cost_usd, ROUND(fair_value_usd, 2) fair_value_usd,
               ROUND(realized_proceeds_usd, 2) realized_proceeds_usd,
               ROUND(ownership_pct, 2) ownership_pct, ROUND(moic, 2) moic
        FROM {SCHEMA}.vw_schedule_of_investments
        WHERE fund_id = '{fund_id}' ORDER BY fair_value_usd DESC""")}
