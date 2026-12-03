"""GAPS P1-14: the live read cache on the live data source, and the fraud tile's cache policy. The cache itself (identity
keying, stale-while-revalidate, invalidation, revoked tokens) is the kit's and is tested there. A poll inside the fresh
window runs no statement; nothing read under one token is served to another; writes invalidate. OBO clients are reused
for the same token only, and never stand in for another token or the app SP."""

from typing import Any

from fastapi.testclient import TestClient
from fins_coworker.mechanics.read_cache import ReadCache, Window, routes_without_window
import pytest

from fraud_false_decline_demo.backend.live import warehouse as wh
from fraud_false_decline_demo.backend.live.read_cache import MAX_STALE_S, WINDOWS

from . import fakes

USER_A = {"X-Forwarded-Access-Token": "token-analyst-a", "X-Forwarded-Email": "a@databricks.com"}
USER_B = {"X-Forwarded-Access-Token": "token-analyst-b", "X-Forwarded-Email": "b@databricks.com"}


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


class Deferred:
    """A submit that runs background refreshes only when the test says so."""

    def __init__(self) -> None:
        self.jobs: list[Any] = []

    def __call__(self, fn: Any) -> None:
        self.jobs.append(fn)


@pytest.fixture
def cached(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    clock, bg = Clock(), Deferred()
    plane = fakes.live_plane(cache=ReadCache(WINDOWS, clock=clock, submit=bg))
    with TestClient(app) as c:
        app.state.datasource = plane.source
        yield c, plane, clock, bg


def _routes(plane: fakes.LivePlane) -> list[str]:
    return [e.route for e in plane.log]


def test_feed_polls_inside_the_window_run_one_statement_and_detail_needs_none(cached):
    c, plane, clock, _ = cached
    first = c.get("/api/feed", params={"limit": 20}, headers=USER_A)
    assert first.status_code == 200
    c.get("/api/feed", params={"limit": 20}, headers=USER_A)
    c.get("/api/feed/summary", params={"limit": 20}, headers=USER_A)
    assert _routes(plane).count("feed") == 1
    auth_id = first.json()["items"][3]["request"]["authorization_id"]
    detail = c.get(f"/api/auth/{auth_id}", headers=USER_A)
    assert detail.status_code == 200 and detail.json()["request"]["authorization_id"] == auth_id
    assert "authorization" not in _routes(plane)
    assert all(e.token == USER_A["X-Forwarded-Access-Token"] for e in plane.log)


def test_another_user_reads_under_their_own_token(cached):
    c, plane, _, _ = cached
    c.get("/api/feed", params={"limit": 20}, headers=USER_A)
    c.get("/api/comparison", headers=USER_A)
    n = len(plane.log)
    r = c.get("/api/feed", params={"limit": 20}, headers=USER_B)
    c.get("/api/comparison", headers=USER_B)
    assert r.status_code == 200
    mine = plane.log[n:]
    assert [e.route for e in mine] == ["feed", "comparison"]
    assert all(e.token == USER_B["X-Forwarded-Access-Token"] for e in mine)
    assert {u.token for u in plane.user_clients} == {USER_A["X-Forwarded-Access-Token"], USER_B["X-Forwarded-Access-Token"]}
    assert not any(e.token == fakes.SERVICE_TOKEN for e in plane.log if e.route in ("feed", "comparison"))


def test_starting_the_feed_invalidates_the_feed_and_the_job_state(cached):
    c, plane, _, _ = cached
    assert c.get("/api/feed", headers=USER_A).json()["streaming"] is False
    assert c.post("/api/feed/start", headers=USER_A).status_code == 200
    after = c.get("/api/feed", headers=USER_A)
    assert after.json()["streaming"] is True
    assert _routes(plane).count("feed") == 2


def test_a_cached_read_still_needs_a_user_token(cached):
    c, plane, _, _ = cached
    c.get("/api/feed", headers=USER_A)
    r = c.get("/api/feed", headers={"X-Forwarded-Email": "a@databricks.com"})
    assert r.status_code == 401 and r.json() == {"error": "user_identity_required"}


def test_obo_client_is_reused_per_token_and_rebuilt_after_its_ttl(monkeypatch):
    plane = fakes.live_plane()
    w = plane.source._warehouse
    ida, idb = fakes.obo_identity(USER_A), fakes.obo_identity(USER_B)
    a1, a2, b1 = w.as_user(ida).client, w.as_user(ida).client, w.as_user(idb).client
    assert a1 is a2 and a1 is not b1 and a1.token != b1.token
    assert a1 is not plane.service and b1 is not plane.service
    monkeypatch.setattr(wh, "CLIENT_TTL_S", 0)
    assert w.as_user(ida).client is not a1


def test_no_route_serves_older_than_a_minute():
    assert MAX_STALE_S == 60.0 and all(w.stale_s <= MAX_STALE_S for w in WINDOWS.values())
    assert WINDOWS["authorization"].stale_s <= 60.0


def test_every_route_the_live_data_source_caches_has_a_window():
    # Live 10/24: the chat's injector_pick read used a route with no window, so every read raised KeyError and the name
    # lookup silently fell back to the feed. Every route name passed to the cache must be in WINDOWS.
    import re
    from pathlib import Path

    src = (Path(__file__).resolve().parents[1] / "src" / "fraud_false_decline_demo" / "backend" / "datasource.py").read_text()
    routes = set(re.findall(r'self\._read\(\s*"(\w+)"', src)) | set(re.findall(r'self\._cache\.get\(\s*"(\w+)"', src))
    assert routes and not routes_without_window(routes, WINDOWS), routes_without_window(routes, WINDOWS)


def test_the_policy_windows_are_accepted_by_the_kit_cache():
    ReadCache(WINDOWS, submit=Deferred(), max_stale_s=MAX_STALE_S)
    assert isinstance(WINDOWS["feed"], Window)
