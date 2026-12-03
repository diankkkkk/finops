"""Core banking event reader/normalizer (thin, simulated)."""

import logging
from typing import List, Dict
from datetime import datetime

log = logging.getLogger(__name__)


def simulate_core_payment(
    payment_id: str,
    customer_id: str,
    account_id: str,
    event_timestamp: datetime,
    amount: float,
    currency: str = "USD",
    payment_type: str = "DEBIT",
    counterparty: str = "",
    counterparty_country: str = "",
    channel: str = "SWIFT",
) -> Dict:
    """Simulate a core banking payment record."""
    return {
        "payment_id": payment_id,
        "customer_id": customer_id,
        "account_id": account_id,
        "event_timestamp": event_timestamp,
        "amount": amount,
        "currency": currency,
        "payment_type": payment_type,
        "counterparty": counterparty,
        "counterparty_country": counterparty_country,
        "channel": channel,
    }


def normalize_core_payments(events: List[Dict]) -> List[Dict]:
    """Normalize/validate core payment events."""
    normalized = []
    for event in events:
        # Basic validation
        if not all(k in event for k in ["payment_id", "customer_id", "amount"]):
            log.warning(f"Skipping invalid core payment: {event}")
            continue
        normalized.append(event)
    return normalized
