"""Feature-extraction layer: governed tables → a fixed numeric feature vector per customer.

``feature_sql`` holds the named SELECTs (no ``SELECT *`` — rule 3); ``extract`` runs them, resolves
geography to a pinned country-risk tier, and assembles :class:`~risk_engine.core.schemas.RiskFeatures`.
Kept separate from the scorer so the input contract is inspectable and the same features feed the
deterministic champion and any ML challenger.
"""
