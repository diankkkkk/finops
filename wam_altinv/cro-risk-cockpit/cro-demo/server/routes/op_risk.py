"""Operational Risk routes — loss events (Basel 7), KRIs, op risk capital,
plus AI-powered incident triage via AI Functions + Vector Search."""
from fastapi import APIRouter, Query
from pydantic import BaseModel
from typing import Optional
import server.db as _db

router = APIRouter()


VS_INDEX = "serverless_stable_suresh_catalog.global_risk_cockpit.op_loss_events_idx"
BASEL_TYPES = [
    "Internal Fraud",
    "External Fraud",
    "Employment Practices & Workplace Safety",
    "Clients, Products & Business Practices",
    "Damage to Physical Assets",
    "BCP & System Failures",
    "Execution, Delivery & Process Mgmt",
]
SEVERITIES = ["Minor", "Significant", "Major", "Catastrophic"]


def _empty_on_err(fn, default):
    try:
        return fn()
    except Exception as e:
        print(f"[op_risk] live query failed: {e}")
        return default


@router.get("/api/op-risk/loss-events")
def get_loss_events(
    days:           int  = Query(365),
    business_line:  Optional[str] = None,
    basel_type:     Optional[str] = None,
):
    def _live():
        clauses = [f"event_date >= date_sub(current_date(), {int(days)})"]
        if business_line: clauses.append(f"business_line = '{business_line}'")
        if basel_type:    clauses.append(f"basel_event_type = '{basel_type}'")
        where = " AND ".join(clauses)
        rows = _db.sql(
            f"""SELECT event_id, event_date, business_line, basel_event_type,
                       description, gross_loss_usd, recovery_usd, net_loss_usd,
                       severity, status, reported_to_regulator, root_cause
                FROM op_loss_events WHERE {where}
                ORDER BY event_date DESC, net_loss_usd DESC"""
        )
        return {"events": rows}
    return _empty_on_err(_live, {"events": []})


@router.get("/api/op-risk/loss-summary")
def get_loss_summary():
    """Roll-up by Basel 7 event type + business line for heatmap."""
    def _live():
        by_type = _db.sql(
            """SELECT basel_event_type, COUNT(*) AS n_events,
                      SUM(gross_loss_usd) AS gross, SUM(net_loss_usd) AS net
               FROM op_loss_events
               WHERE event_date >= date_sub(current_date(), 730)
               GROUP BY basel_event_type ORDER BY net DESC"""
        )
        by_bl = _db.sql(
            """SELECT business_line, COUNT(*) AS n_events,
                      SUM(gross_loss_usd) AS gross, SUM(net_loss_usd) AS net
               FROM op_loss_events
               WHERE event_date >= date_sub(current_date(), 730)
               GROUP BY business_line ORDER BY net DESC"""
        )
        heatmap = _db.sql(
            """SELECT business_line, basel_event_type, COUNT(*) AS n_events,
                      SUM(net_loss_usd) AS net
               FROM op_loss_events
               WHERE event_date >= date_sub(current_date(), 730)
               GROUP BY business_line, basel_event_type"""
        )
        return {"by_type": by_type, "by_business_line": by_bl, "heatmap": heatmap}
    return _empty_on_err(_live, {"by_type": [], "by_business_line": [], "heatmap": []})


@router.get("/api/op-risk/kris")
def get_kris():
    def _live():
        rows = _db.sql(
            """SELECT kri_id, kri_name, business_line, kri_category,
                      current_value, unit, threshold_amber, threshold_red,
                      trend_30d, breach_count_ytd, last_breach_date,
                      CASE
                        WHEN unit = 'percent' AND threshold_red < threshold_amber
                          THEN CASE WHEN current_value <= threshold_red THEN 'RED'
                                    WHEN current_value <= threshold_amber THEN 'AMBER'
                                    ELSE 'GREEN' END
                        ELSE CASE WHEN current_value >= threshold_red THEN 'RED'
                                  WHEN current_value >= threshold_amber THEN 'AMBER'
                                  ELSE 'GREEN' END
                      END AS status
               FROM key_risk_indicators
               ORDER BY CASE
                          WHEN unit = 'percent' AND threshold_red < threshold_amber
                            THEN CASE WHEN current_value <= threshold_red THEN 0
                                      WHEN current_value <= threshold_amber THEN 1 ELSE 2 END
                          ELSE CASE WHEN current_value >= threshold_red THEN 0
                                    WHEN current_value >= threshold_amber THEN 1 ELSE 2 END
                        END, breach_count_ytd DESC"""
        )
        return {"kris": rows}
    return _empty_on_err(_live, {"kris": []})


