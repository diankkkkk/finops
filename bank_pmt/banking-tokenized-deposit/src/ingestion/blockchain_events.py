"""Blockchain event reader/normalizer (thin, simulated)."""

import logging
from typing import List, Dict
from datetime import datetime

log = logging.getLogger(__name__)


def simulate_blockchain_transaction(
    tx_hash: str,
    block_number: int,
    event_timestamp: datetime,
    from_wallet: str,
    to_wallet: str,
    amount: float,
    currency: str = "USD",
    token: str = "USDT",
    smart_contract: str = "0xTokenDeposit001",
    transaction_type: str = "TRANSFER",
    status: str = "SETTLED",
) -> Dict:
    """Simulate a blockchain transaction record."""
    return {
        "tx_hash": tx_hash,
        "block_number": block_number,
        "event_timestamp": event_timestamp,
        "from_wallet": from_wallet,
        "to_wallet": to_wallet,
        "token": token,
        "amount": amount,
        "currency": currency,
        "smart_contract": smart_contract,
        "transaction_type": transaction_type,
        "status": status,
    }


def normalize_blockchain_events(events: List[Dict]) -> List[Dict]:
    """Normalize/validate blockchain events."""
    normalized = []
    for event in events:
        # Basic validation
        if not all(k in event for k in ["tx_hash", "from_wallet", "to_wallet", "amount"]):
            log.warning(f"Skipping invalid blockchain event: {event}")
            continue
        normalized.append(event)
    return normalized
