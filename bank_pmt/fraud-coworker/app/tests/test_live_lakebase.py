"""NFR-9 and the routing read: the app SP's Lakebase credential refreshes off the request path, new
connections use the current one, and `segment_routing_active` rows arrive in the `RoutingRow` shape.

Lane gov V1: the app SP's store only reads. The approval transaction connects as the approvers group role on
a credential minted with the approver's own OBO token, and refuses before any call without one."""

import threading
from datetime import UTC, datetime
from decimal import Decimal

from fraud_false_decline_demo.backend.live import lakebase
import asyncio

import pytest
from fins_coworker import ApprovalDeniedError, OBOIdentity

from fraud_false_decline_demo.backend.live.approval_state import LakebaseApprovalExecutor
from fraud_false_decline_demo.backend.live.lakebase import ApproverLakebase, LakebaseStore
from fraud_false_decline_demo.backend.models import RoutingRow


class _Col:
    def __init__(self, name):
        self.name = name


class _Cursor:
    def __init__(self, rows):
        self.description = [_Col(c) for c in lakebase.ROUTING_COLUMNS]
        self._rows = rows

    def fetchall(self):
        return self._rows


class _Conn:
    def __init__(self, rows, sql_log):
        self._rows, self._log = rows, sql_log

    def execute(self, sql, params=None):
        self._log.append(sql)
        return _Cursor(self._rows)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Pool:
    def __init__(self, rows, **kwargs):
        self.kwargs, self.rows, self.sql = kwargs["kwargs"], rows, []
        self.settings = {k: v for k, v in kwargs.items() if k != "kwargs"}

    def connection(self):
        return _Conn(self.rows, self.sql)

    def check(self):
        pass

    def close(self):
        pass


ROW = ("T3OXTRV", "network_di_rules", Decimal("700.0"), Decimal("650.0"), '[{"name": "cnp_high_amount"}]',
       1001, 2001, 1, datetime(2026, 10, 19, tzinfo=UTC))


def _store(credentials, refresh_s=3600.0):
    pools = []

    def pool_factory(**kw):
        pools.append(_Pool([ROW], **kw))
        return pools[-1]

    store = LakebaseStore("lakebase.test", "fraud_online", "app-sp-id", lambda: next(credentials),
                          refresh_s=refresh_s, pool_factory=pool_factory)
    return store, pools[0]


def test_routing_rows_in_model_shape():
    store, pool = _store(iter(["cred-1"]))
    rows = store.rows()
    assert pool.sql == [lakebase.ROUTING_SQL] and "FROM routing.segment_routing_active" in pool.sql[0]
    r = RoutingRow.model_validate(rows[0])
    assert (r.decline_threshold, r.version_number, r.static_rules) == (700.0, "1", [{"name": "cnp_high_amount"}])
    assert r.updated_at == "2026-10-19T00:00:00+00:00"
    assert pool.kwargs["user"] == "app-sp-id" and pool.kwargs["sslmode"] == "require"
    assert pool.settings["max_lifetime"] == lakebase.MAX_CONN_LIFETIME_S
    store.close()


def test_refresh_window_and_new_connections_use_current_credential():
    assert 30 * 60 <= lakebase.REFRESH_S <= 40 * 60
    assert lakebase.REFRESH_S < lakebase.MAX_CONN_LIFETIME_S < 60 * 60
    store, pool = _store(iter(["cred-1", "cred-2"]))
    assert pool.kwargs["password"] == "cred-1"
    store.refresh()
    assert pool.kwargs["password"] == "cred-2"  # the pool's kwargs: new pooled connections pick it up
    store.close()


def test_refresh_runs_on_a_background_thread():
    minted = threading.Event()
    calls = []

    def credentials():
        calls.append(1)
        if len(calls) > 1:
            minted.set()
        return f"cred-{len(calls)}"

    store = LakebaseStore("h", "d", "u", credentials, refresh_s=0.01,
                          pool_factory=lambda **kw: _Pool([ROW], **kw))
    assert minted.wait(2), "the refresh thread never minted a new credential"
    store.close()


APPROVER = OBOIdentity("spencer.cook@databricks.com", "approver-obo-token")
ENDPOINT = "projects/fraud-demo-online/branches/production/endpoints/primary"


class _Minter:
    """`user_client(token)`: records whose token minted a Lakebase credential, and for which endpoint."""

    def __init__(self):
        self.calls = []

    def __call__(self, token):
        minter = self

        class _Postgres:
            def generate_database_credential(self, endpoint):
                minter.calls.append((token, endpoint))
                return type("Cred", (), {"token": f"pg-cred-for-{token}"})()

        return type("Client", (), {"postgres": _Postgres()})()


class _TxConn:
    def __init__(self):
        self.events = []

    def commit(self):
        self.events.append("commit")

    def rollback(self):
        self.events.append("rollback")

    def close(self):
        self.events.append("close")


def _approver_lakebase():
    minter, connects = _Minter(), []

    def connect_factory(**kw):
        connects.append(kw)
        return _TxConn()

    lb = ApproverLakebase("lakebase.test", "fraud_online", "fraud-demo-approvers", ENDPOINT, minter, connect_factory)
    return lb, minter, connects


def test_app_sp_store_has_no_write_path():
    assert not hasattr(LakebaseStore, "connect")
    store, pool = _store(iter(["cred-1"]))
    store.rows()
    assert all(sql.lstrip().upper().startswith("SELECT") for sql in pool.sql)
    store.close()


def test_approval_connection_is_the_approvers_role_on_the_approvers_own_credential():
    lb, minter, connects = _approver_lakebase()
    lb.connect(APPROVER)
    assert minter.calls == [("approver-obo-token", ENDPOINT)]
    [kw] = connects
    assert kw["user"] == "fraud-demo-approvers" and kw["password"] == "pg-cred-for-approver-obo-token"
    assert kw["autocommit"] is False and kw["sslmode"] == "require" and kw["dbname"] == "fraud_online"


@pytest.mark.parametrize("who", [None, OBOIdentity("33e72d77-0000-4000-8000-00000000a6e7", None),
                                 OBOIdentity("spencer.cook@databricks.com", None), OBOIdentity("spencer.cook@databricks.com", "")])
def test_approval_connection_refuses_without_a_user_token(who):
    lb, minter, connects = _approver_lakebase()
    with pytest.raises(ApprovalDeniedError, match="own Lakebase credential"):
        lb.connect(who)
    assert minter.calls == [] and connects == []


def test_executor_opens_the_approver_connection_only_in_the_consume_step():
    lb, minter, connects = _approver_lakebase()
    executor = LakebaseApprovalExecutor(lambda: lb.connect(APPROVER), ["T3OXTRV"])
    assert connects == []  # built at propose time, nothing opened yet (P11)

    async def consume(state):
        return "done"

    assert asyncio.run(executor.transact(consume)) == "done"
    assert len(connects) == 1 and connects[0]["user"] == "fraud-demo-approvers"
