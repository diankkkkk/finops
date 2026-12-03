"""Tests for chargeback derivation and labeling (Spencer 2026-10-21)."""
import numpy as np
import pandas as pd
import pytest

from src.common import ids
from src.data.generator import chargebacks


def test_reason_code_from_network_and_channel():
    """Reason codes derive from network + channel: Visa CNP->10.4, Visa CP->10.3, MC->4837."""
    cfg = {
        "chargebacks": {
            "network_share": {"visa": 0.6, "mastercard": 0.4},
            "reason_codes": {
                "visa_cnp": "10.4",
                "visa_cp": "10.3",
                "mastercard": "4837",
            }
        }
    }
    # Create test data with different pan_record_ids to control network assignment.
    # Modular hash ((id % 1000003) * 7919 % 1000003) / 1000003: id 1 -> 0.008 < 0.6 -> visa; id 76 -> 0.602 -> mastercard.
    f = pd.DataFrame({
        "pan_record_id": [1, 1, 76, 76],
        "is_card_present": [False, True, False, True],  # CNP, CP, CNP, CP
        "authorization_id": [1, 2, 3, 4],
        "payment_txn_id": [1, 2, 3, 4],
        "cardholder_account_id": [100, 100, 100, 100],
        "cardholder_profile_id": [100, 100, 100, 100],
        "merchant_id": [200, 200, 200, 200],
        "ts": np.array([1, 2, 3, 4], dtype="datetime64[s]"),
        "amount_requested": [50.0, 100.0, 1000.0, 75.0],
    })
    rng = np.random.default_rng(42)
    result = chargebacks.dispute_cases(cfg, None, f, 0, rng)

    # pan_record_id 100 is Visa: CNP->10.4, CP->10.3
    # pan_record_id 999999999 is Mastercard: both->4837
    assert result["chargeback_reason_code"].iloc[0] == "10.4"  # Visa CNP
    assert result["chargeback_reason_code"].iloc[1] == "10.3"  # Visa CP
    assert result["chargeback_reason_code"].iloc[2] == "4837"  # MC CNP
    assert result["chargeback_reason_code"].iloc[3] == "4837"  # MC CP


def test_reason_code_changes_with_channel_for_visa():
    """For Visa cards, reason code differs by channel: CNP->10.4, CP->10.3."""
    cfg = {
        "chargebacks": {
            "network_share": {"visa": 1.0, "mastercard": 0.0},  # Force all Visa
            "reason_codes": {
                "visa_cnp": "10.4",
                "visa_cp": "10.3",
                "mastercard": "4837",
            }
        }
    }
    f = pd.DataFrame({
        "pan_record_id": [100, 100],
        "is_card_present": [False, True],  # CNP, CP
        "authorization_id": [1, 2],
        "payment_txn_id": [1, 2],
        "cardholder_account_id": [100, 100],
        "cardholder_profile_id": [100, 100],
        "merchant_id": [200, 200],
        "ts": np.array([1, 2], dtype="datetime64[s]"),
        "amount_requested": [50.0, 100.0],
    })
    rng = np.random.default_rng(42)
    result = chargebacks.dispute_cases(cfg, None, f, 0, rng)

    assert result["chargeback_reason_code"].iloc[0] == "10.4"  # Visa CNP
    assert result["chargeback_reason_code"].iloc[1] == "10.3"  # Visa CP


def test_no_mastercard_carries_10x_code():
    """No Mastercard row carries a Visa 10.x reason code."""
    cfg = {
        "chargebacks": {
            "network_share": {"visa": 0.0, "mastercard": 1.0},  # Force all Mastercard
            "reason_codes": {
                "visa_cnp": "10.4",
                "visa_cp": "10.3",
                "mastercard": "4837",
            }
        }
    }
    f = pd.DataFrame({
        "pan_record_id": range(100),
        "is_card_present": [i % 2 == 0 for i in range(100)],
        "authorization_id": range(100),
        "payment_txn_id": range(100),
        "cardholder_account_id": [100] * 100,
        "cardholder_profile_id": [100] * 100,
        "merchant_id": [200] * 100,
        "ts": np.array([1000 + i for i in range(100)], dtype="datetime64[s]"),
        "amount_requested": [50.0] * 100,
    })
    rng = np.random.default_rng(42)
    result = chargebacks.dispute_cases(cfg, None, f, 0, rng)

    # All should be Mastercard 4837
    assert all(code == "4837" for code in result["chargeback_reason_code"])


def test_lag_bounded_to_120_days():
    """Chargeback filing lag is bounded to 120 days."""
    cfg = {
        "chargebacks": {
            "max_filing_window_days": 120,
            "network_share": {"visa": 0.5, "mastercard": 0.5},
            "reason_codes": {
                "visa_cnp": "10.4",
                "visa_cp": "10.3",
                "mastercard": "4837",
            }
        }
    }
    f = pd.DataFrame({
        "pan_record_id": range(1000),
        "is_card_present": [False] * 1000,
        "authorization_id": range(1000),
        "payment_txn_id": range(1000),
        "cardholder_account_id": [100] * 1000,
        "cardholder_profile_id": [100] * 1000,
        "merchant_id": [200] * 1000,
        "ts": np.array([1000000 + i for i in range(1000)], dtype="datetime64[s]"),
        "amount_requested": [50.0] * 1000,
    })
    rng = np.random.default_rng(42)
    result = chargebacks.dispute_cases(cfg, None, f, 0, rng)

    # Check lag in days (convert from timestamp difference to days)
    filing_dates = pd.to_datetime(result["chargeback_filing_date"].values)
    ts_dates = pd.to_datetime(f["ts"].values)
    lags_days = (filing_dates - ts_dates).days
    assert np.all(lags_days >= 0)
    assert np.all(lags_days <= 120)


