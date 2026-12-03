"""Transaction monitoring: evaluate AML rules over a rolling window per customer."""

import logging
from typing import Dict, List, Tuple
from datetime import datetime, timedelta
from src.aml.aml_rules import evaluate_aml_rules, score_to_band

log = logging.getLogger(__name__)


def compute_customer_context(
    customer_id: str,
    customer_country: str,
    baseline_daily_volume: float,
    window_transactions: List[Dict],
    wallets_by_id: Dict[str, Dict],
    demo_date: datetime,
) -> Dict:
    """Compute AML evaluation context for a customer in a window."""

    if not window_transactions:
        return {}

    # Max transaction amount
    max_tx_amount = max(tx.get("amount", 0) for tx in window_transactions)

    # Min wallet age
    min_wallet_age_days = 1000
    for tx in window_transactions:
        for wallet_id in [tx.get("from_wallet"), tx.get("to_wallet")]:
            if wallet_id and wallet_id in wallets_by_id:
                wallet = wallets_by_id[wallet_id]
                created_at = wallet.get("created_at")
                if created_at:
                    age_days = (demo_date - created_at).days
                    min_wallet_age_days = min(min_wallet_age_days, age_days)

    # Window total volume
    window_total_volume = sum(tx.get("amount", 0) for tx in window_transactions)

    # Rails used
    rails_used = set(tx.get("rail", "") for tx in window_transactions)
    has_tokenized = "TOKENIZED" in rails_used
    has_traditional = any(r in rails_used for r in ["SWIFT", "FEDWIRE", "ACH"])

    # Cross-rail gap
    cross_rail_gap_minutes = float('inf')
    if has_tokenized and has_traditional:
        tokenized_txs = [tx for tx in window_transactions if tx.get("rail") == "TOKENIZED"]
        traditional_txs = [tx for tx in window_transactions if tx.get("rail") in ["SWIFT", "FEDWIRE", "ACH"]]
        if tokenized_txs and traditional_txs:
            last_tokenized = max(tx.get("event_timestamp") for tx in tokenized_txs)
            first_traditional = min(tx.get("event_timestamp") for tx in traditional_txs)
            if last_tokenized and first_traditional:
                gap = (first_traditional - last_tokenized).total_seconds() / 60
                if gap > 0 and gap <= 120:  # Only within 2 hours
                    cross_rail_gap_minutes = gap

    # Counterparty countries (extract unique ones)
    counterparty_countries = set(
        tx.get("counterparty_country", "") for tx in window_transactions
        if tx.get("counterparty_country")
    )
    counterparty_country = ", ".join(sorted(counterparty_countries)) if counterparty_countries else ""

    context = {
        "customer_id": customer_id,
        "customer_country": customer_country,
        "counterparty_country": counterparty_country,
        "transactions": window_transactions,
        "max_transaction_amount": max_tx_amount,
        "min_wallet_age_days": min_wallet_age_days,
        "window_total_volume": window_total_volume,
        "baseline_daily_volume": baseline_daily_volume,
        "has_tokenized": has_tokenized,
        "has_traditional": has_traditional,
        "cross_rail_gap_minutes": cross_rail_gap_minutes,
    }

    return context


def evaluate_customer_risk(
    customer_id: str,
    customer_country: str,
    baseline_daily_volume: float,
    window_transactions: List[Dict],
    wallets_by_id: Dict[str, Dict],
    demo_date: datetime,
) -> Tuple[int, List[str], str]:
    """Evaluate AML risk for a customer in a window.

    Returns: (aml_score, triggered_rules, risk_band)
    """
    context = compute_customer_context(
        customer_id,
        customer_country,
        baseline_daily_volume,
        window_transactions,
        wallets_by_id,
        demo_date,
    )

    score, triggered_rules = evaluate_aml_rules(context)
    band = score_to_band(score)

    return score, triggered_rules, band
