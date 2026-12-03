from __future__ import annotations

import json
from pathlib import Path

from demo.onboarding.fixtures import FixtureRegistry
ROOT = Path(__file__).resolve().parents[1]


def test_every_authoritative_fixture_matches_manifest_hash():
    registry = FixtureRegistry(ROOT / "fixtures")
    assert registry.verify_all() == 16


def test_risk_search_population_is_unrelated_and_has_twenty_scored_cases():
    registry = FixtureRegistry(ROOT / "fixtures")
    cases = json.loads(registry.get("risk_case_population").bytes())
    assert len(cases) == 20
    assert all(case["profile"]["risk_profile_id"] for case in cases)
    assert all("walter" not in json.dumps(case).lower() for case in cases)


def test_personal_proof_of_address_matches_the_application():
    registry = FixtureRegistry(ROOT / "fixtures")
    proof_fixture = registry.get("personal_proof_of_address")
    proof = (ROOT / "fixtures/documents/personal_proof_of_address.txt").read_text()
    personal = json.loads(registry.get("personal_form").bytes())
    assert proof_fixture.mime_type == "image/png"
    assert proof_fixture.bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert personal["full_name"] in proof
    assert personal["address"] in proof


def test_transcript_contains_the_downstream_source_of_funds_evidence():
    transcript = FixtureRegistry(ROOT / "fixtures").get("charity_transcript").bytes().decode()
    assert "Four thousand to six thousand dollars a month" in transcript
    assert "partner clinics in Guatemala and Honduras" in transcript
    assert "banks' US correspondents" in transcript
    assert "first eighteen thousand dollars personally" in transcript


def test_business_documents_and_registry_agree():
    registry = FixtureRegistry(ROOT / "fixtures")
    operating_fixture = registry.get("operating_agreement")
    operating_agreement = (ROOT / "fixtures/documents/operating_agreement.txt").read_text()
    source_registry = json.loads(registry.get("business_registry").bytes())
    assert operating_fixture.mime_type == "image/png"
    assert operating_fixture.bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert source_registry["legal_name"] in operating_agreement
    assert source_registry["member_names"][0] in operating_agreement
    assert "100.00 percent" in operating_agreement


def test_all_displayed_evidence_is_a_real_image_source_for_document_ai():
    registry = FixtureRegistry(ROOT / "fixtures")
    fixture_ids = (
        "member_identity", "personal_proof_of_address", "articles_of_organization",
        "operating_agreement", "charity_determination_letter", "charity_funding_plan",
    )
    for fixture_id in fixture_ids:
        fixture = registry.get(fixture_id)
        assert fixture.mime_type == "image/png"
        assert fixture.bytes().startswith(b"\x89PNG\r\n\x1a\n")
        assert len(fixture.bytes()) > 10_000
