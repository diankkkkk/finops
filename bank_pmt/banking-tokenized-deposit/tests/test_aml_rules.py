"""Test AML rules logic."""

import pytest
from datetime import datetime, timedelta
from src.aml.aml_rules import (
    evaluate_aml_rules,
    score_to_band,
    LargeTransactionRule,
    RapidMovementRule,
)


def test_large_transaction_rule():
    """Test LARGE_TRANSACTION rule."""
    rule = LargeTransactionRule()

    # Triggers if max > $5M
    context = {"max_transaction_amount": 6_000_000}
    assert rule.evaluate(context) == True

    context = {"max_transaction_amount": 4_000_000}
    assert rule.evaluate(context) == False


def test_rapid_movement_rule():
    """Test RAPID_MOVEMENT rule."""
    rule = RapidMovementRule()

    # ≥3 transactions within 30 minutes
    now = datetime(2026, 9, 15, 10, 0, 0)
    context = {
        "transactions": [
            {"event_timestamp": now},
            {"event_timestamp": now + timedelta(minutes=10)},
            {"event_timestamp": now + timedelta(minutes=20)},
        ]
    }
    assert rule.evaluate(context) == True

    # 3 transactions but > 30 minutes apart
    context = {
        "transactions": [
            {"event_timestamp": now},
            {"event_timestamp": now + timedelta(minutes=20)},
            {"event_timestamp": now + timedelta(minutes=40)},
        ]
    }
    assert rule.evaluate(context) == False


def test_score_to_band():
    """Test score to band conversion."""
    assert score_to_band(20) == "LOW"
    assert score_to_band(40) == "MEDIUM"
    assert score_to_band(70) == "HIGH"
    assert score_to_band(90) == "CRITICAL"


def test_evaluate_aml_rules_acme_scenario():
    """Test AML evaluation for Acme (should be LOW, only LARGE_TRANSACTION)."""
    context = {
        "customer_country": "United States",
        "counterparty_country": "United States",
        "transactions": [
            {"amount": 50_000_000, "event_timestamp": datetime(2026, 9, 15, 10, 30, 0)}
        ],
        "max_transaction_amount": 50_000_000,
        "min_wallet_age_days": 30,
        "window_total_volume": 50_000_000,
        "baseline_daily_volume": 5_000_000,
        "has_tokenized": True,
        "has_traditional": False,
        "cross_rail_gap_minutes": float('inf'),
    }

    score, triggered = evaluate_aml_rules(context)
    assert score == 20
    assert "LARGE_TRANSACTION" in triggered
    assert score_to_band(score) == "LOW"


def test_evaluate_aml_rules_nova_scenario():
    """Test AML evaluation for Nova (should be CRITICAL)."""
    base_time = datetime(2026, 9, 15, 14, 0, 0)

    context = {
        "customer_country": "United Kingdom",
        "counterparty_country": "Zephyria",  # HRJ
        "transactions": [
            {"amount": 8_000_000, "event_timestamp": base_time},
            {"amount": 7_900_000, "event_timestamp": base_time + timedelta(minutes=15)},
            {"amount": 4_000_000, "event_timestamp": base_time + timedelta(minutes=26)},
        ],
        "max_transaction_amount": 8_000_000,
        "min_wallet_age_days": 4,  # NEW_WALLET
        "window_total_volume": 19_900_000,
        "baseline_daily_volume": 3_000_000,  # ~6.6x baseline = VELOCITY_ANOMALY
        "has_tokenized": True,
        "has_traditional": True,
        "cross_rail_gap_minutes": 11,  # CROSS_RAIL_MOVEMENT
    }

    score, triggered = evaluate_aml_rules(context)

    # Expected rules:
    # LARGE_TRANSACTION: +20 (8M > 5M)
    # RAPID_MOVEMENT: +20 (3 txs within 30 min)
    # STRUCTURING: +20 (two txs near 10M)
    # HIGH_RISK_JURISDICTION: +25 (Zephyria)
    # NEW_WALLET: +10 (4 days)
    # VELOCITY_ANOMALY: +15 (19.9M > 3 * 3M)
    # CROSS_RAIL_MOVEMENT: +20 (11 min)
    # Total = 130, capped at 100

    assert score == 100
    assert "LARGE_TRANSACTION" in triggered
    assert "RAPID_MOVEMENT" in triggered
    assert "HIGH_RISK_JURISDICTION" in triggered
    assert "NEW_WALLET" in triggered
    assert "VELOCITY_ANOMALY" in triggered
    assert "CROSS_RAIL_MOVEMENT" in triggered
    assert score_to_band(score) == "CRITICAL"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