@router.get("/api/op-risk/capital")
def get_capital():
    def _live():
        rows = _db.sql(
            """SELECT business_line, calc_date, business_indicator_usd,
                      bia_capital_usd, loss_component_usd, ilm,
                      sma_capital_usd, rwa_op_risk_usd
               FROM op_risk_capital
               WHERE calc_date = (SELECT MAX(calc_date) FROM op_risk_capital)
               ORDER BY sma_capital_usd DESC"""
        )
        return {"by_business_line": rows}
    return _empty_on_err(_live, {"by_business_line": []})


# ── AI-powered incident triage ────────────────────────────────────────────────
# Combines Databricks AI Functions (ai_classify, ai_extract) with Vector Search
# over the historical op_loss_events corpus. End-to-end SQL — no Python ML code.

class IncidentRequest(BaseModel):
    description: str


@router.post("/api/op-risk/classify-incident")
def classify_incident(req: IncidentRequest):
    """Classify a new operational loss event narrative and find historical analogs.

    Pipeline (all in DBSQL):
      1. ai_classify() → Basel 7 event type + severity
      2. ai_extract() → structured root_cause / business_line / loss estimate
      3. VECTOR_SEARCH() over `op_loss_events_idx` for top-5 similar events
    """
    if not req.description or len(req.description.strip()) < 20:
        return {"error": "Description too short — provide at least 20 characters of narrative."}

    desc = req.description.replace("'", "''")
    basel_arr = "ARRAY(" + ",".join(f"'{t}'" for t in BASEL_TYPES) + ")"
    sev_arr = "ARRAY(" + ",".join(f"'{s}'" for s in SEVERITIES) + ")"

    def _classify():
        rows = _db.sql(
            f"""SELECT
                  ai_classify('{desc}', {basel_arr}) AS basel_event_type,
                  ai_classify('{desc}', {sev_arr})   AS severity,
                  ai_classify('{desc}', ARRAY('Open', 'In Progress', 'Litigation', 'Closed')) AS status_likely,
                  ai_extract('{desc}', ARRAY('root_cause', 'estimated_gross_loss_usd',
                                              'recovery_potential_pct', 'business_line')) AS extracted"""
        )
        return rows[0] if rows else {}

    def _similar():
        rows = _db.sql(
            f"""SELECT event_id, event_date, business_line, basel_event_type, severity,
                       net_loss_usd, description, root_cause, search_score
                FROM VECTOR_SEARCH(
                  index => '{VS_INDEX}',
                  query => '{desc}',
                  num_results => 5)
                ORDER BY search_score DESC"""
        )
        return rows

    classification = _empty_on_err(_classify, {})
    similar = _empty_on_err(_similar, [])

    return {
        "classification": classification,
        "similar_events": similar,
        "models_used": {
            "classify_model": "Foundation Models (AI Functions: ai_classify, ai_extract)",
            "embedding_model": "databricks-gte-large-en",
            "vector_index": VS_INDEX,
        },
    }


@router.get("/api/op-risk/similar-events")
def find_similar_events(q: str = Query(..., description="Query text"), n: int = Query(5)):
    """Standalone semantic search — no classification, just nearest neighbors."""
    if not q or len(q.strip()) < 5:
        return {"events": []}
    desc = q.replace("'", "''")

    def _live():
        rows = _db.sql(
            f"""SELECT event_id, event_date, business_line, basel_event_type, severity,
                       net_loss_usd, description, search_score
                FROM VECTOR_SEARCH(
                  index => '{VS_INDEX}',
                  query => '{desc}',
                  num_results => {int(n)})
                ORDER BY search_score DESC"""
        )
        return {"events": rows}
    return _empty_on_err(_live, {"events": []})
