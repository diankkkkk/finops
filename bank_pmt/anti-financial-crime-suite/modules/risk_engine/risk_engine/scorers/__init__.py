"""Scorer implementations behind the :class:`~risk_engine.core.scorer.RiskScorer` interface.

``deterministic`` is the v0 champion (transparent, config-driven). ``ml`` is the challenger seam
(a learned model, trained once the institution has real outcome labels) — same interface, so it
drops in with no change to the persist/serving/orchestration layers.
"""
