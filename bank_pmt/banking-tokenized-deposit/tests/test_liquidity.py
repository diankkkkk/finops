"""Test liquidity engine logic."""

import pytest
import pandas as pd
from datetime import datetime
from src.liquidity.liquidity_engine import compute_liquidity_impact_for_transaction


def test_liquidity_impact_inflow():
    """Test liquidity impact for inflow."""
    tx = {"amount": 50_000_000}
    impact = compute_liquidity_impact_for_transaction(tx, direction="inflow")
    assert impact == 50_000_000


def test_liquidity_impact_outflow():
    """Test liquidity impact for outflow."""
    tx = {"amount": 50_000_000}
    impact = compute_liquidity_impact_for_transaction(tx, direction="outflow")
    assert impact == -50_000_000


def test_liquidity_impact_default_unknown():
    """Test liquidity impact defaults to outflow when unknown."""
    tx = {"amount": 50_000_000}
    impact = compute_liquidity_impact_for_transaction(tx, direction="unknown")
    assert impact == -50_000_000


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
