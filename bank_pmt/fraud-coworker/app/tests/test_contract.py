"""AC-2: on FRAUD_DEMO_DATA=mock every route validates against Pydantic models, and the scoring models'
field names equal the gate 1 Interface field names exactly. The Interface is parsed from
`prd_gate1.md` (the contract's source), not restated here, so a change there fails this test."""

import json
import re

import pytest

from fraud_false_decline_demo.backend import models
from fraud_false_decline_demo.backend.contract import (
    InhouseReason,
    ScoringRequest,
    ScoringResponse,
    SourceScore,
    TimingMs,
)

from .conftest import REPO_ROOT


def _interface_tables() -> tuple[dict[str, str], dict[str, str]]:
    text = (REPO_ROOT / "docs" / "build-history" / "prd_gate1.md").read_text()
    section = text.split("### Interface", 1)[1].split("### Data model", 1)[0]
    req_block = section.split("**Scoring request**", 1)[1].split("Example:", 1)[0]
    resp_block = section.split("**Scoring response**", 1)[1].split("The MLflow signature", 1)[0]

    def rows(block: str) -> dict[str, str]:
        out: dict[str, str] = {}
        for line in block.splitlines():
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 3 or not cells[0].startswith("`"):
                continue
            for name in re.findall(r"`([a-z_]+)`", cells[0]):
                out[name] = cells[2]
        return out

    return rows(req_block), rows(resp_block)


def _braced(notes: str) -> set[str]:
    m = re.search(r"\{([^}]*)\}", notes)
    assert m, f"no {{...}} field list in {notes!r}"
    return {f.strip() for f in m.group(1).split(",")}


REQ, RESP_ALL = _interface_tables()
# Returned only when the request sets explain=full (gate 1 Interface, Genie A20); the app's default call is
# top5, so the response model carries the default field set.
EXPLAIN_FULL_ONLY = {"inhouse_contributions"}
OPTIONAL_REQ = {"replay_ref"}  # A19: optional in the Interface; absent means the online store path
RESP = {k: v for k, v in RESP_ALL.items() if k not in EXPLAIN_FULL_ONLY}


def test_interface_parsed():
    assert len(REQ) == 14 and "network_di_reason_code" in REQ and "replay_ref" in REQ
    assert "Absent, null or blank" in REQ["replay_ref"]
    assert len(RESP) == 18 and {"scores", "disclaimer", "routing_version"} <= set(RESP)
    assert EXPLAIN_FULL_ONLY <= set(RESP_ALL) and "explain=full" in RESP_ALL["inhouse_contributions"]


def test_mock_matches_gate1_interface(client):
    # Model field names equal the Interface exactly.
    assert set(ScoringRequest.model_fields) == set(REQ)
    assert set(ScoringResponse.model_fields) == set(RESP)
    assert set(SourceScore.model_fields) == _braced(RESP["scores"])
    assert set(InhouseReason.model_fields) == _braced(RESP["inhouse_reasons"])
    assert set(TimingMs.model_fields) == _braced(RESP["timing_ms"])

    # Every route's response validates against its model.
    feed = models.FeedOut.model_validate(client.get("/api/feed").json())
    hero = feed.items[0].request.authorization_id
    p = models.ProposalsOut.model_validate(client.get("/api/proposals").json()).proposals[0]
    calls = [
        (models.FeedOut, client.get("/api/feed?limit=200")),
        (models.AuthorizationOut, client.get(f"/api/auth/{hero}")),
        (models.ComparisonOut, client.get("/api/comparison")),
        (models.ProposalsOut, client.get("/api/proposals")),
        (models.RoutingOut, client.get("/api/routing")),
        (models.FeedStateOut, client.post("/api/feed/start")),
        (models.FeedStateOut, client.post("/api/feed/stop")),
        (models.ApproveOut, client.post(f"/api/proposals/{p.proposal_id}/approve", json={"proposal_hash": p.proposal_hash})),
        (models.ErrorOut, client.post("/api/routing", json={"proposal_id": p.proposal_id})),
    ]
    for model, r in calls:
        assert r.status_code in (200, 403), (r.request.url, r.status_code, r.text)
        model.model_validate(r.json())

    # The raw JSON carries exactly the Interface names, nothing renamed or added.
    for item in client.get("/api/feed?limit=200").json()["items"] + [client.get(f"/api/auth/{hero}").json()]:
        assert set(REQ) - OPTIONAL_REQ <= set(item["request"]) <= set(REQ)
        assert set(item["response"]) == set(RESP)
        assert {s["source"] for s in item["response"]["scores"]} == {"network_di", "plaid", "ews", "issuer_inhouse"}
        for s in item["response"]["scores"]:
            assert set(s) == _braced(RESP["scores"])
            assert s["simulated"] is (s["source"] != "issuer_inhouse")
        assert all(set(r) == _braced(RESP["inhouse_reasons"]) for r in item["response"]["inhouse_reasons"])
        assert len(item["response"]["inhouse_reasons"]) == 5
        assert item["response"]["disclaimer"] == (
            "All vendor scores simulated. Score and recommendation only; the issuer authorization host decides."
        )


def test_json_string_nested_fields_accepted(client):
    """Gate 1 R7: nested fields may arrive JSON-encoded. Same names, same result."""
    resp = client.get("/api/feed?limit=1").json()["items"][0]["response"]
    as_strings = {**resp, **{k: json.dumps(resp[k]) for k in ("scores", "inhouse_reasons", "timing_ms")}}
    assert ScoringResponse.model_validate(as_strings) == ScoringResponse.model_validate(resp)


@pytest.mark.parametrize("bad", [{"extra_field": 1}, {"scores": []}])
def test_contract_rejects_drift(client, bad):
    resp = client.get("/api/feed?limit=1").json()["items"][0]["response"]
    with pytest.raises(ValueError):
        ScoringResponse.model_validate({**resp, **bad})


def test_replay_ref_optional_and_request_still_strict(client):
    """A19: `replay_ref` is the one optional request field. Absent and null validate as the online store path;
    any other added field is still drift."""
    req = client.get("/api/feed?limit=1").json()["items"][0]["request"]
    base = {k: v for k, v in req.items() if k != "replay_ref"}
    assert ScoringRequest.model_validate(base).replay_ref is None
    assert ScoringRequest.model_validate({**base, "replay_ref": None}).replay_ref is None
    ref = str(base["authorization_id"])
    assert ScoringRequest.model_validate({**base, "replay_ref": ref}).replay_ref == ref
    with pytest.raises(ValueError):
        ScoringRequest.model_validate({**base, "extra_field": 1})


def test_segment_with_no_fraud_has_no_catch():
    # Live fraud.segment_metrics (10/22): 128 of 290 rows had no fraud in the window, so catch is NULL, not 0.
    row = dict(segment_code="T1MDGRO", score_source="network_di", n_auth=4139, n_good=4139, n_fraud=0, declined_good=0,
               declined_fraud=0, false_decline_rate=0.0, fraud_catch=None, approval_rate=1.0, is_hero_segment=False)
    assert models.SegmentMetric.model_validate(row).fraud_catch is None
