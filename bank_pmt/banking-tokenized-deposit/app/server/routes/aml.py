from fastapi import APIRouter
from pydantic import BaseModel
from ..lakehouse import sql, f, i
from ..db import query
from ..llm import investigate_aml
from ..config import DEMO_DATE
from ..scenarios import NOVA_CHAIN

router = APIRouter()

NOVA_NAME = "Nova Shipping Ltd"


def _lakebase_case(customer_name: str):
    """Fetch the seeded Lakebase case + notes for a customer. Degrades gracefully."""
    try:
        cn = customer_name.replace("'", "''")
        cases = query(
            "SELECT case_id, alert_id, customer_id, customer_name, status, priority, "
            "risk_score, assigned_to, created_at FROM aml_cases "
            "WHERE customer_name = %s ORDER BY created_at LIMIT 1", (customer_name,)
        )
        if not cases:
            return {"available": True, "case": None, "notes": []}
        case = cases[0]
        notes = query(
            "SELECT note_id, author, note, created_at FROM aml_case_notes "
            "WHERE case_id = %s ORDER BY note_id", (case["case_id"],)
        )
        return {"available": True, "case": case, "notes": notes}
    except Exception as e:
        return {"available": False, "error": str(e), "case": None, "notes": []}


@router.get("/aml")
def aml_center():
    bands = sql("""
        SELECT risk_band, COUNT(*) AS n
        FROM gold.customer_risk_360 GROUP BY risk_band
    """)
    band_map = {r["risk_band"]: i(r["n"]) for r in bands}

    alerts = sql(f"""
        SELECT alert_id, customer_id, customer_name, event_timestamp, aml_risk_score,
               risk_band, rules_triggered, total_amount, rail_mix, cross_rail,
               transaction_ids, narrative
        FROM gold.aml_alerts
        WHERE event_timestamp >= CAST('2026-08-16' AS DATE)
          AND event_timestamp < CAST('2026-09-16' AS DATE)
        ORDER BY CASE risk_band WHEN 'CRITICAL' THEN 1 WHEN 'HIGH' THEN 2
                 WHEN 'MEDIUM' THEN 3 ELSE 4 END, aml_risk_score DESC
    """)
    queue = [{
        "alert_id": a["alert_id"],
        "customer_id": a["customer_id"],
        "customer_name": a["customer_name"],
        "event_timestamp": a["event_timestamp"],
        "aml_risk_score": i(a["aml_risk_score"]),
        "risk_band": a["risk_band"],
        "rules_triggered": (a["rules_triggered"] or "").split(","),
        "total_amount": f(a["total_amount"]),
        "rail_mix": a["rail_mix"],
        "cross_rail": str(a["cross_rail"]).lower() == "true",
        "narrative": a["narrative"],
        "is_nova": a["customer_name"] == NOVA_NAME,
    } for a in alerts]

    nova = next((q for q in queue if q["is_nova"]), None)

    return {
        "bands": {
            "CRITICAL": band_map.get("CRITICAL", 0),
            "HIGH": band_map.get("HIGH", 0),
            "MEDIUM": band_map.get("MEDIUM", 0),
            "LOW": band_map.get("LOW", 0),
        },
        "queue": queue,
        "nova": nova,
        "nova_chain": NOVA_CHAIN,
        "nova_case": _lakebase_case(NOVA_NAME),
    }


class InvestigateReq(BaseModel):
    alert_id: str | None = None
    customer_name: str = NOVA_NAME


@router.post("/aml/investigate")
def aml_investigate(req: InvestigateReq):
    name = (req.customer_name or NOVA_NAME).replace("'", "''")
    a = sql(f"""
        SELECT customer_name, aml_risk_score, risk_band, rules_triggered,
               total_amount, rail_mix, cross_rail, narrative
        FROM gold.aml_alerts WHERE customer_name = '{name}'
        ORDER BY aml_risk_score DESC LIMIT 1
    """)
    if not a:
        return {"summary": "No alert found for this customer.", "grounded_on": {}}
    a = a[0]

    cr = sql(f"""
        SELECT elapsed_minutes, tokenized_amount, traditional_amount, total_amount,
               wallet_count, rails_used
        FROM gold.cross_rail_activity WHERE customer_name = '{name}' LIMIT 1
    """)
    cr = cr[0] if cr else {}

    score = i(a["aml_risk_score"])
    total = f(a["total_amount"])
    rules = a["rules_triggered"]
    chain_txt = "\n".join(
        f"  {c['seq']}. {c['time']} {c['rail']}: {c['from']} -> {c['to']} ${c['amount']:,} ({c['note']})"
        for c in NOVA_CHAIN
    ) if req.customer_name == NOVA_NAME else "(chain detail available for the scripted Nova scenario only)"

    facts = (
        f"Customer: {a['customer_name']}\n"
        f"Composite AML score: {score} (band {a['risk_band']})\n"
        f"Rules triggered: {rules}\n"
        f"Total amount moved: ${total:,.0f}\n"
        f"Rail mix: {a['rail_mix']} (cross-rail: {str(a['cross_rail']).lower()})\n"
        f"Window elapsed minutes: {cr.get('elapsed_minutes','n/a')}; wallets involved (scripted): 3\n"
        f"Tokenized amount: ${f(cr.get('tokenized_amount')):,.0f}; traditional amount: ${f(cr.get('traditional_amount')):,.0f}\n"
        f"Deterministic rule engine narrative: {a['narrative']}\n"
        f"Scripted movement chain:\n{chain_txt}"
    )
    summary = investigate_aml(facts)
    return {
        "summary": summary,
        "grounded_on": {
            "customer_name": a["customer_name"],
            "aml_risk_score": score,
            "risk_band": a["risk_band"],
            "total_amount": total,
            "rail_mix": a["rail_mix"],
            "rules_triggered": (rules or "").split(","),
        },
    }
