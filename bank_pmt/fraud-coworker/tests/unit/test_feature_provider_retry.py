"""LakebaseFeatureProvider survives pooled connections killed by a Lakebase suspend or restart:
one retry on a fresh connection after pool.check(), and a second failure still raises."""
from contextlib import contextmanager

import psycopg
import pytest

from src.serving.feature_provider import LakebaseFeatureProvider


class FakeCursor:
    description = [type("D", (), {"name": "segment_code"})()]

    def fetchall(self):
        return [("T3OXTRV",)]


class FakePool:
    def __init__(self, failures):
        self.failures, self.checks, self.calls = failures, 0, 0

    @contextmanager
    def connection(self):
        self.calls += 1
        conn = type("C", (), {})()
        if self.calls <= self.failures:
            def execute(*_a, **_k):
                raise psycopg.OperationalError("terminating connection due to administrator command")
        else:
            def execute(*_a, **_k):
                return FakeCursor()
        conn.execute = execute
        yield conn

    def check(self):
        self.checks += 1


def provider(pool):
    p = LakebaseFeatureProvider.__new__(LakebaseFeatureProvider)
    p.pool = pool
    return p


def test_dead_connection_is_retried_once_on_a_fresh_one():
    pool = FakePool(failures=1)
    assert provider(pool)._fetch("SELECT 1") == (["segment_code"], [("T3OXTRV",)])
    assert (pool.calls, pool.checks) == (2, 1)


def test_second_failure_raises():
    pool = FakePool(failures=2)
    with pytest.raises(psycopg.OperationalError):
        provider(pool)._fetch("SELECT 1")
    assert (pool.calls, pool.checks) == (2, 1)


def test_pool_connections_are_autocommit_with_keepalives():
    """One round trip per lookup: no implicit BEGIN, so the pool has no transaction to roll back on return."""
    from src.serving.feature_provider import connection_kwargs
    kw = connection_kwargs("h", "fraud_online", "u", "tok")
    assert kw["autocommit"] is True
    assert kw["prepare_threshold"] == 0 and kw["sslmode"] == "require" and kw["password"] == "tok"
    assert kw["keepalives"] == 1 and kw["keepalives_idle"] < 60


def test_provider_builds_its_pool_from_connection_kwargs(monkeypatch):
    import psycopg_pool
    seen = {}

    class Pool:
        def __init__(self, kwargs, **_k):
            seen.update(kwargs)

        def wait(self, timeout):
            pass

    monkeypatch.setattr(psycopg_pool, "ConnectionPool", Pool)
    monkeypatch.setattr("src.serving.feature_provider.REFRESH_S", 3600)
    p = LakebaseFeatureProvider(host="h", database="d", endpoint="e", user="u", credential_fn=lambda: "tok")
    p._stop.set()
    assert seen["autocommit"] is True and seen["user"] == "u" and seen["password"] == "tok"


def test_prepared_statements_switch_off_for_the_pooled_host(monkeypatch):
    """LAKEBASE_PREPARE=false: no server-side prepared statements, so a transaction-mode pooler can serve every query."""
    import psycopg_pool
    from src.serving import feature_provider as FP
    assert FP.connection_kwargs("h", "d", "u", "t")["prepare_threshold"] == 0  # default unchanged
    assert FP.connection_kwargs("h", "d", "u", "t", prepare=False)["prepare_threshold"] is None
    seen = {}

    class Pool:
        def __init__(self, kwargs, **_k):
            seen.update(kwargs)

        def wait(self, timeout):
            pass

    monkeypatch.setattr(psycopg_pool, "ConnectionPool", Pool)
    monkeypatch.setattr("src.serving.feature_provider.REFRESH_S", 3600)
    monkeypatch.setenv("LAKEBASE_PREPARE", "false")
    p = FP.LakebaseFeatureProvider(host="h", database="d", endpoint="e", user="u", credential_fn=lambda: "tok")
    assert p.prepare is False and seen["prepare_threshold"] is None
    monkeypatch.delenv("LAKEBASE_PREPARE")
    assert FP.prepared_statements() is True
