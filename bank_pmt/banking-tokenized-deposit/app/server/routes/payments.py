from fastapi import APIRouter
from ..lakehouse import sql, f, i

router = APIRouter()


@router.get("/payments")
def tokenized_payments(limit: int = 200):
    rows = sql(f"""
        SELECT transaction_id, event_timestamp, customer_name, amount, currency,
               wallet, aml_risk_score, reconciliation_status, liquidity_impact
        FROM gold.transaction_360
        WHERE rail = 'TOKENIZED'
        ORDER BY amount DESC, event_timestamp DESC
        LIMIT {int(limit)}
    """)
    out = []
    for r in rows:
        out.append({
            "transaction_id": r["transaction_id"],
            "event_timestamp": r["event_timestamp"],
            "customer_name": r["customer_name"],
            "amount": f(r["amount"]),
            "currency": r["currency"],
            "wallet": r["wallet"],
            "aml_risk_score": i(r["aml_risk_score"]),
            "reconciliation_status": r["reconciliation_status"],
            "liquidity_impact": f(r["liquidity_impact"]),
            "showcase": r["transaction_id"] == "0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f",
        })
    total = sql("SELECT COUNT(*) n, SUM(amount) v FROM gold.transaction_360 WHERE rail='TOKENIZED'")[0]
    return {"rows": out, "total_count": i(total["n"]), "total_volume": f(total["v"])}