def test_every_dispute_references_approved_fraud():
    """Every dispute_case references an approved fraud authorization."""
    cfg = {
        "chargebacks": {
            "max_filing_window_days": 120,
            "network_share": {"visa": 0.5, "mastercard": 0.5},
            "reason_codes": {
                "visa_cnp": "10.4",
                "visa_cp": "10.3",
                "mastercard": "4837",
            },
        }
    }
    f = pd.DataFrame({
        "pan_record_id": [100, 200],
        "is_card_present": [False, False],
        "authorization_id": [100, 200],
        "payment_txn_id": [1000, 2000],
        "cardholder_account_id": [1, 1],
        "cardholder_profile_id": [1, 1],
        "merchant_id": [50, 50],
        "ts": np.array(["2026-07-20", "2026-07-25"], dtype="datetime64[D]"),
        "amount_requested": [10.0, 20.0],
    })
    rng = np.random.default_rng(42)
    result = chargebacks.dispute_cases(cfg, None, f, 0, rng)

    # Check all dispute_cases reference fraud from the input
    assert set(result["authorization_id"].values) == {100, 200}


def test_declined_transactions_not_in_chargebacks():
    """Declined transactions do not appear in chargebacks (not generated)."""
    # This is a structural test - the function only receives approved fraud, so declined
    # transactions should never be in the input.
    cfg = {
        "chargebacks": {
            "max_filing_window_days": 120,
            "network_share": {"visa": 0.5, "mastercard": 0.5},
            "reason_codes": {
                "visa_cnp": "10.4",
                "visa_cp": "10.3",
                "mastercard": "4837",
            },
        }
    }
    f = pd.DataFrame({
        "pan_record_id": [100],
        "is_card_present": [False],
        "authorization_id": [100],
        "payment_txn_id": [1000],
        "cardholder_account_id": [1],
        "cardholder_profile_id": [1],
        "merchant_id": [50],
        "ts": np.array(["2026-07-20"], dtype="datetime64[D]"),
        "amount_requested": [10.0],
    })
    rng = np.random.default_rng(42)
    result = chargebacks.dispute_cases(cfg, None, f, 0, rng)

    # Input only has approved fraud, so output should only reference those
    assert len(result) == 1
    assert result["authorization_id"].iloc[0] == 100


def test_ddl_columns_match_upstream():
    """DDL columns match vendored upstream schema."""
    # Read the dispute.sql file to verify columns are present
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    ddl_path = root / "src" / "schema" / "ddl" / "dispute.sql"
    ddl_text = ddl_path.read_text()

    # Check key columns exist in DDL
    required_cols = ["dispute_case_id", "authorization_id", "payment_txn_id",
                     "chargeback_filing_date", "chargeback_reason_code",
                     "dispute_amount", "dispute_type", "dispute_channel",
                     "case_status", "lifecycle_stage"]
    for col in required_cols:
        assert f"`{col}`" in ddl_text, f"Column {col} missing from dispute.sql"


def test_ids_in_valid_range():
    """dispute_case IDs stay below 10^12 (NFR-5, T7)."""
    cfg = {
        "chargebacks": {
            "max_filing_window_days": 120,
            "network_share": {"visa": 0.5, "mastercard": 0.5},
            "reason_codes": {
                "visa_cnp": "10.4",
                "visa_cp": "10.3",
                "mastercard": "4837",
            },
        }
    }
    f = pd.DataFrame({
        "pan_record_id": range(100),
        "is_card_present": [False] * 100,
        "authorization_id": range(100),
        "payment_txn_id": range(100),
        "cardholder_account_id": [1] * 100,
        "cardholder_profile_id": [1] * 100,
        "merchant_id": [50] * 100,
        "ts": np.array([1000000 + i for i in range(100)], dtype="datetime64[s]"),
        "amount_requested": [50.0] * 100,
    })
    rng = np.random.default_rng(42)
    result = chargebacks.dispute_cases(cfg, None, f, 0, rng)

    assert np.all(result["dispute_case_id"] < ids.MAX_ID)
    assert np.all(result["dispute_case_id"] >= ids.BASE["dispute_case"])


def test_network_share_matches_config_on_sequential_ids():
    # sin-based hashing gave about 41% Visa for a 0.6 share; the modular hash must land near the configured share.
    ids = np.arange(110000000000, 110000050000, dtype=np.int64)
    r = ((ids % 1000003) * 7919 % 1000003) / 1000003
    assert abs((r < 0.6).mean() - 0.6) < 0.01
    assert len(set((r[:100] < 0.6).tolist())) == 2  # neighbours do not share one network


def test_lag_is_truncated_not_clipped():
    """Spencer 2026-10-21: lags past the 120-day window are redrawn inside it (inverse CDF), not clipped, so the
    last day holds no spike. A clipped lognormal(35, 0.8) puts about 6% on day 120."""
    from src.data.generator.chargebacks import truncated_lag_days as f
    u = (np.arange(100000) + 0.5) / 100000
    d = np.array([f(x) for x in u])
    assert d.min() == 1 and d.max() == 120
    assert (d == 120).mean() < 3 * max((d == 118).mean(), 1e-4)
    assert 28 <= np.median(d) <= 36
    assert f(0.37) == f(0.37)
