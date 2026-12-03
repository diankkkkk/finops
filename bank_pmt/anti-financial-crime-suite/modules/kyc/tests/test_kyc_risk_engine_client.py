"""Live risk-feature assembly — the NEW-customer path (no master-data dependency).

A genuine walk-in is not in silver.customers, so assemble_risk_features_live must build the vector
from conversation facts (country → reference tier + the screening outcomes) and never read the
customer master. These tests mock ONLY the country-tier resolver (a reference read) and assert the
vector shape + that a missing tier fails closed to None. No warehouse needed.

The vector carries the session's MINTED customer_id (KYC-<id>): it is a required field of the
endpoint's input schema and a passthrough label echoed on the prediction — it is NOT looked up in any
master data and is NOT a scoring feature, so a brand-new walk-in is still fully scorable.
"""
from __future__ import annotations

import kyc.risk_engine_client as rl


def test_live_vector_from_conversation_facts(monkeypatch):
    # country resolves to a tier (reference read, not customer-specific)
    monkeypatch.setattr(rl, "_resolve_country_tier", lambda *a, **k: ("low", "CR-NL"))
    vec = rl.assemble_risk_features_live(
        segment="retail_sme", country_code="nl", catalog="c", warehouse_id="w",
        customer_id="KYC-abc123", pep_hit=False, sanctions_hit=False, adverse_media_count=0)
    assert vec is not None
    assert vec["country_of_residence"] == "NL"          # normalised
    assert vec["country_risk_level"] == "low"
    assert vec["country_risk_id"] == "CR-NL"
    assert vec["pep_status"] == "none"
    assert vec["sanctions_proximity"] is False
    assert vec["adverse_media_count"] == 0
    # the minted session id is carried (passthrough for the endpoint schema), NOT a master-data read
    assert vec["customer_id"] == "KYC-abc123"


def test_live_vector_carries_screening_hits(monkeypatch):
    monkeypatch.setattr(rl, "_resolve_country_tier", lambda *a, **k: ("high", "CR-XX"))
    vec = rl.assemble_risk_features_live(
        segment="wealth", country_code="XX", catalog="c", warehouse_id="w",
        customer_id="KYC-xyz", pep_hit=True, sanctions_hit=True, adverse_media_count=3)
    assert vec["pep_status"] == "pep"
    assert vec["sanctions_proximity"] is True
    assert vec["adverse_media_count"] == 3
    assert vec["country_risk_level"] == "high"


def test_unresolved_country_fails_closed(monkeypatch):
    # the one hard input: no country tier → None → the agent escalates (never a silent low)
    monkeypatch.setattr(rl, "_resolve_country_tier", lambda *a, **k: (None, None))
    vec = rl.assemble_risk_features_live(
        segment="retail_sme", country_code="", catalog="c", warehouse_id="w", customer_id="KYC-x")
    assert vec is None
