"""AC-4, Phase A half (FR-3 on fakes): in live mode the feed, detail, comparison and proposal reads run as
the calling user's forwarded token, never the app service principal. A request without a user token
gets 401 `user_identity_required` and runs nothing. The token is never logged or echoed.

The Phase B half (`tests/gates/test_gate2_app_live.py`) checks the same thing in the warehouse query
history of the deployed app."""

import logging

import pytest
from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend.models import AuthorizationOut, ComparisonOut, FeedOut, ProposalsOut

from .fakes import CATALOG, SERVICE_TOKEN, live_plane

USER_TOKEN = "user-obo-token-for-tests"
USER = {"X-Forwarded-Access-Token": USER_TOKEN, "X-Forwarded-Email": "spencer.cook@databricks.com"}
OBO_READS = {"feed", "authorization", "comparison", "proposals", "record_audit"}  # CS-6: the record checks read the audit as the user


@pytest.fixture
def live(monkeypatch):
    """The real app and routes, with the lifespan's data source swapped for LiveDataSource on fakes."""
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    plane = live_plane()
    with TestClient(app) as c:
        app.state.datasource = plane.source
        yield c, plane


def _read_all(c, headers):
    feed = c.get("/api/feed", params={"limit": 20}, headers=headers)
    first = feed.json()["items"][0]["request"]["authorization_id"] if feed.status_code == 200 else 1
    return {
        "feed": feed,
        "authorization": c.get(f"/api/auth/{first}", headers=headers),
        "comparison": c.get("/api/comparison", headers=headers),
        "proposals": c.get("/api/proposals", headers=headers),
    }


def test_reads_run_as_calling_user(live):
    c, plane = live
    res = _read_all(c, USER)
    for name, r in res.items():
        assert r.status_code == 200, (name, r.text)
    FeedOut.model_validate(res["feed"].json())
    AuthorizationOut.model_validate(res["authorization"].json())
    ComparisonOut.model_validate(res["comparison"].json())
    ProposalsOut.model_validate(res["proposals"].json())
    assert res["feed"].json()["data_mode"] == "live"

    assert {e.route for e in plane.log} == OBO_READS
    assert all(e.token == USER_TOKEN for e in plane.log), [(e.route, e.token == SERVICE_TOKEN) for e in plane.log]
    assert not any(e.token == SERVICE_TOKEN for e in plane.log)
    assert all(e.catalog == CATALOG and e.warehouse_id == "wh-test" for e in plane.log)
    # OBO clients are built only from the forwarded token, and one client serves that token's requests.
    assert len(plane.user_clients) == 1 and {u.token for u in plane.user_clients} == {USER_TOKEN}
    # The routing version on the feed comes from Lakebase as the app SP, not from the warehouse.
    assert plane.routing_store.reads >= 1


@pytest.mark.parametrize("headers", [{}, {"X-Forwarded-Email": "spencer.cook@databricks.com"},
                                     {"X-Forwarded-Access-Token": "   "}])
def test_live_without_user_token_is_401_and_runs_nothing(live, headers):
    c, plane = live
    calls = [
        c.get("/api/feed", headers=headers),
        c.get("/api/auth/4100003", headers=headers),
        c.get("/api/comparison", headers=headers),
        c.get("/api/proposals", headers=headers),
        c.get("/api/routing", headers=headers),
        c.post("/api/feed/start", headers=headers),
        c.post("/api/feed/stop", headers=headers),
        c.post("/api/proposals/prop-0001/approve", json={"proposal_hash": "x"}, headers=headers),
        c.post("/api/routing", json={"proposal_id": "prop-0001"}, headers=headers),
    ]
    for r in calls:
        assert r.status_code == 401, (r.request.url, r.text)
        assert r.json() == {"error": "user_identity_required"}
    assert plane.log == [] and plane.user_clients == []
    assert plane.routing_store.reads == 0 and plane.feed_jobs.calls == []


def test_mock_mode_needs_no_user_token(client):
    for path in ("/api/feed", "/api/comparison", "/api/proposals", "/api/routing"):
        assert client.get(path).status_code == 200, path


def test_token_never_logged_or_echoed(live, caplog):
    c, _ = live
    with caplog.at_level(logging.DEBUG):
        res = _read_all(c, USER)
    assert all(USER_TOKEN not in r.text for r in res.values())
    logged = "\n".join(rec.getMessage() for rec in caplog.records)
    assert logged, "expected warehouse log lines"
    assert USER_TOKEN not in logged


def test_statement_parameters_are_typed_and_tagged(live):
    c, plane = live
    c.get("/api/feed", params={"limit": 7}, headers=USER)
    c.get("/api/auth/4100003", headers=USER)
    feed, auth = plane.log
    assert feed.parameters == {"limit": ("BIGINT", "7")}
    assert auth.parameters == {"authorization_id": ("BIGINT", "4100003")}
    # Values only travel as parameters: neither literal appears in the SQL text.
    assert "4100003" not in auth.statement and ":authorization_id" in auth.statement
    assert CATALOG not in feed.statement + auth.statement
