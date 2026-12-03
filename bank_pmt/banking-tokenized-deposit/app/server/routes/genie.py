from fastapi import APIRouter
from pydantic import BaseModel
from ..lakehouse import sql, f, i
from ..llm import answer_over_data
from ..config import GENIE_SPACE_ID, DEMO_DATE, get_workspace_host, get_workspace_client
from ..scenarios import SHOWCASE_QUESTIONS

router = APIRouter()


def _evidence_for(question: str) -> str:
    """Gather curated, grounded SQL evidence relevant to the question."""
    ql = question.lower()
    parts: list[str] = []

    if "0xsibosdemo001" in ql or "sibos" in ql or "acme" in ql:
        tx = sql("""SELECT transaction_id, rail, customer_name, amount, currency,
                    customer_risk, kyc_status, aml_risk_score, liquidity_impact,
                    reconciliation_status FROM gold.transaction_360
                    WHERE transaction_id = '0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f'""")
        parts.append(f"Transaction 360 (0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f): {tx}")
        rec = sql("""SELECT blockchain_status, core_status, reconciliation_status,
                     exception_value FROM gold.reconciliation_status
                     WHERE transaction_id = '0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f'""")
        parts.append(f"Reconciliation: {rec}")

    if "liquidity" in ql or "singapore" in ql or "new york" in ql or "fall" in ql:
        liq = sql(f"""SELECT bank_location, currency, tokenized_inflows, tokenized_outflows,
                      current_liquidity FROM gold.liquidity_positions
                      WHERE as_of_date = CAST('{DEMO_DATE}' AS DATE)
                        AND (tokenized_inflows > 0 OR tokenized_outflows > 0)
                      ORDER BY bank_location""")
        parts.append(f"Tokenized liquidity movement by location ({DEMO_DATE}): {liq}")

    if any(k in ql for k in ("suspicious", "aml", "alert", "nova", "risk", "critical", "fraud", "launder")):
        al = sql("""SELECT customer_name, aml_risk_score, risk_band, rules_triggered,
                    total_amount, rail_mix, cross_rail, narrative FROM gold.aml_alerts
                    WHERE risk_band = 'CRITICAL' ORDER BY aml_risk_score DESC LIMIT 5""")
        parts.append(f"Critical AML alerts: {al}")

    # Always include the executive snapshot as baseline context.
    m = sql(f"""SELECT tokenized_volume, traditional_volume, tokenized_txn_count,
                active_wallets, aml_alerts, critical_aml_alerts, recon_exceptions,
                reconciliation_rate FROM gold.executive_metrics
                WHERE metric_date = CAST('{DEMO_DATE}' AS DATE)""")
    parts.append(f"Executive snapshot ({DEMO_DATE}): {m}")

    if len(parts) <= 1:  # generic question — add a broad pack
        rails = sql("""SELECT rail, COUNT(*) n, SUM(amount) v FROM gold.transaction_360
                       GROUP BY rail ORDER BY v DESC""")
        parts.append(f"Volume by rail: {rails}")
        top = sql("""SELECT customer_name, aml_risk_score, risk_band FROM gold.aml_alerts
                     ORDER BY aml_risk_score DESC LIMIT 5""")
        parts.append(f"Top alerts: {top}")

    return "\n\n".join(parts)


def _try_genie(question: str):
    if not GENIE_SPACE_ID:
        return None
    try:
        w = get_workspace_client()
        res = w.genie.start_conversation_and_wait(GENIE_SPACE_ID, question)
        text = None
        if res and res.attachments:
            for att in res.attachments:
                if getattr(att, "text", None) and getattr(att.text, "content", None):
                    text = att.text.content
                    break
        return text
    except Exception:
        return None


class AskReq(BaseModel):
    question: str


@router.get("/genie/config")
def genie_config():
    url = None
    if GENIE_SPACE_ID:
        url = f"{get_workspace_host()}/genie/rooms/{GENIE_SPACE_ID}"
    return {
        "genie_configured": bool(GENIE_SPACE_ID),
        "genie_url": url,
        "showcase_questions": SHOWCASE_QUESTIONS,
    }


@router.post("/genie/ask")
def genie_ask(req: AskReq):
    q = (req.question or "").strip()
    if not q:
        return {"answer": "Please enter a question.", "source": "none"}

    genie_answer = _try_genie(q)
    if genie_answer:
        return {"answer": genie_answer, "source": "genie"}

    evidence = _evidence_for(q)
    answer = answer_over_data(q, evidence)
    return {"answer": answer, "source": "fallback"}
