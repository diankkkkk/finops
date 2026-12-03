from fastapi import APIRouter, HTTPException
from ..lakehouse import sql, f, i
from ..config import DEMO_DATE

router = APIRouter()


def _band(score: int) -> str:
    if score < 30:
        return "LOW"
    if score < 60:
        return "MEDIUM"
    if score < 80:
        return "HIGH"
    return "CRITICAL"


@router.get("/transaction360/{transaction_id}")
def transaction_360(transaction_id: str):
    tid = transaction_id.replace("'", "''")
    tx = sql(f"""
        SELECT transaction_id, event_timestamp, rail, customer_id, customer_name,
               counterparty, amount, currency, wallet, account,
               source_country, destination_country, customer_risk, kyc_status,
               aml_risk_score, sanctions_score, liquidity_impact, reconciliation_status
        FROM gold.transaction_360 WHERE transaction_id = '{tid}' LIMIT 1
    """)
    if not tx:
        raise HTTPException(status_code=404, detail=f"Transaction {transaction_id} not found")
    tx = tx[0]
    score = i(tx["aml_risk_score"])
    cust_id = (tx["customer_id"] or "").replace("'", "''")

    # Customer risk roll-up
    cust = sql(f"""
        SELECT customer_id, customer_name, country, risk_rating, kyc_status,
               aml_risk_score, risk_band, alert_count, critical_alert_count,
               cross_rail_flag, txn_count_30d, total_volume_30d
        FROM gold.customer_risk_360 WHERE customer_id = '{cust_id}' LIMIT 1
    """)
    cust = cust[0] if cust else {}

    # Reconciliation
    rec = sql(f"""
        SELECT transaction_id, tx_hash, payment_id, blockchain_status, core_status,
               reconciliation_status, exception_value
        FROM gold.reconciliation_status WHERE transaction_id = '{tid}' LIMIT 1
    """)
    rec = rec[0] if rec else {}
    core_status = rec.get("core_status")
    if not core_status and (rec.get("reconciliation_status") == "MATCHED"):
        core_status = "POSTED"

    # Tokenized liquidity movement on the demo date. Isolate the legs whose net
    # tokenized movement matches this transaction's amount+currency (the "Acme effect");
    # fall back to any tokenized-moving position in the same currency.
    amount = f(tx["amount"])
    ccy = (tx["currency"] or "").replace("'", "''")
    liq_all = sql(f"""
        SELECT bank_location, currency, tokenized_inflows, tokenized_outflows,
               current_liquidity, forecast_liquidity
        FROM gold.liquidity_positions
        WHERE as_of_date = CAST('{DEMO_DATE}' AS DATE)
          AND currency = '{ccy}'
          AND (tokenized_inflows > 0 OR tokenized_outflows > 0)
        ORDER BY bank_location
    """)

    def _net(r):
        return f(r["tokenized_inflows"]) - f(r["tokenized_outflows"])

    matched = [r for r in liq_all if amount and abs(abs(_net(r)) - amount) <= max(1.0, amount * 0.001)]
    liq = matched if matched else liq_all

    return {
        "transaction": {
            "transaction_id": tx["transaction_id"],
            "event_timestamp": tx["event_timestamp"],
            "rail": tx["rail"],
            "customer_name": tx["customer_name"],
            "counterparty": tx["counterparty"],
            "amount": f(tx["amount"]),
            "currency": tx["currency"],
            "wallet": tx["wallet"],
            "account": tx["account"],
            "source_country": tx["source_country"],
            "destination_country": tx["destination_country"],
            "customer_risk": tx["customer_risk"],
            "kyc_status": tx["kyc_status"],
            "aml_risk_score": score,
            "aml_band": _band(score),
            "sanctions_score": i(tx["sanctions_score"]),
            "liquidity_impact": f(tx["liquidity_impact"]),
            "reconciliation_status": tx["reconciliation_status"],
            "settlement_status": rec.get("blockchain_status") or "SETTLED",
        },
        "customer": {
            "customer_id": cust.get("customer_id") or tx["customer_id"],
            "customer_name": cust.get("customer_name") or tx["customer_name"],
            "country": cust.get("country"),
            "risk_rating": cust.get("risk_rating") or tx["customer_risk"],
            "kyc_status": cust.get("kyc_status") or tx["kyc_status"],
            "aml_risk_score": i(cust.get("aml_risk_score")) if cust else score,
            "risk_band": cust.get("risk_band") or _band(score),
            "alert_count": i(cust.get("alert_count")),
            "critical_alert_count": i(cust.get("critical_alert_count")),
            "cross_rail_flag": bool(cust.get("cross_rail_flag")),
            "txn_count_30d": i(cust.get("txn_count_30d")),
            "total_volume_30d": f(cust.get("total_volume_30d")),
        },
        "reconciliation": {
            "blockchain_status": rec.get("blockchain_status") or "SETTLED",
            "core_status": core_status or "PENDING",
            "reconciliation_status": rec.get("reconciliation_status") or tx["reconciliation_status"],
            "exception_value": f(rec.get("exception_value")),
            "tx_hash": rec.get("tx_hash"),
            "payment_id": rec.get("payment_id"),
        },
        "liquidity": [
            {
                "bank_location": r["bank_location"],
                "currency": r["currency"],
                "tokenized_inflows": f(r["tokenized_inflows"]),
                "tokenized_outflows": f(r["tokenized_outflows"]),
                "net_tokenized": f(r["tokenized_inflows"]) - f(r["tokenized_outflows"]),
                "current_liquidity": f(r["current_liquidity"]),
            }
            for r in liq
        ],
    }
