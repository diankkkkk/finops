"""FR-5: each route, plus the stream and beat 4 (the next hero-cohort authorization is approved live)."""

from fraud_false_decline_demo.backend.datasource import MockDataSource

HERO = 4100231


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _install(client, clock):
    client.app.state.datasource = MockDataSource(clock=clock, rate_per_s=1.0)


def test_feed_newest_first_with_hero_on_top(client):
    body = client.get("/api/feed?limit=60").json()
    assert body["streaming"] is False and body["cursor"] == 40 and body["total"] == 2000
    assert body["data_mode"] == "mock" and body["routing_version"] == "1"
    first = body["items"][0]
    assert first["request"]["authorization_id"] == HERO
    assert first["context"]["is_hero_cohort"] and not first["context"]["is_fraud"]
    assert first["response"]["recommendation"] == "decline"
    ts = [i["request"]["request_timestamp"] for i in body["items"]]
    assert ts == sorted(ts, reverse=True)


def test_feed_start_stop_advances_and_freezes(client):
    clock = FakeClock()
    _install(client, clock)
    assert client.post("/api/feed/start").json() == {"streaming": True, "cursor": 40}
    clock.t += 5
    assert client.get("/api/feed").json()["cursor"] == 45
    assert client.post("/api/feed/stop").json() == {"streaming": False, "cursor": 45}
    clock.t += 50
    assert client.get("/api/feed").json()["cursor"] == 45


def test_auth_detail_and_404(client):
    body = client.get(f"/api/auth/{HERO}").json()
    scores = {s["source"]: s for s in body["response"]["scores"]}
    assert scores["network_di"]["score"] == 812.0 and scores["network_di"]["reason_code"] == "XB_TRAVEL"
    assert scores["issuer_inhouse"]["score"] < body["response"]["review_threshold"]
    assert body["response"]["deciding_source"] == "network_di_rules"
    assert client.get("/api/auth/1").status_code == 404
    # Not yet streamed: not in the feed, so not served.
    assert client.get("/api/auth/4113996").status_code == 404


def test_comparison_hero_over_declined(client):
    body = client.get("/api/comparison").json()
    assert body["hero_segments"] == ["T3PXTRV", "T3OXTRV", "T3MXTRV"]
    assert len({r["segment_code"] for r in body["segments"]}) == 72
    hero_net = [r for r in body["segments"] if r["is_hero_segment"] and r["score_source"] == "network_di"]
    hero_inh = [r for r in body["segments"] if r["is_hero_segment"] and r["score_source"] == "issuer_inhouse"]
    for net, inh in zip(hero_net, hero_inh):
        assert net["false_decline_rate"] > 3 * inh["false_decline_rate"]
        assert inh["fraud_catch"] >= net["fraud_catch"]


def test_proposals_and_approve(client):
    p = client.get("/api/proposals").json()["proposals"][0]
    assert p["status"] == "pending_approval" and p["segment_codes"] == ["T3PXTRV", "T3OXTRV", "T3MXTRV"]
    r = client.post(f"/api/proposals/{p['proposal_id']}/approve", json={"proposal_hash": p["proposal_hash"]},
                    headers={"X-Forwarded-Email": "approver@issuer.example"})
    assert r.status_code == 200
    body = r.json()
    assert body["routing_version"] == "2" and body["approval"]["approved_by"] == "approver@issuer.example"
    assert body["proposal"]["status"] == "approved" and body["proposal"]["applied_routing_version"] == "2"
    again = client.post(f"/api/proposals/{p['proposal_id']}/approve", json={"proposal_hash": p["proposal_hash"]})
    assert again.status_code == 409 and again.json()["error"] == "already_approved"
    assert client.post("/api/proposals/nope/approve", json={"proposal_hash": "x"}).status_code == 404


def test_routing_route(client):
    body = client.get("/api/routing").json()
    assert body["routing_version"] == "1" and len(body["rows"]) == 72
    assert {r["deciding_source"] for r in body["rows"]} == {"network_di_rules"}


def test_beat4_next_hero_auth_is_approved_live(client):
    clock = FakeClock()
    _install(client, clock)
    p = client.get("/api/proposals").json()["proposals"][0]
    client.post(f"/api/proposals/{p['proposal_id']}/approve", json={"proposal_hash": p["proposal_hash"]})
    client.post("/api/feed/start")
    clock.t += 12
    items = client.get("/api/feed").json()["items"]
    new = [i for i in items if i["response"]["routing_version"] == "2"]
    hero_new = [i for i in new if i["context"]["is_hero_cohort"]]
    assert hero_new, "a hero-cohort authorization should have streamed in after the approval"
    assert all(i["response"]["deciding_source"] == "issuer_inhouse" for i in hero_new)
    assert all(i["response"]["recommendation"] == "approve" for i in hero_new)
    # The hero authorization was scored before the change and keeps its version 1 decline.
    hero = client.get(f"/api/auth/{HERO}").json()["response"]
    assert hero["routing_version"] == "1" and hero["recommendation"] == "decline"


def test_me_and_version(client):
    assert client.get("/api/me").json()["source"] == "mock_default"
    assert client.get("/api/me", headers={"X-Forwarded-Email": "a@b.example"}).json()["email"] == "a@b.example"
    assert client.get("/api/version").status_code == 200
