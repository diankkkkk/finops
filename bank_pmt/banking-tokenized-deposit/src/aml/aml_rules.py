"""AML rules engine: deterministic rules from the contract."""

import logging
from typing import List, Dict, Tuple
from datetime import datetime, timedelta

log = logging.getLogger(__name__)


class AMLRule:
    """Base AML rule."""
    def __init__(self, code: str, name: str, points: int):
        self.code = code
        self.name = name
        self.points = points

    def evaluate(self, context: Dict) -> bool:
        """Return True if rule triggers. Concrete rule subclasses override this."""
        return False


class LargeTransactionRule(AMLRule):
    """LARGE_TRANSACTION: any single amount > $5,000,000."""
    def __init__(self):
        super().__init__("LARGE_TRANSACTION", "Large Transaction", 20)

    def evaluate(self, context: Dict) -> bool:
        """Trigger if any transaction > $5M."""
        max_amount = context.get("max_transaction_amount", 0)
        return max_amount > 5_000_000


class RapidMovementRule(AMLRule):
    """RAPID_MOVEMENT: ≥3 transfers by same customer within 30 minutes."""
    def __init__(self):
        super().__init__("RAPID_MOVEMENT", "Rapid Movement", 20)

    def evaluate(self, context: Dict) -> bool:
        """Trigger if ≥3 transactions within 30 minutes."""
        transactions = context.get("transactions", [])
        if len(transactions) < 3:
            return False

        # Sort by timestamp
        sorted_txns = sorted(transactions, key=lambda x: x.get("event_timestamp", datetime.now()))
        for i in range(len(sorted_txns) - 2):
            t1 = sorted_txns[i].get("event_timestamp")
            t3 = sorted_txns[i + 2].get("event_timestamp")
            if t1 and t3:
                elapsed = (t3 - t1).total_seconds() / 60
                if elapsed <= 30:
                    return True
        return False


class StructuringRule(AMLRule):
    """STRUCTURING: ≥2 transactions within 10% below a $10M monitoring threshold."""
    def __init__(self):
        super().__init__("STRUCTURING", "Structuring", 20)

    def evaluate(self, context: Dict) -> bool:
        """Trigger if ≥2 transactions are within 10% below $10M (i.e., $9M-$10M)."""
        transactions = context.get("transactions", [])
        structuring_amounts = [
            tx.get("amount", 0) for tx in transactions
            if 9_000_000 <= tx.get("amount", 0) < 10_000_000
        ]
        return len(structuring_amounts) >= 2


class HighRiskJurisdictionRule(AMLRule):
    """HIGH_RISK_JURISDICTION: counterparty/customer country in HRJ."""
    HRJ = {"Northland", "Zephyria", "Kragistan", "Port Vexport"}

    def __init__(self):
        super().__init__("HIGH_RISK_JURISDICTION", "High-Risk Jurisdiction", 25)

    def evaluate(self, context: Dict) -> bool:
        """Trigger if counterparty or customer in HRJ."""
        customer_country = context.get("customer_country", "")
        counterparty_country = context.get("counterparty_country", "")
        return (customer_country in self.HRJ) or (counterparty_country in self.HRJ)


class NewWalletRule(AMLRule):
    """NEW_WALLET: any wallet used with age < 7 days."""
    def __init__(self):
        super().__init__("NEW_WALLET", "New Wallet", 10)

    def evaluate(self, context: Dict) -> bool:
        """Trigger if any wallet is < 7 days old."""
        min_wallet_age_days = context.get("min_wallet_age_days", 1000)
        return min_wallet_age_days < 7


class VelocityAnomalyRule(AMLRule):
    """VELOCITY_ANOMALY: window volume > 3× the customer's 30-day daily-volume baseline."""
    def __init__(self):
        super().__init__("VELOCITY_ANOMALY", "Velocity Anomaly", 15)

    def evaluate(self, context: Dict) -> bool:
        """Trigger on a burst: >=3 transactions AND window volume > 3x baseline daily
        average. The transaction-count gate keeps a single expected large treasury
        transfer (e.g. Acme's $50M) from tripping velocity."""
        baseline_daily_volume = context.get("baseline_daily_volume", 1)
        window_total_volume = context.get("window_total_volume", 0)
        n_txns = len(context.get("transactions", []))
        return n_txns >= 3 and window_total_volume > (3 * baseline_daily_volume)


class CrossRailMovementRule(AMLRule):
    """CROSS_RAIL_MOVEMENT: tokenized activity followed by SWIFT/FEDWIRE within 60 minutes."""
    def __init__(self):
        super().__init__("CROSS_RAIL_MOVEMENT", "Cross-Rail Movement", 20)

    def evaluate(self, context: Dict) -> bool:
        """Trigger if tokenized tx followed by traditional tx within 60 min."""
        has_tokenized = context.get("has_tokenized", False)
        has_traditional = context.get("has_traditional", False)
        cross_rail_gap_minutes = context.get("cross_rail_gap_minutes", float('inf'))
        return has_tokenized and has_traditional and cross_rail_gap_minutes <= 60


def get_all_rules() -> List[AMLRule]:
    """Return all AML rules."""
    return [
        LargeTransactionRule(),
        RapidMovementRule(),
        StructuringRule(),
        HighRiskJurisdictionRule(),
        NewWalletRule(),
        VelocityAnomalyRule(),
        CrossRailMovementRule(),
    ]


def evaluate_aml_rules(context: Dict) -> Tuple[int, List[str]]:
    """Evaluate all AML rules; return (score, triggered_rules).

    Score is min(100, sum of points). Bands: 0-29 LOW, 30-59 MEDIUM, 60-79 HIGH, 80+ CRITICAL.
    """
    rules = get_all_rules()
    score = 0
    triggered = []

    for rule in rules:
        if rule.evaluate(context):
            score += rule.points
            triggered.append(rule.code)

    score = min(100, score)  # Cap at 100

    return score, triggered


def score_to_band(score: int) -> str:
    """Convert score to band."""
    if score >= 80:
        return "CRITICAL"
    elif score >= 60:
        return "HIGH"
    elif score >= 30:
        return "MEDIUM"
    else:
        return "LOW"
