"""Pure relationship-graph features used by the monitoring model.

The extractor accepts governed, already-normalised transaction facts and performs no I/O. Monetary
values are Decimal so proximity-to-threshold logic never depends on binary floating point.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, Iterable

FEATURE_NAMES = (
    "related_party_cycle_closure_3hop",
    "threshold_proximity_ratio_90d",
    "flow_amplitude_trend_14w",
    "cycle_time_compression",
    "declared_activity_variance",
)


@dataclass(frozen=True)
class Transaction:
    transaction_id: str
    customer_id: str
    counterparty_customer_id: str | None
    amount: Decimal
    transaction_type: str
    event_ts: datetime


@dataclass(frozen=True)
class RelationshipFeatures:
    related_party_cycle_closure_3hop: float
    threshold_proximity_ratio_90d: float
    flow_amplitude_trend_14w: float
    cycle_time_compression: float
    declared_activity_variance: float

    def vector(self) -> list[float]:
        return [float(getattr(self, name)) for name in FEATURE_NAMES]

    def as_dict(self) -> dict[str, float]:
        return dict(zip(FEATURE_NAMES, self.vector()))


def extract_relationship_features(
    transactions: Iterable[Transaction], *, declared_monthly_volume: Decimal
) -> RelationshipFeatures:
    rows = sorted(transactions, key=lambda row: row.event_ts)
    if not rows:
        raise ValueError("at least one transaction is required")
    if declared_monthly_volume <= 0:
        raise ValueError("declared_monthly_volume must be positive")

    edges = {(r.customer_id, r.counterparty_customer_id) for r in rows if r.counterparty_customer_id}
    cycle = 0.0
    for a, b in edges:
        if b is None:
            continue
        for source, c in edges:
            if source == b and c is not None and (c, a) in edges:
                cycle = 1.0
                break

    cash = [r for r in rows if r.transaction_type == "cash"]
    near_threshold = sum(Decimal("9600") <= r.amount < Decimal("10000") for r in cash)
    proximity = near_threshold / len(cash) if cash else 0.0

    midpoint = rows[0].event_ts + (rows[-1].event_ts - rows[0].event_ts) / 2
    early = sum((r.amount for r in rows if r.event_ts <= midpoint), Decimal(0))
    late = sum((r.amount for r in rows if r.event_ts > midpoint), Decimal(0))
    amplitude_growth = float(late / early) if early else 0.0

    span_days = max((rows[-1].event_ts - rows[0].event_ts).days, 1)
    observed_monthly = sum((r.amount for r in rows), Decimal(0)) * Decimal(30) / Decimal(span_days)
    variance = float(observed_monthly / declared_monthly_volume)

    # A cycle completed in <=3 days is the fully compressed condition; 11 days is the baseline.
    cycle_times = _cycle_durations_days(rows)
    compression = 0.0 if not cycle_times else max(0.0, min(1.0, (11.0 - min(cycle_times)) / 8.0))
    return RelationshipFeatures(cycle, proximity, amplitude_growth, compression, variance)


def extract_relationship_evidence(
    transactions: Iterable[Transaction], *, declared_monthly_volume: Decimal
) -> dict[str, Any]:
    """Calculate display evidence from the same governed window used by the model."""
    rows = sorted(transactions, key=lambda row: row.event_ts)
    if not rows:
        raise ValueError("at least one transaction is required")
    if declared_monthly_volume <= 0:
        raise ValueError("declared_monthly_volume must be positive")
    cash = [row for row in rows if row.transaction_type == "cash"]
    near_count = sum(Decimal("9600") <= row.amount < Decimal("10000") for row in cash)
    cycles = _completed_cycles(rows)
    cycle_days = [duration for duration, _ in cycles]
    midpoint = rows[0].event_ts + (rows[-1].event_ts - rows[0].event_ts) / 2
    early = sum((row.amount for row in rows if row.event_ts <= midpoint), Decimal(0))
    late = sum((row.amount for row in rows if row.event_ts > midpoint), Decimal(0))
    span_days = max((rows[-1].event_ts - rows[0].event_ts).total_seconds() / 86400, 1.0)
    total = sum((row.amount for row in rows), Decimal(0))
    observed_monthly = total * Decimal("30") / Decimal(str(span_days))
    weeks = Decimal(str(span_days)) / Decimal("7")
    edge_totals: dict[str, Decimal] = {}
    for row in rows:
        if row.counterparty_customer_id:
            key = f"{row.customer_id}->{row.counterparty_customer_id}"
            edge_totals[key] = edge_totals.get(key, Decimal(0)) + row.amount
    return {
        "near_threshold_count": near_count,
        "cash_transaction_count": len(cash),
        "threshold_proximity_percent": round(100 * near_count / len(cash), 1) if cash else 0.0,
        "complete_cycle_count": len(cycle_days),
        "cycle_days_first": round(max(cycle_days), 1) if cycle_days else None,
        "cycle_days_latest": round(min(cycle_days), 1) if cycle_days else None,
        "cycle_durations": [round(duration, 2) for duration, _ in cycles],
        "loop_amounts": [round(float(amount), 2) for _, amount in cycles],
        "loop_growth_ratio": round(float(cycles[-1][1] / cycles[0][1]), 2) if cycles else None,
        "cash_amounts": [float(row.amount) for row in cash],
        "amplitude_growth_ratio": round(float(late / early), 2) if early else None,
        "actual_monthly_volume": round(float(observed_monthly), 2),
        "declared_monthly_volume": float(declared_monthly_volume),
        "edge_weekly_amounts": {key: round(float(value / weeks), 2) for key, value in sorted(edge_totals.items())},
        "cash_daily_average": round(float(sum((row.amount for row in cash), Decimal(0)) / Decimal(str(span_days))), 2) if cash else 0.0,
    }


def _cycle_durations_days(rows: list[Transaction]) -> list[float]:
    return [duration for duration, _ in _completed_cycles(rows)]


def _completed_cycles(rows: list[Transaction]) -> list[tuple[float, Decimal]]:
    cycles: list[tuple[float, Decimal]] = []
    used: set[str] = set()
    for i, first in enumerate(rows):
        if first.transaction_id in used:
            continue
        b = first.counterparty_customer_id
        if not b:
            continue
        for second_index, second in enumerate(rows[i + 1:], start=i + 1):
            if second.transaction_id in used:
                continue
            c = second.counterparty_customer_id
            if second.customer_id != b or not c:
                continue
            for third in rows[second_index + 1:]:
                if third.transaction_id in used:
                    continue
                if third.customer_id == c and third.counterparty_customer_id == first.customer_id:
                    duration = (third.event_ts - first.event_ts).total_seconds() / 86400
                    cycles.append((duration, first.amount + second.amount + third.amount))
                    used.update((first.transaction_id, second.transaction_id, third.transaction_id))
                    break
            if first.transaction_id in used:
                break
    return cycles
