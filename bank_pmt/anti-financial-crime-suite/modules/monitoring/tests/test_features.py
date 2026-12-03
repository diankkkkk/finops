from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from monitoring.core.features import (
    Transaction, extract_relationship_evidence, extract_relationship_features,
)


def tx(i, source, target, amount, day, kind="domestic"):
    return Transaction(str(i), source, target, Decimal(amount), kind,
                       datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=day))


def test_relationship_cycle_is_detected_only_after_combining_entities():
    rows = [tx(1, "A", "B", "5000", 0), tx(2, "B", "C", "4000", 1),
            tx(3, "C", "A", "3000", 3), tx(4, "A", None, "9800", 4, "cash")]
    combined = extract_relationship_features(rows, declared_monthly_volume=Decimal("6000"))
    assert combined.related_party_cycle_closure_3hop == 1
    assert combined.threshold_proximity_ratio_90d == 1
    assert combined.cycle_time_compression == 1
    for subject in ("A", "B", "C"):
        single = extract_relationship_features([r for r in rows if r.customer_id == subject],
                                               declared_monthly_volume=Decimal("6000"))
        assert single.related_party_cycle_closure_3hop == 0


def test_empty_window_and_missing_declaration_fail_loud():
    with pytest.raises(ValueError, match="at least one"):
        extract_relationship_features([], declared_monthly_volume=Decimal("6000"))
    with pytest.raises(ValueError, match="positive"):
        extract_relationship_features([tx(1, "A", "B", "1", 0)],
                                      declared_monthly_volume=Decimal("0"))


def test_presentation_evidence_is_calculated_from_the_scoring_window():
    rows = [
        tx(1, "A", "B", "5000", 0), tx(2, "B", "C", "4000", 1),
        tx(3, "C", "A", "3000", 11), tx(4, "A", "B", "10000", 20),
        tx(5, "B", "C", "8000", 21), tx(6, "C", "A", "6000", 23),
        tx(7, "A", None, "9620", 4, "cash"), tx(8, "A", None, "7200", 5, "cash"),
    ]
    evidence = extract_relationship_evidence(rows, declared_monthly_volume=Decimal("6000"))
    assert evidence["threshold_proximity_percent"] == 50.0
    assert evidence["complete_cycle_count"] == 2
    assert evidence["cycle_days_first"] == 11
    assert evidence["cycle_days_latest"] == 3
    assert evidence["cycle_durations"] == [11.0, 3.0]
    assert evidence["loop_amounts"] == [12000.0, 24000.0]
    assert evidence["loop_growth_ratio"] == 2.0
    assert evidence["cash_amounts"] == [9620.0, 7200.0]
    assert evidence["edge_weekly_amounts"]["A->B"] > evidence["edge_weekly_amounts"]["C->A"]
    assert evidence["actual_monthly_volume"] > 0
