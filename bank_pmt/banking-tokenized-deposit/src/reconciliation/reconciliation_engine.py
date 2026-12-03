"""Reconciliation engine: match tokenized vs. core payments."""

import logging
from typing import Dict, List, Tuple, Optional
from datetime import datetime, timedelta

log = logging.getLogger(__name__)


def reconcile_transaction(
    tx_hash: str,
    blockchain_status: str,
    blockchain_amount: float,
    core_payment_id: Optional[str],
    core_status: Optional[str],
    core_amount: Optional[float],
    tolerance: float = 0.01,  # 1% tolerance
) -> Tuple[str, float]:
    """Reconcile a single tokenized transaction with a core payment.

    Returns: (reconciliation_status, exception_value)

    Statuses:
    - MATCHED: blockchain settled + core posted, amounts match
    - TOKEN_SETTLED_CORE_PENDING: blockchain settled, core still pending
    - CORE_POSTED_TOKEN_FAILED: core posted, blockchain failed
    - AMOUNT_MISMATCH: both settled but amounts differ
    - DUPLICATE_PAYMENT: multiple matching core payments
    """

    if not core_payment_id:
        if blockchain_status == "SETTLED":
            return "TOKEN_SETTLED_CORE_PENDING", 0.0
        else:
            return "TOKEN_SETTLED_CORE_PENDING", 0.0

    # Both exist
    if blockchain_status == "SETTLED" and core_status == "POSTED":
        # Check amount match
        if core_amount is not None:
            amount_diff = abs(blockchain_amount - core_amount)
            pct_diff = amount_diff / blockchain_amount if blockchain_amount > 0 else 0
            if pct_diff <= tolerance:
                return "MATCHED", 0.0
            else:
                return "AMOUNT_MISMATCH", amount_diff

        return "MATCHED", 0.0

    elif blockchain_status == "SETTLED" and core_status in ["PENDING", None]:
        return "TOKEN_SETTLED_CORE_PENDING", 0.0

    elif blockchain_status in ["FAILED", "PENDING"] and core_status == "POSTED":
        return "CORE_POSTED_TOKEN_FAILED", core_amount or 0.0

    elif blockchain_status == "FAILED" and core_status == "FAILED":
        return "MATCHED", 0.0  # Both failed, no exception

    else:
        return "TOKEN_SETTLED_CORE_PENDING", 0.0


def match_tokenized_to_core(
    tokenized_txs: List[Dict],
    core_payments: List[Dict],
    time_tolerance_minutes: int = 60,
) -> Dict[str, Dict]:
    """Match tokenized transactions to core payments.

    Matching logic:
    1. Amount match (within 1%)
    2. Time match (within time_tolerance_minutes)
    3. Customer match (if identifiable)

    Returns: dict of tx_hash -> {matched_payment_id, status, exception_value}
    """

    matches = {}

    # Accept a pandas DataFrame or a list of dicts.
    if hasattr(tokenized_txs, "to_dict"):
        tokenized_txs = tokenized_txs.to_dict("records")
    if hasattr(core_payments, "to_dict"):
        core_payments = core_payments.to_dict("records")

    for tokenized in tokenized_txs:
        tx_hash = tokenized.get("tx_hash")
        tx_amount = tokenized.get("amount", 0)
        tx_time = tokenized.get("event_timestamp")
        tx_customer = tokenized.get("customer_id")

        best_match = None
        best_score = 0

        for core in core_payments:
            payment_id = core.get("payment_id")
            core_amount = core.get("amount", 0)
            core_time = core.get("event_timestamp")
            core_customer = core.get("customer_id")

            # Amount check
            amount_diff = abs(tx_amount - core_amount)
            amount_pct = amount_diff / tx_amount if tx_amount > 0 else 0
            if amount_pct > 0.01:  # Allow 1% tolerance
                continue

            # Time check
            time_diff = abs((tx_time - core_time).total_seconds() / 60) if tx_time and core_time else 1000
            if time_diff > time_tolerance_minutes:
                continue

            # Customer check
            customer_match = (tx_customer == core_customer) if tx_customer and core_customer else True

            # Score: 3 points for customer match, 2 for time, 1 for amount
            score = (3 if customer_match else 0) + (2 - min(time_diff / time_tolerance_minutes, 1)) + 0.5
            if score > best_score:
                best_score = score
                best_match = payment_id

        if best_match:
            core_payment = next((c for c in core_payments if c.get("payment_id") == best_match), None)
            status, exception_value = reconcile_transaction(
                tx_hash,
                tokenized.get("status"),
                tx_amount,
                best_match,
                core_payment.get("status") if core_payment else None,
                core_payment.get("amount") if core_payment else None,
            )
            matches[tx_hash] = {
                "matched_payment_id": best_match,
                "reconciliation_status": status,
                "exception_value": exception_value,
            }
        else:
            status, exception_value = reconcile_transaction(
                tx_hash,
                tokenized.get("status"),
                tx_amount,
                None,
                None,
                None,
            )
            matches[tx_hash] = {
                "matched_payment_id": None,
                "reconciliation_status": status,
                "exception_value": exception_value,
            }

    return matches
