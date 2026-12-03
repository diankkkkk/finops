"""Parameterized SQL on the bundle's SQL warehouse, under one of two identities that never mix.

`as_user(identity)` runs as the signed-in user through the kit's fail-closed OBO policy: no token, or a
token the workspace will not take, raises instead of falling back to the app service principal.
`as_app()` runs as the app service principal and is kept for the startup probe.

Values only ever travel as statement parameters. The catalog is a statement field, never SQL text, so
no catalog literal lives in app code. Tokens are never logged: log lines carry the route tag and the
statement id only.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from databricks.sdk.service.sql import (
    Disposition,
    Format,
    QueryTag,
    StatementParameterListItem,
    StatementState,
)
from fins_coworker import IdentityConfig, OBOIdentity, OBOIdentityPolicy
from fins_coworker.mechanics.read_cache import identity_key
from fins_coworker.stale_scopes import StaleScopes, raise_if_stale_scopes

from .timing import logger

APP_TAG = "fraud-false-decline-demo"
# OBO clients kept per token hash (GAPS P1-14): a new client per request opened a new TLS connection to the
# workspace for every statement. A client is only ever reused for the same token.
CLIENT_CACHE_MAX = 128
CLIENT_TTL_S = 15 * 60
_INTS = {"BYTE", "SHORT", "INT", "LONG"}
_FLOATS = {"FLOAT", "DOUBLE", "DECIMAL"}
_DONE = {StatementState.SUCCEEDED, StatementState.FAILED, StatementState.CANCELED, StatementState.CLOSED}


class UserIdentityRequired(Exception):
    """A live read arrived without a signed-in-user token (401 `user_identity_required`)."""


# A stale signed-in token (the scope markers, StaleScopes and raise_if_stale_scopes) is the kit's domain-free helper
# fins_coworker.stale_scopes (kit issue #88). The UI shows one banner with "Refresh my sign-in" on that answer.


# A warehouse statement still running after this many seconds means the warehouse was stopped (a cold wake).
SLOW_S = 1.5

# The startup probe only (live startup): a stopped SQL warehouse takes minutes to start, so its SELECT 1 polls for this
# long in total (after the submit's own 30 s wait), then fails. Databricks Apps caps a deployment's health check at 300 s
# (timeout_seconds, default and maximum 300; Databricks Apps app-runtime docs), so the
# worst case here is 30 s + 240 s, under that cap. Normal request queries keep the 60 s deadline.
STARTUP_PROBE_S = 240.0
STARTUP_PROBE_POLL_S = 5.0


class WarehouseError(RuntimeError):
    def __init__(self, error_code: str | None, message: str):
        super().__init__(f"{error_code or 'ERROR'}: {message}")
        self.error_code = error_code


def _param(name: str, value: Any) -> StatementParameterListItem:
    if value is None:
        return StatementParameterListItem(name=name, value=None, type="STRING")
    if isinstance(value, bool):
        return StatementParameterListItem(name=name, value="true" if value else "false", type="BOOLEAN")
    if isinstance(value, int):
        return StatementParameterListItem(name=name, value=str(value), type="BIGINT")
    if isinstance(value, float):
        return StatementParameterListItem(name=name, value=repr(value), type="DOUBLE")
    return StatementParameterListItem(name=name, value=str(value), type="STRING")


def _cast(type_name: str, value: str | None) -> Any:
    if value is None:
        return None
    if type_name in _INTS:
        return int(value)
    if type_name in _FLOATS:
        return float(value)
    if type_name == "BOOLEAN":
        return value.lower() == "true"
    return value


WAKE_ROUTE = "wake"


def _query_tags(route: str) -> list[QueryTag]:
    return [QueryTag(key="app", value=APP_TAG), QueryTag(key="route", value=route)]


def _workspace_client(**kwargs: Any) -> Any:
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient(**kwargs)


@dataclass(frozen=True)
class Session:
    """One identity's handle on the warehouse. `principal` is `user` or `app`, for logs and tests."""

    client: Any
    principal: str
    warehouse: Warehouse

    def query(self, route: str, sql: str, **params: Any) -> list[dict[str, Any]]:
        return self.warehouse._run(self, route, sql, params)


