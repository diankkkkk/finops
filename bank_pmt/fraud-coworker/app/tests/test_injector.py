"""FR-4 next-authorization injector, Phase A half of AC-27 (the gate half drives the deployed endpoint).

`POST /api/feed/inject-next` sends the one recorded hero-cohort good authorization through the scorer and
appends it to the feed. At routing version 1 the scorer declines it; after the approval writes version 2
the same record is approved by the issuer model. `picked_at` is the version-1 response recorded with the
pick, so beat 4 can say "Routing version 1: decline. Version 2: approve." from two records, not a guess.

Live runs on fakes: the pick read and the feed append run as the app SP, the response is whatever the
endpoint returns (a planted `review` shows as `review`), and the route still needs a user token."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend.datasource import MockDataSource
from fraud_false_decline_demo.backend.models import InjectOut
from fraud_false_decline_demo.backend.routing import HERO_SEGMENTS

from . import fakes

USER = {"X-Forwarded-Access-Token": "user-obo-token-for-tests", "X-Forwarded-Email": "spencer.cook@databricks.com"}


def _approve(ds: MockDataSource) -> None:
    p = ds.proposals().proposals[0]
    ds.approve(p.proposal_id, p.proposal_hash, "spencer.cook@databricks.com")


def _issuer(out: InjectOut) -> float:
    return next(s.score for s in out.item.response.scores if s.source == "issuer_inhouse")


def test_mock_record_is_declined_at_v1_and_approved_after_the_approval():
    ds = MockDataSource()
    before = ds.inject_next()
    item = before.item
    # The pick rule: a hero-cohort good authorization in a routed segment that version 1 declined.
    assert item.context.is_hero_cohort and not item.context.is_fraud
    assert item.response.segment_code in HERO_SEGMENTS
    assert (item.response.routing_version, item.response.recommendation) == ("1", "decline")
    v1 = item.response
    network = next(x.score for x in v1.scores if x.source == "network_di")
    # A2: the version-N side carries its own figures, read from the recorded response.
    assert before.picked_at.model_dump() == {"routing_version": "1", "recommendation": "decline",
                                             "deciding_source": "network_di_rules", "deciding_score": network,
                                             "decline_threshold": v1.decline_threshold, "issuer_score": _issuer(before)}
    assert before.picked_at.deciding_score >= before.picked_at.decline_threshold

    _approve(ds)
    after = ds.inject_next()
    r = after.item.response
    assert (r.routing_version, r.recommendation, r.deciding_source) == ("2", "approve", "issuer_inhouse")
    assert _issuer(after) < r.review_threshold and after.item.context.auth_status == "approved"
    assert after.picked_at == before.picked_at  # the version-N side is the recorded response, unchanged
    assert after.item.request == before.item.request

    # Both sends are in the feed, newest first, and the detail view opens the latest one.
    feed = ds.feed(60).items
    sent = [(a.request.authorization_id, a.response.routing_version) for a in feed[:2]]
    assert sent == [(item.request.authorization_id, "2"), (item.request.authorization_id, "1")]
    assert ds.authorization(item.request.authorization_id).response.routing_version == "2"


def test_mock_injected_item_keeps_its_place_as_the_stream_moves():
    t = [0.0]
    ds = MockDataSource(clock=lambda: t[0], rate_per_s=1.0)
    ds.start_feed()
    out = ds.inject_next()
    t[0] = 5.0
    feed = ds.feed(60).items
    ids = [a.request.authorization_id for a in feed]
    assert ids.index(out.item.request.authorization_id) == 5  # five stream items arrived after it
    assert len(feed) == 40 + 5 + 1 and len(ds.feed(10).items) == 10


def _live(json_strings: bool = False) -> tuple[Any, fakes.LivePlane]:
    plane = fakes.live_plane(fakes.Tables.from_fixtures(json_strings=json_strings))
    return plane.source.bind(fakes_identity()), plane


def fakes_identity():
    from fins_coworker import OBOIdentity

    return OBOIdentity.from_headers({k.lower(): v for k, v in USER.items()})


@pytest.mark.parametrize("json_strings", [False, True], ids=["nested", "json_string"])
def test_live_inject_scores_through_the_endpoint_and_appends_as_app_sp(json_strings):
    live, plane = _live(json_strings)
    mock = MockDataSource()
    out = live.inject_next()

    # Same record, same response, same body as mock at version 1.
    assert out.model_dump() == mock.inject_next().model_dump()
    picked = json.loads(plane.tables.injector_pick[0]["request"])
    # A19: the pick is sent as a replay of itself, at its recorded timestamp.
    sent = {**picked, "replay_ref": str(picked["authorization_id"])}
    assert plane.service.serving_endpoints.queries == [("fraud-demo-scoring", [sent])]
    assert out.item.request.model_dump() == sent
    routes = [(e.route, e.token) for e in plane.log]
    assert routes == [("injector_pick", fakes.SERVICE_TOKEN), ("inject_append", fakes.SERVICE_TOKEN)]
    append = plane.log[-1]
    assert "INSERT INTO fraud_ops.feed_event" in append.statement and append.statement.rstrip().endswith("true)")
    assert append.parameters["routing_version"] == ("STRING", "1")
    assert json.loads(append.parameters["context"][1] or "{}")["auth_status"] == "declined"
    (row,) = plane.tables.injected
    assert row["injected"] and int(row["authorization_id"]) == out.item.request.authorization_id

    # After the approval the endpoint serves version 2; the app shows exactly that.
    _approve(mock)
    v2 = mock.inject_next()
    pick_id = out.item.request.authorization_id
    plane.tables.predictions[pick_id] = fakes.served(v2.item.response.model_dump(), json_strings)
    after = live.inject_next()
    assert after.item.response.model_dump() == v2.item.response.model_dump()
    assert after.item.context.auth_status == "approved" and after.picked_at.recommendation == "decline"
    # A2: the version-N side is the stored pick response (fraud_ops.injector_pick), never the response now.
    stored = json.loads(plane.tables.injector_pick[0]["response"]) if isinstance(plane.tables.injector_pick[0]["response"], str) \
        else plane.tables.injector_pick[0]["response"]
    assert after.picked_at == out.picked_at
    assert (after.picked_at.routing_version, after.picked_at.decline_threshold) == (stored["routing_version"], stored["decline_threshold"])
    assert after.picked_at.decline_threshold != after.item.response.decline_threshold
    # The appended rows read back through the feed, newest first.
    feed = live.feed(5).items
    assert [a.response.routing_version for a in feed[:2]] == ["2", "1"]


def test_live_response_is_the_endpoints_never_predicted():
    live, plane = _live()
    pick_id = json.loads(plane.tables.injector_pick[0]["request"])["authorization_id"]
    recorded = dict(plane.tables.predictions[pick_id])
    plane.tables.predictions[pick_id] = {**recorded, "recommendation": "review"}
    out = live.inject_next()
    assert out.item.response.recommendation == "review" and out.item.context.auth_status == "referral"
    assert out.picked_at.recommendation == "decline"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    plane = fakes.live_plane()
    with TestClient(app) as c:
        app.state.datasource = plane.source
        yield c, plane


def test_live_route_needs_a_user_and_a_pick(client):
    c, plane = client
    r = c.post("/api/feed/inject-next")
    assert r.status_code == 401 and r.json() == {"error": "user_identity_required"}
    assert plane.log == [] and plane.service.serving_endpoints.queries == []

    r = c.post("/api/feed/inject-next", headers=USER)
    assert r.status_code == 200, r.text
    InjectOut.model_validate(r.json())

    plane.tables.injector_pick.clear()
    r = c.post("/api/feed/inject-next", headers=USER)
    assert r.status_code == 503 and r.json()["error"] == "not_ready"


def test_mock_route(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        r = c.post("/api/feed/inject-next")
        assert r.status_code == 200
        assert InjectOut.model_validate(r.json()).item.response.recommendation == "decline"
