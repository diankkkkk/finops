"""FR-4: fixtures are generated (deterministically) from the Interface and carry the demo's shape."""

import json

from fraud_false_decline_demo.backend.fixtures import generate
from fraud_false_decline_demo.backend.routing import ALL_SEGMENTS


def test_committed_fixtures_equal_generator_output():
    fresh = generate.generate()
    for name, payload in fresh.items():
        on_disk = json.loads((generate.OUT / f"{name}.json").read_text())
        assert on_disk == json.loads(json.dumps(payload)), f"{name}.json is stale; rerun the generator"


def test_fixture_shape():
    d = generate.generate()
    auths = d["authorizations"]
    assert len(auths) == 2000
    assert len({a["request"]["authorization_id"] for a in auths}) == 2000
    assert all(a["request"]["authorization_id"] < 10**12 for a in auths)
    hero = auths[generate.HERO_INDEX]
    assert hero["request"]["authorization_id"] == 4100231
    assert hero["context"]["is_hero_cohort"] and not hero["context"]["is_fraud"]
    assert hero["response"]["recommendation"] == "decline" and hero["response"]["deciding_source"] == "network_di_rules"
    inhouse = next(s for s in hero["response"]["scores"] if s["source"] == "issuer_inhouse")
    assert inhouse["score"] < hero["response"]["review_threshold"]  # the in-house model would approve
    assert len(d["routing_v1"]) == 72 and {r["segment_code"] for r in d["routing_v1"]} == set(ALL_SEGMENTS)
    assert len(d["segment_metrics"]) == 72 * 4
    (p,) = d["proposals"]
    # Long-tenure cross-border travel, all three channels (Spencer 2026-10-21; the issuer model wins T3PXTRV too).
    assert p["segment_codes"] == ["T3PXTRV", "T3OXTRV", "T3MXTRV"] and {r["segment_code"] for r in p["proposed_rows"]} >= set(p["segment_codes"])
    r = p["replay"]
    assert r["approvals_recovered"] > 0 and r["fraud_caught_proposed"] >= r["fraud_caught_baseline"]
    # Revenue kept is net of the fraud-loss change (DEMO-PRD section 4, S14-S16), at the mean recovered ticket.
    assert r["revenue_kept"] == round(r["approvals_recovered"] * r["avg_ticket"] * 0.02 - r["fraud_loss_delta"], 2)
    tickets = [a["request"]["amount_requested"] for a in auths if generate._recovered(a)]
    assert tickets and r["avg_ticket"] == round(sum(tickets) / len(tickets), 2)
