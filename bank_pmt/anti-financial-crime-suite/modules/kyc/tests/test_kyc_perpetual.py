"""Unit tests for the perpetual-KYC pure pieces (no Spark): review-cadence config + the month math.

The Spark-bound spine (run_re_cdd / screen_customer) is exercised end-to-end by the periodic_review
job on dev; here we lock the pure logic — the risk-calibrated intervals, the AMLR Art. 26 fail-loud caps,
and the day-clamping date arithmetic — that the job depends on.

Run: ``python3 -m pytest modules/kyc/tests/test_kyc_perpetual.py``.
"""
from __future__ import annotations

from datetime import date

import pytest

from kyc.core import policy
from kyc.orchestration.re_cdd import _add_months


# ── review cadence config ──────────────────────────────────────────────────────
def test_intervals_by_tier():
    assert policy.REVIEW_MONTHS_BY_TIER == {"low": 36, "medium": 24, "substantial": 12, "high": 12}


def test_next_review_months_reads_config():
    assert policy.next_review_months("low") == 36
    assert policy.next_review_months("high") == 12


def test_next_review_months_fails_closed_on_unknown_tier():
    with pytest.raises(ValueError):
        policy.next_review_months("platinum")


def test_cap_invariant_rejects_over_60_months():
    orig = dict(policy.REVIEW_MONTHS_BY_TIER)
    try:
        policy.REVIEW_MONTHS_BY_TIER["medium"] = 72
        with pytest.raises(ValueError, match="5-year cap"):
            policy._validate_review_cadence()
    finally:
        policy.REVIEW_MONTHS_BY_TIER.clear()
        policy.REVIEW_MONTHS_BY_TIER.update(orig)


def test_cap_invariant_rejects_edd_over_12_months():
    orig = dict(policy.REVIEW_MONTHS_BY_TIER)
    try:
        policy.REVIEW_MONTHS_BY_TIER["high"] = 18
        with pytest.raises(ValueError, match="annual-review floor"):
            policy._validate_review_cadence()
    finally:
        policy.REVIEW_MONTHS_BY_TIER.clear()
        policy.REVIEW_MONTHS_BY_TIER.update(orig)


def test_cap_invariant_requires_every_tier():
    orig = dict(policy.REVIEW_MONTHS_BY_TIER)
    try:
        del policy.REVIEW_MONTHS_BY_TIER["low"]
        with pytest.raises(ValueError, match="missing tier"):
            policy._validate_review_cadence()
    finally:
        policy.REVIEW_MONTHS_BY_TIER.clear()
        policy.REVIEW_MONTHS_BY_TIER.update(orig)


# ── date math (dependency-free add_months, day-clamped) ──────────────────────────
def test_add_months_simple():
    assert _add_months(date(2026, 7, 28), 36) == date(2029, 7, 28)   # low tier, triennial
    assert _add_months(date(2026, 7, 28), 12) == date(2027, 7, 28)   # high tier, annual


def test_add_months_clamps_end_of_month():
    assert _add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)    # no Feb 31
    assert _add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)    # leap-year Feb


def test_add_months_year_rollover():
    assert _add_months(date(2026, 11, 15), 24) == date(2028, 11, 15)
    assert _add_months(date(2026, 12, 1), 1) == date(2027, 1, 1)
