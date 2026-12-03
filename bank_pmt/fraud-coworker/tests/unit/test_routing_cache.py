"""AC-14: the routing cache serves the old table below 2.0s after a load and the new one at
2.0s or more, with one backing query per 2s window per process."""
from src.serving.routing_cache import RoutingCache


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class Backing:
    def __init__(self):
        self.version, self.calls = "1", 0

    def __call__(self):
        self.calls += 1
        return {"T3OXTRV": {"routing_version": self.version}, "FALLBACK": {"routing_version": self.version}}


def test_two_second_ttl():
    clock, backing = Clock(), Backing()
    cache = RoutingCache(backing, ttl_s=2.0, clock=clock)
    assert cache.get("T3OXTRV")["routing_version"] == "1"
    assert backing.calls == 1
    start = clock.t
    backing.version = "2"  # backing row changes at t=0 (relative to the load)
    for dt in (0.0, 0.5, 1.0, 1.999):
        clock.t = start + dt
        assert cache.get("T3OXTRV")["routing_version"] == "1", dt
    assert backing.calls == 1
    clock.t = start + 2.0
    assert cache.get("T3OXTRV")["routing_version"] == "2"
    assert backing.calls == 2
    for dt in (2.5, 3.9):
        clock.t = start + dt
        cache.get("T3OXTRV")
    assert backing.calls == 2
    clock.t = start + 4.0
    cache.get("T3OXTRV")
    assert backing.calls == 3


def test_unknown_segment_uses_fallback():
    cache = RoutingCache(Backing(), clock=Clock())
    assert cache.get("T1PDGRO") == cache.table()["FALLBACK"]


def test_background_refresh_keeps_the_request_path_off_the_store():
    """With the refresher keeping up, reads at any age never call the loader on the request path."""
    clock, backing = Clock(), Backing()
    cache = RoutingCache(backing, ttl_s=2.0, clock=clock)
    cache.get("T3OXTRV")
    assert backing.calls == 1
    backing.version = "2"
    for step in range(1, 9):  # refresh every 1.0s, read every 0.5s, for 4 seconds
        clock.t += 0.5
        if step % 2 == 0:
            assert cache.refresh()
        calls = backing.calls
        cache.get("T3OXTRV")
        assert backing.calls == calls, step
    assert cache.get("T3OXTRV")["routing_version"] == "2"


def test_failed_refresh_keeps_the_ttl_bound_and_the_request_path_raises():
    clock, backing = Clock(), Backing()
    cache = RoutingCache(backing, ttl_s=2.0, clock=clock)
    cache.get("T3OXTRV")

    def broken():
        raise RuntimeError("lakebase down")
    cache._loader = broken
    clock.t += 1.0
    assert cache.refresh() is False
    assert cache.get("T3OXTRV")["routing_version"] == "1"  # still inside the ttl
    clock.t += 1.0
    try:
        cache.get("T3OXTRV")
    except RuntimeError:
        pass
    else:
        raise AssertionError("a table past the ttl must reload on the request path and raise")


def test_refresh_stamps_the_time_the_query_started():
    """A slow background query must not make its table look fresher than it is."""
    clock = Clock()

    def slow():
        clock.t += 1.5
        return {"FALLBACK": {"routing_version": "2"}}
    cache = RoutingCache(lambda: {"FALLBACK": {"routing_version": "1"}}, ttl_s=2.0, clock=clock)
    cache.table()
    cache._loader = slow
    clock.t += 0.5
    started = clock.t
    cache.refresh()
    assert cache._loaded_at == started
    assert cache.table()["FALLBACK"]["routing_version"] == "2"  # age 1.5s at the read: served, not reloaded


def test_refresh_interval_must_be_below_the_ttl():
    import pytest
    with pytest.raises(ValueError):
        RoutingCache(Backing(), ttl_s=2.0).start(refresh_s=2.0)