class Warehouse:
    # Class defaults, so an instance built without __init__ (the tests' Warehouse.__new__) still polls on real time.
    _clock: Callable[[], float] = time.monotonic
    _sleep: Callable[[float], None] = time.sleep

    def __init__(self, service_client: Any, warehouse_id: str, catalog: str,
                 client_factory: Callable[..., Any] | None = None, wait_timeout: str = "30s",
                 poll_s: float = 0.5, deadline_s: float = 60.0,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep):
        factory: Callable[..., Any] = client_factory or _workspace_client
        self.warehouse_id, self.catalog = warehouse_id, catalog
        self._service = service_client
        self._wait, self._poll, self._deadline = wait_timeout, poll_s, deadline_s
        self._clock, self._sleep = clock, sleep  # injected by the tests, so no test really sleeps
        # Reads only use `user_client`; the group fields matter to the broker, not here.
        self._policy = OBOIdentityPolicy(
            service_client=service_client, client_factory=factory,
            config=IdentityConfig(seed_identity="", analysts_group="", admin_group="", fall_closed=True),
        )
        self._clients: OrderedDict[str, tuple[Any, float]] = OrderedDict()
        self._clients_lock = threading.Lock()

    def as_user(self, identity: OBOIdentity | None) -> Session:
        token = identity.token_value() if identity is not None else None
        if not token or not token.strip():
            raise UserIdentityRequired("no x-forwarded-access-token on a live read")
        return Session(self._user_client_for(token), "user", self)

    def _user_client_for(self, token: str) -> Any:
        """The OBO client for this token, built by the kit's fail-closed policy (auth_type pat) and reused for
        the same token only, so its HTTP connection stays open between statements."""
        key = identity_key(token) or ""
        now = time.monotonic()
        with self._clients_lock:
            hit = self._clients.get(key)
            if hit is not None and now - hit[1] < CLIENT_TTL_S:
                self._clients.move_to_end(key)
                return hit[0]
        client = self._policy.user_client(token, allow_service_principal=False)
        with self._clients_lock:
            self._clients[key] = (client, now)
            self._clients.move_to_end(key)
            while len(self._clients) > CLIENT_CACHE_MAX:
                self._clients.popitem(last=False)
        return client

    def user_client(self, token: str) -> Any:
        """A workspace client on one user token, for the approval attestor's `/Me` (never the app SP). Reuses the same
        per-token client as the reads (GAPS perf 2026-10-24): a `/Me` no longer builds a new client and connection."""
        return self._user_client_for(token)

    def as_app(self) -> Session:
        return Session(self._service, "app", self)

    def wake(self, deadline_s: float = 60.0, on_slow: Callable[[], None] | None = None) -> None:
        """Wake on arrival: a trivial statement as the app SP, submitted with no wait. A stopped serverless warehouse starts
        on the submit (the SP's CAN_USE is enough; nothing is started or granted here). Polls until the statement ends, so
        the caller's thread (the background wake) can time it; a request never waits on it. on_slow fires once when the
        statement is still running after SLOW_S seconds: the warehouse was stopped, so this wake is a cold one."""
        api = self.as_app().client.statement_execution
        resp = api.execute_statement(statement="SELECT 1", warehouse_id=self.warehouse_id, wait_timeout="0s",
                                     disposition=Disposition.INLINE, format=Format.JSON_ARRAY,
                                     query_tags=_query_tags(WAKE_ROUTE))
        resp = self._await(api, resp, WAKE_ROUTE, deadline_s, on_slow)
        # A wake is done only when its statement succeeded: FAILED, CANCELED and CLOSED are not a warm warehouse (PR #1 review).
        if resp.status.state != StatementState.SUCCEEDED:
            raise WarehouseError("WAKE", f"the wake statement ended {resp.status.state.value}")

    def _await(self, api: Any, resp: Any, route: str, deadline_s: float, on_slow: Callable[[], None] | None = None,
               poll_s: float | None = None) -> Any:
        """Polls a submitted statement until it ends. The one poll loop for every statement (the reads, the wake and the
        startup probe): past deadline_s it is cancelled and raises TIMEOUT. on_slow fires once when it is still running
        after SLOW_S seconds."""
        started = self._clock()
        slow_sent = False
        poll = self._poll if poll_s is None else poll_s
        while resp.status is None or resp.status.state not in _DONE:
            if self._clock() - started > deadline_s:
                api.cancel_execution(resp.statement_id)
                raise WarehouseError("TIMEOUT", f"{route} did not finish in {deadline_s:.0f}s")
            if on_slow is not None and not slow_sent and self._clock() - started >= SLOW_S:
                slow_sent = True
                on_slow()
            self._sleep(poll)
            resp = api.get_statement(resp.statement_id)
        return resp

    def startup_probe(self, sql: str, deadline_s: float = STARTUP_PROBE_S,
                      poll_s: float = STARTUP_PROBE_POLL_S) -> list[dict[str, Any]]:
        """`sql` as the app SP, for the startup probe only: it waits up to deadline_s for a cold warehouse to answer
        (PENDING/RUNNING keeps polling) instead of the 60 s request deadline. A real failure still raises WarehouseError."""
        return self._run(self.as_app(), "startup_probe", sql, {}, deadline_s=deadline_s, poll_s=poll_s)

    def _run(self, session: Session, route: str, sql: str, params: dict[str, Any], deadline_s: float | None = None,
             poll_s: float | None = None) -> list[dict[str, Any]]:
        try:
            return self._run_statement(session, route, sql, params, deadline_s, poll_s)
        except StaleScopes:
            raise
        except Exception as e:
            if session.principal == "user":  # only the signed-in user's token can be stale; the app's is not
                raise_if_stale_scopes(e)
            raise

    def _run_statement(self, session: Session, route: str, sql: str, params: dict[str, Any],
                       deadline_s: float | None = None, poll_s: float | None = None) -> list[dict[str, Any]]:
        api = session.client.statement_execution
        resp = api.execute_statement(
            statement=sql, warehouse_id=self.warehouse_id, catalog=self.catalog,
            parameters=[_param(k, v) for k, v in params.items()] or None,
            disposition=Disposition.INLINE, format=Format.JSON_ARRAY, wait_timeout=self._wait,
            query_tags=_query_tags(route),
        )
        resp = self._await(api, resp, route, self._deadline if deadline_s is None else deadline_s, poll_s=poll_s)
        logger.info("warehouse %s as %s: statement %s %s", route, session.principal, resp.statement_id, resp.status.state.value)
        if resp.status.state != StatementState.SUCCEEDED:
            err = resp.status.error
            raise WarehouseError(err.error_code.value if err and err.error_code else None,
                                 (err.message if err else None) or resp.status.state.value)
        columns = [(c.name, c.type_name.value if c.type_name else "STRING") for c in resp.manifest.schema.columns]
        rows: list[list[str | None]] = []
        chunk = resp.result
        while chunk is not None:
            rows.extend(chunk.data_array or [])
            nxt = chunk.next_chunk_index
            chunk = api.get_statement_result_chunk_n(resp.statement_id, nxt) if nxt is not None else None
        return [{name: _cast(t, v) for (name, t), v in zip(columns, row)} for row in rows]
