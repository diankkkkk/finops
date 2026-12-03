"""AFC Suite — Risk Engine.

Implements the risk-based approach (AMLR Arts. 9-10, AMLA RTS): a single risk score per
customer that calibrates every downstream control (KYC depth, screening thresholds, monitoring
sensitivity, case priority). Sole writer of ``gold.customer_risk_profiles``.

The scorer is pluggable behind :class:`~risk_engine.core.scorer.RiskScorer`: v0 ships a
transparent, config-driven deterministic champion; a learned ML challenger drops in behind the
same interface once the deploying institution has real outcome labels. The methodology
lives in the versioned ``reference`` config the compliance function owns — not in code — so the
engine is a calibratable, explainable, governed model rather than a fixed rulebook.
"""
