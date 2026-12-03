"""
metrics.py -- the ONE implementation of LP performance metrics.

Per CLAUDE.md non-negotiable #3: Genie, the agents, and the app all call these.
Nothing re-implements IRR/DPI/TVPI/RVPI. Two implementations of IRR is exactly the
reconciliation failure the PRD complains about.

Convention (decided in DATA_CONTRACT.md; the PRD is silent):
  - XIRR: actual dates, ACT/365, daily compounding -- the private-markets norm.
  - Capital calls NEGATIVE, distributions POSITIVE.
  - Ending NAV is a TERMINAL INFLOW at the period end.
  - ITD runs from the first call date.
  - No PME variant in v1 (needs a public index series; out of scope).

Validated by Oracle A (published known-answer cases) and Oracle B (this Newton
implementation vs an independent bisection) in scripts/validate.py.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Iterable, Sequence

Flow = tuple[date, float]          # (date, signed amount)


# ------------------------------------------------------------------ helpers
def _as_date(v) -> date:
    if isinstance(v, date) and not isinstance(v, datetime):
        return v
    if isinstance(v, datetime):
        return v.date()
    y, m, d = (int(x) for x in str(v)[:10].split("-"))
    return date(y, m, d)


def _npv(rate: float, flows: Sequence[tuple[float, float]]) -> float:
    return sum(a / (1.0 + rate) ** t for t, a in flows)


def _to_year_fractions(flows: Iterable[Flow]) -> list[tuple[float, float]]:
    fl = sorted(((_as_date(d), float(a)) for d, a in flows), key=lambda x: x[0])
    if not fl:
        return []
    t0 = fl[0][0]
    return [((d - t0).days / 365.0, a) for d, a in fl]


# ------------------------------------------------------------------ IRR
def xirr(flows: Iterable[Flow], guess: float = 0.1,
         min_days: int = 365) -> float | None:
    """XIRR via Newton-Raphson, falling back to bisection when Newton wanders.

    Returns None when IRR is not meaningful -- no sign change, or a horizon under
    `min_days`. A silent wrong IRR is worse than an explicit absence.

    The min_days guard lives HERE (not only in net_irr) so that this function and
    the SQL twin {SCHEMA}.fn_xirr have an identical contract. Check UC-PARITY in
    validate.py asserts they agree, including on the NULL cases.
    """
    fl = sorted(((_as_date(d), float(a)) for d, a in flows), key=lambda x: x[0])
    if len(fl) < 2:
        return None
    if (fl[-1][0] - fl[0][0]).days < min_days:
        return None                      # annualising a sub-year window misleads
    yf = _to_year_fractions(fl)
    amounts = [a for _, a in yf]
    if not (min(amounts) < 0 < max(amounts)):
        return None                      # no sign change -> undefined

    # A rate above RATE_CEILING is not a meaningful annualised return -- it is an
    # artefact of a very short window (e.g. a call and a distribution days apart).
    # We bound the search and return None rather than overflow or report nonsense.
    RATE_CEILING = 100.0          # 10,000% p.a.

    # Newton, guarded
    r = guess
    for _ in range(200):
        try:
            f = _npv(r, yf)
            d = sum(-t * a / (1.0 + r) ** (t + 1) for t, a in yf)
        except (OverflowError, ZeroDivisionError):
            break                 # diverged -- fall through to bisection
        if abs(f) < 1e-12:
            return r
        if d == 0:
            break
        r_new = r - f / d
        if r_new <= -0.999999:
            r_new = (r - 0.999999) / 2.0
        if r_new > RATE_CEILING:
            break                 # heading for a meaningless rate
        if abs(r_new - r) < 1e-14:
            return r_new
        r = r_new

    # Bisection fallback, over a bounded bracket
    lo, hi = -0.999999, RATE_CEILING
    try:
        flo, fhi = _npv(lo, yf), _npv(hi, yf)
    except OverflowError:
        return None
    if flo * fhi > 0:
        return None               # no root inside a plausible range
    for _ in range(500):
        mid = (lo + hi) / 2.0
        fm = _npv(mid, yf)
        if abs(fm) < 1e-14:
            return mid
        if flo * fm < 0:
            hi, fhi = mid, fm
        else:
            lo, flo = mid, fm
    return (lo + hi) / 2.0


MIN_IRR_DAYS = 365          # below one year, an annualised IRR misleads


def net_irr(calls: Iterable[Flow], distributions: Iterable[Flow],
            ending_nav: float, as_of: date | str,
            min_days: int = MIN_IRR_DAYS) -> float | None:
    """Net IRR for an LP capital account. Returns None when IRR is not meaningful.

    calls          : (date, positive amount) -- signed negative internally
    distributions  : (date, positive amount)
    ending_nav     : terminal inflow at `as_of`

    Why the horizon guard: IRR is an ANNUALISED rate. Over a 90-day window a
    modest gain annualises to an absurd number, which is why ILPA reporting shows
    ITD IRR alongside QTD/YTD *value* movements (contributions, distributions, NAV
    change) rather than an annualised QTD rate. Ratios (DPI/TVPI/RVPI) are
    meaningful at any window; the rate is not. Returning None is deliberate --
    an explicit absence beats a confident wrong number.
    """
    flows: list[Flow] = [(_as_date(d), -abs(float(a))) for d, a in calls]
    flows += [(_as_date(d), abs(float(a))) for d, a in distributions]
    if ending_nav:
        flows.append((_as_date(as_of), abs(float(ending_nav))))
    return xirr(flows, min_days=min_days)


# ------------------------------------------------------------------ ratios
def dpi(contributed: float, distributed: float) -> float | None:
    """Distributions to Paid-In."""
    return None if not contributed else distributed / contributed


def rvpi(contributed: float, nav: float) -> float | None:
    """Residual Value to Paid-In."""
    return None if not contributed else nav / contributed


def tvpi(contributed: float, distributed: float, nav: float) -> float | None:
    """Total Value to Paid-In. Identity: TVPI == DPI + RVPI."""
    return None if not contributed else (distributed + nav) / contributed


def moic(cost: float, fair_value: float, realized: float = 0.0) -> float | None:
    """Multiple on Invested Capital, for a portfolio position."""
    return None if not cost else (fair_value + realized) / cost


# ------------------------------------------------------------------ periods
def period_window(basis: str, period_end: date | str,
                  inception: date | str | None = None) -> tuple[date | None, date]:
    """ILPA requires QTD / YTD / ITD. Returns (start_exclusive, end_inclusive).

    QTD: from the start of the calendar quarter containing period_end.
    YTD: from 1 January of period_end's year.
    ITD: from inception (None start = unbounded).
    """
    pe = _as_date(period_end)
    b = basis.upper()
    if b == "QTD":
        q_start_month = 3 * ((pe.month - 1) // 3) + 1
        return date(pe.year, q_start_month, 1), pe
    if b == "YTD":
        return date(pe.year, 1, 1), pe
    if b == "ITD":
        return (_as_date(inception) if inception else None), pe
    raise ValueError(f"unknown basis {basis!r} (expected QTD, YTD or ITD)")


def flows_in_window(flows: Iterable[Flow], start: date | None, end: date) -> list[Flow]:
    """Filter flows to a window. `start` is inclusive; None means unbounded."""
    out = []
    for d, a in flows:
        dd = _as_date(d)
        if dd <= end and (start is None or dd >= start):
            out.append((dd, float(a)))
    return out
