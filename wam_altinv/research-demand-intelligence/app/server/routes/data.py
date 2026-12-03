"""Data API: alerts, covered grid, company deep-dive, draft notes."""
import json

from fastapi import APIRouter, HTTPException

from ..config import DEFAULT_ANALYST_ID, GOLD, SILVER
from ..sql import run_query

router = APIRouter()

# Columns the AI Functions scorecard exposes. Kept in one place so the
# /scorecard list endpoint and the per-company deep-dive stay in sync.
_SCORECARD_COLS = """
    company_id, ticker, company_name, sector, recommendation,
    management_tone, guidance_direction, top_risk, investment_thesis,
    leverage_concern, filing_sentiment, net_sell_streak,
    latest_net_flow_mm, material_flag_count, scored_ts
"""


@router.get("/scorecard")
def get_scorecard():
    """AI-derived coverage signals for the entire covered universe.

    One row per covered name, scored from SEC 10-K text via Databricks
    AI Functions (ai_query + ai_analyze_sentiment).
    """
    return run_query(
        f"""
        SELECT {_SCORECARD_COLS}
        FROM {GOLD}.coverage_scorecard
        ORDER BY ticker
        """
    )


@router.get("/alerts")
def get_alerts(demo: str = "market_research"):
    """High-severity hero alerts. payload (JSON string) is parsed to an object."""
    rows = run_query(
        f"""
        SELECT alert_id, demo, entity_id, entity_name, alert_type, severity,
               summary, payload, confidence, created_ts
        FROM {GOLD}.alerts
        WHERE demo = :demo
        ORDER BY CASE severity WHEN 'high' THEN 0 WHEN 'medium' THEN 1 ELSE 2 END,
                 confidence DESC
        """,
        parameters=[{"name": "demo", "value": demo, "type": "STRING"}],
    )
    for r in rows:
        if r.get("payload"):
            try:
                r["payload"] = json.loads(r["payload"])
            except (TypeError, ValueError):
                pass
    return rows


@router.get("/covered")
def get_covered(analyst_id: str = DEFAULT_ANALYST_ID):
    """Covered universe with signal chips. The requesting analyst's names sort first."""
    rows = run_query(
        f"""
        WITH mat AS (
            SELECT company_id,
                   COUNT(*) AS material_flag_count,
                   MAX(ABS(pct_change)) AS max_abs_pct_change
            FROM {GOLD}.materiality_flags
            WHERE ABS(pct_change) > materiality_threshold
            GROUP BY company_id
        ),
        flow AS (
            SELECT company_id, MAX(session_count) AS net_sell_streak
            FROM {GOLD}.internal_flow_signal
            GROUP BY company_id
        ),
        latest_flow AS (
            SELECT company_id, net_client_flow_mm AS latest_net_flow_mm
            FROM (
                SELECT company_id, net_client_flow_mm,
                       ROW_NUMBER() OVER (PARTITION BY company_id ORDER BY date DESC) rn
                FROM {GOLD}.internal_flow_signal
            ) WHERE rn = 1
        )
        SELECT cu.company_id, cu.ticker, cu.company_name, cu.analyst_id, cu.sector,
               cu.last_report_date, cu.recommendation,
               COALESCE(mat.material_flag_count, 0) AS material_flag_count,
               mat.max_abs_pct_change,
               COALESCE(flow.net_sell_streak, 0) AS net_sell_streak,
               lf.latest_net_flow_mm,
               CASE WHEN cu.analyst_id = :analyst THEN 1 ELSE 0 END AS is_mine
        FROM {GOLD}.covered_universe cu
        LEFT JOIN mat ON cu.company_id = mat.company_id
        LEFT JOIN flow ON cu.company_id = flow.company_id
        LEFT JOIN latest_flow lf ON cu.company_id = lf.company_id
        ORDER BY is_mine DESC,
                 COALESCE(mat.material_flag_count, 0) DESC,
                 COALESCE(flow.net_sell_streak, 0) DESC,
                 cu.ticker
        """,
        parameters=[{"name": "analyst", "value": analyst_id, "type": "STRING"}],
    )
    return rows


@router.get("/company/{company_id}")
def get_company(company_id: str):
    """Deep-dive bundle: profile, doc-intelligence, flow series, materiality flags."""
    profile = run_query(
        f"""
        SELECT company_id, ticker, company_name, analyst_id, sector,
               last_report_date, recommendation
        FROM {GOLD}.covered_universe WHERE company_id = :cid
        """,
        parameters=[{"name": "cid", "value": company_id, "type": "STRING"}],
    )
    if not profile:
        raise HTTPException(status_code=404, detail=f"Unknown company {company_id}")

    doc_intelligence = run_query(
        f"""
        SELECT company_id, kpi_name, finding, value, doc_title,
               paragraph_idx, source_excerpt
        FROM {GOLD}.doc_intelligence
        WHERE company_id = :cid
        ORDER BY doc_title, paragraph_idx
        """,
        parameters=[{"name": "cid", "value": company_id, "type": "STRING"}],
    )

    flow = run_query(
        f"""
        SELECT date, net_client_flow_mm, session_count
        FROM {GOLD}.internal_flow_signal
        WHERE company_id = :cid
        ORDER BY date DESC LIMIT 20
        """,
        parameters=[{"name": "cid", "value": company_id, "type": "STRING"}],
    )
    flow.reverse()  # chronological for charting

    materiality = run_query(
        f"""
        SELECT kpi_name, prior_quarter_value, current_value, pct_change,
               materiality_threshold,
               ABS(pct_change) > materiality_threshold AS is_material
        FROM {GOLD}.materiality_flags
        WHERE company_id = :cid
        ORDER BY ABS(pct_change) DESC
        """,
        parameters=[{"name": "cid", "value": company_id, "type": "STRING"}],
    )

    exposure = run_query(
        f"""
        SELECT e.client_id, cm.client_name, e.position_size_mm, e.direction, e.entry_date
        FROM {GOLD}.client_portfolio_exposure e
        LEFT JOIN {SILVER}.client_master cm ON e.client_id = cm.client_id
        WHERE e.company_id = :cid
        ORDER BY e.position_size_mm DESC
        """,
        parameters=[{"name": "cid", "value": company_id, "type": "STRING"}],
    )

    note = run_query(
        f"SELECT note_id FROM {GOLD}.draft_notes WHERE company_id = :cid LIMIT 1",
        parameters=[{"name": "cid", "value": company_id, "type": "STRING"}],
    )

    scorecard = run_query(
        f"""
        SELECT {_SCORECARD_COLS}
        FROM {GOLD}.coverage_scorecard
        WHERE company_id = :cid LIMIT 1
        """,
        parameters=[{"name": "cid", "value": company_id, "type": "STRING"}],
    )

    return {
        "profile": profile[0],
        "scorecard": scorecard[0] if scorecard else None,
        "doc_intelligence": doc_intelligence,
        "flow": flow,
        "materiality": materiality,
        "exposure": exposure,
        "draft_note_id": note[0]["note_id"] if note else None,
    }


@router.get("/note/{note_id}")
def get_note(note_id: str):
    """Pre-generated markdown research note."""
    rows = run_query(
        f"""
        SELECT note_id, company_id, analyst_id, title, body, created_ts
        FROM {GOLD}.draft_notes WHERE note_id = :nid LIMIT 1
        """,
        parameters=[{"name": "nid", "value": note_id, "type": "STRING"}],
    )
    if not rows:
        raise HTTPException(status_code=404, detail=f"Unknown note {note_id}")
    return rows[0]
