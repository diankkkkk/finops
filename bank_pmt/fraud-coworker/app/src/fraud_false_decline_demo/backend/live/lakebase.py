"""Lakebase `fraud_online`: the routing read as the app service principal, and the approval transaction's
connection as the approver (lane gov V1, 2026-10-22).

Same shape as gate 1's `LakebaseFeatureProvider`: a psycopg 3 pool whose connection kwargs carry the
current OAuth credential, refreshed by a background thread every `REFRESH_S` (inside the 30 to 40 minute
window of NFR-9, under the 1-hour token life) so no request ever waits on a credential. New connections
pick up the new password; pooled ones retire at `MAX_CONN_LIFETIME_S`.

The app SP holds SELECT only. The active routing row is upserted only under the approvers group's Postgres
role: Lakebase maps a Databricks group to one role, and a member logs in as the group role name with a
credential minted from their own OBO token (app scope `postgres`). Membership is checked at login.

Unverified until Phase B (S2): the env names the app `postgres` resource injects.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from fins_coworker import ApprovalDeniedError, OBOIdentity

from .timing import logger
from .approval_state import ROUTING_COLUMNS

REFRESH_S = 35 * 60
MAX_CONN_LIFETIME_S = 45 * 60
ROUTING_SQL = "SELECT " + ", ".join(ROUTING_COLUMNS) + " FROM routing.segment_routing_active ORDER BY segment_code"


def _row(names: list[str], values: tuple[Any, ...]) -> dict[str, Any]:
    """One `segment_routing_active` row in the `RoutingRow` shape (jsonb and numeric arrive as Python types)."""
    r = dict(zip(names, values))
    for k in ("decline_threshold", "review_threshold"):
        if isinstance(r[k], Decimal):
            r[k] = float(r[k])
    if isinstance(r["static_rules"], str):
        r["static_rules"] = json.loads(r["static_rules"])
    r["version_number"] = str(r["version_number"])
    if r["updated_at"] is not None and not isinstance(r["updated_at"], str):
        r["updated_at"] = r["updated_at"].isoformat()
    return r


class LakebaseStore:
    """`RoutingStore` and `ActiveRouting` for the app: reads only. It has no write path."""

    def __init__(self, host: str, database: str, user: str, credential: Callable[[], str],
                 min_size: int = 1, max_size: int = 4, refresh_s: float = REFRESH_S,
                 pool_factory: Callable[..., Any] | None = None):
        if pool_factory is None:
            from psycopg_pool import ConnectionPool

            pool_factory = ConnectionPool
        self._credential = credential
        self._kwargs: dict[str, Any] = {"host": host, "dbname": database, "user": user, "sslmode": "require",
                                        "password": credential(), "prepare_threshold": 0}
        self.pool = pool_factory(kwargs=self._kwargs, min_size=min_size, max_size=max_size,
                                 max_lifetime=MAX_CONN_LIFETIME_S, open=True, name="lakebase-app")
        self._stop = threading.Event()
        self._refresh_s = refresh_s
        threading.Thread(target=self._refresh_loop, daemon=True, name="lakebase-app-token").start()

    def _refresh_loop(self) -> None:
        while not self._stop.wait(self._refresh_s):
            self.refresh()

    def refresh(self) -> None:
        for attempt in range(5):
            try:
                self._kwargs["password"] = self._credential()
                return
            except Exception as e:  # noqa: BLE001  keep the current credential and retry
                logger.warning("lakebase credential refresh failed (%d/5): %s", attempt + 1, type(e).__name__)
                time.sleep(10 * (attempt + 1))

    def rows(self) -> list[dict[str, Any]]:
        import psycopg

        for attempt in (1, 2):
            try:
                with self.pool.connection() as conn:
                    # ROUTING_SQL selects exactly ROUTING_COLUMNS, in order.
                    return [_row(list(ROUTING_COLUMNS), v) for v in conn.execute(ROUTING_SQL).fetchall()]
            except psycopg.OperationalError:
                # A suspended or restarted compute kills idle connections; one retry on a fresh one.
                if attempt == 2:
                    raise
                self.pool.check()
        return []

    def wake(self) -> None:
        """Wake on arrival: one SELECT 1 on the app's own pool resumes a suspended compute. Nothing is written or granted."""
        with self.pool.connection() as conn:
            conn.execute("SELECT 1").fetchall()

    def close(self) -> None:
        self._stop.set()
        self.pool.close()


class ApproverLakebase:
    """`connect(approver)` for `LakebaseApprovalExecutor`: one fresh, non-autocommit connection per approval,
    as the approvers group role, on a credential minted with the approver's own OBO token. Nothing is pooled
    or kept: the credential lives as long as the one connection. Without a user token it refuses before any
    call, so neither the app SP nor the agent SP can open this connection."""

    def __init__(self, host: str, database: str, role: str, endpoint: str, user_client: Callable[[str], Any],
                 connect_factory: Callable[..., Any] | None = None):
        if connect_factory is None:
            import psycopg

            connect_factory = psycopg.connect
        self._host, self._database, self._role, self._endpoint = host, database, role, endpoint
        self._user_client, self._connect = user_client, connect_factory

    def connect(self, approver: OBOIdentity | None) -> Any:
        token = approver.token_value() if approver is not None else None
        if not token:
            raise ApprovalDeniedError("the approval transaction runs only on the approver's own Lakebase credential")
        password = self._user_client(token).postgres.generate_database_credential(endpoint=self._endpoint).token
        return self._connect(host=self._host, dbname=self._database, user=self._role, password=password,
                             sslmode="require", prepare_threshold=0, autocommit=False)
