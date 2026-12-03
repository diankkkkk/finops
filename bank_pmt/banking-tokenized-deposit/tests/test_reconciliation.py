"""Test reconciliation logic."""

import pytest
from datetime import datetime, timedelta
from src.reconciliation.reconciliation_engine import reconcile_transaction, match_tokenized_to_core


def test_reconcile_matched():
    """Test MATCHED status."""
    status, exception_value = reconcile_transaction(
        "0xTX001",
        blockchain_status="SETTLED",
        blockchain_amount=50_000_000,
        core_payment_id="PAY_001",
        core_status="POSTED",
        core_amount=50_000_000,
    )
    assert status == "MATCHED"
    assert exception_value == 0


def test_reconcile_token_settled_core_pending():
    """Test TOKEN_SETTLED_CORE_PENDING status."""
    status, exception_value = reconcile_transaction(
        "0xTX001",
        blockchain_status="SETTLED",
        blockchain_amount=50_000_000,
        core_payment_id="PAY_001",
        core_status="PENDING",
        core_amount=None,
    )
    assert status == "TOKEN_SETTLED_CORE_PENDING"


def test_reconcile_core_posted_token_failed():
    """Test CORE_POSTED_TOKEN_FAILED status."""
    status, exception_value = reconcile_transaction(
        "0xTX001",
        blockchain_status="FAILED",
        blockchain_amount=50_000_000,
        core_payment_id="PAY_001",
        core_status="POSTED",
        core_amount=50_000_000,
    )
    assert status == "CORE_POSTED_TOKEN_FAILED"
    assert exception_value == 50_000_000


def test_reconcile_amount_mismatch():
    """Test AMOUNT_MISMATCH status."""
    status, exception_value = reconcile_transaction(
        "0xTX001",
        blockchain_status="SETTLED",
        blockchain_amount=50_000_000,
        core_payment_id="PAY_001",
        core_status="POSTED",
        core_amount=49_000_000,
    )
    assert status == "AMOUNT_MISMATCH"
    assert exception_value == 1_000_000


def test_match_tokenized_to_core():
    """Test matching tokenized to core payments."""
    import pandas as pd

    tokenized = pd.DataFrame([
        {
            "tx_hash": "0xTX001",
            "amount": 50_000_000,
            "event_timestamp": datetime(2026, 9, 15, 10, 30, 0),
            "customer_id": "CUST_0001",
            "status": "SETTLED",
        }
    ])

    core = pd.DataFrame([
        {
            "payment_id": "PAY_001",
            "amount": 50_000_000,
            "event_timestamp": datetime(2026, 9, 15, 10, 31, 0),
            "customer_id": "CUST_0001",
            "status": "POSTED",
        }
    ])

    matches = match_tokenized_to_core(tokenized, core, time_tolerance_minutes=60)

    assert "0xTX001" in matches
    assert matches["0xTX001"]["matched_payment_id"] == "PAY_001"
    assert matches["0xTX001"]["reconciliation_status"] == "MATCHED"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
