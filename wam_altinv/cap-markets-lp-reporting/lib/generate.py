"""
generate.py -- the LP-reporting data generator.

Deterministic (seeded) and idempotent: same inputs -> byte-identical output.

THE HARD CONSTRAINT (plans/01_data_generation.md):
Every generated cash flow must reconcile to the fund-ops snapshot to the cent:
    sum(calls  where call_date  <= 2026-07-29) == lp_commitments.contributed_usd
    sum(dists  where dist_date  <= 2026-07-29) == lp_commitments.distributed_usd
The snapshot date is the CONTRACT with PRD 1. The Q1 2026 investor letter is a
<= 2026-03-31 subset of the same ledger, valued with March NAV -- so ITD figures
in the letter deliberately differ from the snapshot ratios.

Realism targets for a 2021-vintage buyout fund at Q1 2026 (~4.7 years):
J-curve turned, ~91% called, DPI ~0.13, TVPI ~1.34.
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, field
from datetime import date, timedelta

SNAPSHOT = date(2026, 7, 29)          # lp_commitments.as_of_date -- the reconciliation date
PERIOD_END = date(2026, 3, 31)        # Q1 2026 -- what the letter reports

CENTS = 2


def _rng(*parts) -> random.Random:
    """Deterministic RNG keyed by content, so output never depends on call order."""
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()
    return random.Random(int(h[:16], 16))


def r2(x: float) -> float:
    return round(x + 0.0, CENTS)


# --------------------------------------------------------------------- pacing
def call_schedule(inception: date, snapshot: date, rng: random.Random) -> list[tuple[date, float]]:
    """Buyout drawdown pacing as (date, weight). Heavier years 1-3, tapering.

    Weights are normalised by the caller against the LP's actual contributed_usd,
    so the SHAPE lives here and the TOTAL comes from fund-ops.
    """
    out: list[tuple[date, float]] = []
    # quarterly calls, with a chunky initial draw
    d = inception
    q = 0
    while d <= snapshot:
        years_in = (d - inception).days / 365.0
        if years_in <= 0.30:
            w = 22.0                      # initial capital call
        elif years_in <= 1.5:
            w = rng.uniform(9.0, 14.0)    # deployment ramp
        elif years_in <= 3.0:
            w = rng.uniform(6.0, 11.0)    # peak investment period
        elif years_in <= 4.2:
            w = rng.uniform(2.0, 5.0)     # tapering, follow-ons
        else:
            w = rng.uniform(0.6, 2.0)     # fees / small follow-ons
        out.append((d, w))
        q += 1
        d = inception + timedelta(days=int(91.3 * q))
    return out


def distribution_schedule(inception: date, snapshot: date, rng: random.Random) -> list[tuple[date, float, str]]:
    """Buyout exits: nothing meaningful before ~year 2.5, then lumpy."""
    out: list[tuple[date, float, str]] = []
    d = inception + timedelta(days=int(365 * 2.4))
    i = 0
    while d <= snapshot:
        years_in = (d - inception).days / 365.0
        if years_in < 3.0:
            w = rng.uniform(0.5, 1.5)
            kind = "income"
        elif years_in < 4.0:
            w = rng.uniform(2.0, 6.0)
            kind = "return_of_capital" if i % 2 == 0 else "income"
        else:
            w = rng.uniform(4.0, 12.0)     # realisations
            kind = "realized_gain" if i % 3 else "return_of_capital"
        out.append((d, w, kind))
        i += 1
        d = inception + timedelta(days=int(365 * 2.4) + int(121 * i))
    return out


# --------------------------------------------------------------------- allocation
def allocate_to_target(weights: list[float], target: float) -> list[float]:
    """Scale weights to hit `target` EXACTLY, absorbing rounding in the largest item.

    This is why invariants I2/I3 tie to the cent rather than approximately.
    """
    tw = sum(weights)
    if tw <= 0:
        return [0.0] * len(weights)
    raw = [target * w / tw for w in weights]
    rounded = [r2(x) for x in raw]
    drift = r2(target - sum(rounded))
    if abs(drift) >= 10 ** -CENTS:
        k = max(range(len(rounded)), key=lambda i: rounded[i])
        rounded[k] = r2(rounded[k] + drift)
    return rounded


@dataclass
class LPTarget:
    """One row of lp_commitments -- the reconciliation target for an LP-fund pair."""
    account_id: str
    fund_id: str
    investor_id: str
    ownership_pct: float
    commitment_usd: float
    contributed_usd: float
    distributed_usd: float
    current_nav_usd: float
    inception: date


@dataclass
class Ledger:
    calls: list[dict] = field(default_factory=list)
    distributions: list[dict] = field(default_factory=list)


def build_ledger(t: LPTarget) -> Ledger:
    """Generate the dated ledger for one LP-fund pair, tying exactly to its targets."""
    led = Ledger()

    # ---- capital calls ----
    rng = _rng("calls", t.account_id)
    sched = call_schedule(t.inception, SNAPSHOT, rng)
    amounts = allocate_to_target([w for _, w in sched], t.contributed_usd)
    for n, ((d, _), amt) in enumerate(zip(sched, amounts), start=1):
        if amt <= 0:
            continue
        years_in = (d - t.inception).days / 365.0
        kind = "drawdown" if years_in <= 4.2 else "management_fee"
        led.calls.append({
            "call_id": f"{t.account_id}-C{n:03d}",
            "account_id": t.account_id,
            "fund_id": t.fund_id,
            "investor_id": t.investor_id,
            "call_number": n,
            "notice_date": (d - timedelta(days=14)).isoformat(),
            "due_date": d.isoformat(),
            "call_date": d.isoformat(),
            "call_type": kind,
            "amount_usd": amt,
        })

    # ---- distributions ----
    rng = _rng("dists", t.account_id)
    dsched = distribution_schedule(t.inception, SNAPSHOT, rng)
    if dsched and t.distributed_usd > 0:
        damounts = allocate_to_target([w for _, w, _ in dsched], t.distributed_usd)
        for n, ((d, _, kind), amt) in enumerate(zip(dsched, damounts), start=1):
            if amt <= 0:
                continue
            led.distributions.append({
                "distribution_id": f"{t.account_id}-D{n:03d}",
                "account_id": t.account_id,
                "fund_id": t.fund_id,
                "investor_id": t.investor_id,
                "distribution_number": n,
                "record_date": (d - timedelta(days=7)).isoformat(),
                "payment_date": d.isoformat(),
                "distribution_date": d.isoformat(),
                "distribution_type": kind,
                "recallable": kind == "return_of_capital",
                "amount_usd": amt,
            })
    return led
