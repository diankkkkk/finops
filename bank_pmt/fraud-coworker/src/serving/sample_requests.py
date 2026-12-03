"""Scoring requests built from stored authorizations (contract.REQUEST_FIELDS), for the
pre-deploy predict check, the live contract test, T1 bodies and the T2 check. The network DI
score is the stored simulated score (it arrives on the auth message, D11).
"""
from src.common import ids


def request_sql(catalog, split="test", limit=2000, salt=7):
    """SQL for `limit` authorizations of one split, sampled by a keyed hash (deterministic)."""
    c = f"`{catalog}`"
    ndi = ids.SCORE_SOURCES.index("network_di")
    return f"""
      SELECT a.authorization_id, a.pan_record_id, a.cardholder_account_id,
             date_format(a.request_timestamp, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS request_timestamp,
             CAST(a.amount_requested AS DOUBLE) AS amount_requested, a.currency_code, a.merchant_category_code,
             a.payment_channel, a.is_card_present, p.is_cross_border, a.card_type,
             CAST(s.fraud_score AS DOUBLE) AS network_di_score, s.reason_code AS network_di_reason_code
      FROM {c}.fraud_ml.auth_features f
      JOIN {c}.transaction.authorization a ON a.authorization_id = f.authorization_id
      JOIN {c}.transaction.payment_txn p ON p.payment_txn_id = a.payment_txn_id
      JOIN {c}.fraud.score_event s ON s.score_event_id = a.authorization_id * 4 + {ndi}
      WHERE f.split = '{split}'
      ORDER BY xxhash64(a.authorization_id, {salt}) LIMIT {int(limit)}"""


def to_records(rows):
    """Statement-API rows (all strings) to typed request records."""
    out = []
    for r in rows:
        out.append({
            "authorization_id": int(r["authorization_id"]), "pan_record_id": int(r["pan_record_id"]),
            "cardholder_account_id": int(r["cardholder_account_id"]), "request_timestamp": r["request_timestamp"],
            "amount_requested": float(r["amount_requested"]), "currency_code": r["currency_code"],
            "merchant_category_code": r["merchant_category_code"], "payment_channel": r["payment_channel"],
            "is_card_present": str(r["is_card_present"]).lower() == "true",
            "is_cross_border": str(r["is_cross_border"]).lower() == "true", "card_type": r["card_type"],
            "network_di_score": float(r["network_di_score"]), "network_di_reason_code": r["network_di_reason_code"]})
    return out
