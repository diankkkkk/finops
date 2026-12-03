"""Liquidity engine: intraday liquidity per location/currency decomposed by rail."""

import logging
from typing import Dict, List, Tuple
from datetime import datetime
from collections import defaultdict

log = logging.getLogger(__name__)


def compute_liquidity_positions(
    accounts: List[Dict],
    tokenized_transactions: List[Dict],
    core_payments: List[Dict],
    fx_transactions: List[Dict],
    demo_date: datetime,
) -> List[Dict]:
    """Compute liquidity positions by location/currency.

    Returns list of dicts with:
    - bank_location, currency, as_of_date
    - opening_liquidity, traditional_inflows, traditional_outflows
    - tokenized_inflows, tokenized_outflows
    - fx_impact, securities_settlement, current_liquidity, forecast_liquidity
    """

    positions = defaultdict(lambda: {
        "opening_liquidity": 0,
        "traditional_inflows": 0,
        "traditional_outflows": 0,
        "tokenized_inflows": 0,
        "tokenized_outflows": 0,
        "fx_impact": 0,
        "securities_settlement": 0,
    })

    # Initialize from account balances
    for account in accounts:
        key = (account.get("bank_location", ""), account.get("currency", ""))
        positions[key]["opening_liquidity"] += account.get("balance", 0)

    # Process tokenized transactions
    for tx in tokenized_transactions:
        key = (tx.get("bank_location", ""), tx.get("currency", ""))
        amount = tx.get("amount", 0)

        if tx.get("direction") == "inflow" or tx.get("to_bank_location") and tx.get("from_bank_location") != tx.get("to_bank_location"):
            # Inflow to this location
            positions[key]["tokenized_inflows"] += amount
        else:
            # Outflow from this location
            positions[key]["tokenized_outflows"] += amount

    # Process core payments (traditional rails)
    for payment in core_payments:
        # Simplified: assume debit = outflow, credit = inflow
        key = (payment.get("bank_location", ""), payment.get("currency", ""))
        amount = payment.get("amount", 0)

        if payment.get("payment_type") == "CREDIT":
            positions[key]["traditional_inflows"] += amount
        else:  # DEBIT
            positions[key]["traditional_outflows"] += amount

    # Process FX transactions
    for fx in fx_transactions:
        key = (fx.get("bank_location", ""), fx.get("quote_currency", ""))
        positions[key]["fx_impact"] += fx.get("quote_amount", 0)

    # Compute current_liquidity
    result = []
    for (bank_location, currency), pos in positions.items():
        current = (
            pos["opening_liquidity"]
            + pos["traditional_inflows"]
            - pos["traditional_outflows"]
            + pos["tokenized_inflows"]
            - pos["tokenized_outflows"]
            + pos["fx_impact"]
            + pos["securities_settlement"]
        )

        result.append({
            "bank_location": bank_location,
            "currency": currency,
            "as_of_date": demo_date.date(),
            "opening_liquidity": pos["opening_liquidity"],
            "traditional_inflows": pos["traditional_inflows"],
            "traditional_outflows": pos["traditional_outflows"],
            "tokenized_inflows": pos["tokenized_inflows"],
            "tokenized_outflows": pos["tokenized_outflows"],
            "fx_impact": pos["fx_impact"],
            "securities_settlement": pos["securities_settlement"],
            "current_liquidity": current,
            "forecast_liquidity": current,  # For demo, forecast = current
        })

    return result


def compute_liquidity_impact_for_transaction(
    transaction: Dict,
    direction: str = "unknown",
) -> float:
    """Compute liquidity impact (delta) for a single transaction.

    direction: 'inflow' (+), 'outflow' (-), or 'unknown' (derive from context).
    """
    amount = transaction.get("amount", 0)

    if direction == "inflow":
        return amount
    elif direction == "outflow":
        return -amount
    else:
        # Try to infer: if from_customer == to_customer, it's internal (net 0)
        # Otherwise assume outflow
        return -amount
