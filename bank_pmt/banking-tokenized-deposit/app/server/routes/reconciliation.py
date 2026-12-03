from fastapi import APIRouter
from ..lakehouse import sql, f, i

router = APIRouter()

WINDOW = ("event_timestamp >= CAST('2026-08-16' AS DATE) "
          "AND event_timestamp < CAST('2026-09-16' AS DATE)")


@router.get("/reconciliation")
def reconciliation():
    dist = sql(f"""
        SELECT reconciliation_status AS status, COUNT(*) AS n,
               SUM(CASE WHEN reconciliation_status = 'MATCHED' THEN 0
                        ELSE exception_value END) AS exc_value
        FROM gold.reconciliation_status WHERE {WINDOW}
        GROUP BY reconciliation_status ORDER BY n DESC
    """)
    distribution = [{"status": r["status"], "count": i(r["n"]),
                     "exception_value": f(r["exc_value"])} for r in dist]

    total = sum(d["count"] for d in distribution)
    matched = next((d["count"] for d in distribution if d["status"] == "MATCHED"), 0)
    rate = (matched / total) if total else 0.0
    exc_total = sum(d["exception_value"] for d in distribution)

    exceptions = sql(f"""
        SELECT transaction_id, tx_hash, event_timestamp, amount, currency,
               blockchain_status, core_status, reconciliation_status, exception_value
        FROM gold.reconciliation_status
        WHERE {WINDOW} AND reconciliation_status <> 'MATCHED'
        ORDER BY exception_value DESC LIMIT 200
    """)
    exc_rows = [{
        "transaction_id": e["transaction_id"],
        "tx_hash": e["tx_hash"],
        "event_timestamp": e["event_timestamp"],
        "amount": f(e["amount"]),
        "currency": e["currency"],
        "blockchain_status": e["blockchain_status"],
        "core_status": e["core_status"],
        "reconciliation_status": e["reconciliation_status"],
        "exception_value": f(e["exception_value"]),
    } for e in exceptions]

    return {
        "distribution": distribution,
        "total": total,
        "matched": matched,
        "reconciliation_rate": rate,
        "exception_value_total": exc_total,
        "exceptions": exc_rows,
    }
