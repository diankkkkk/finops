"""Lakebase (PostgreSQL) connection + chat-schema bootstrap for the KYC intake app.

Lakebase connection bootstraps the intake service needs: the two chat tables (``chat_sessions``,
``chat_messages``) plus the LangGraph checkpoint schema. The
pipeline/review-queue tables are NOT created here — human sign-off is modeled in the governed
``cdd_records`` table, not a framework review queue.

Auth: when the app has a bound database resource the platform injects PGHOST/PGUSER/PGPASSWORD/
PGDATABASE/PGPORT and we use them; the injected token expires in ~1h, so long-running processes
refresh via the Databricks SDK (``generate_database_credential``). Outside the app (local dev) we
resolve host/user and generate a token from the SDK directly.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any

import psycopg
from psycopg import sql

logger = logging.getLogger(__name__)

_current_token: str | None = None
_token_ts: float = 0.0
_lock = asyncio.Lock()
_schema_created = False
_langgraph_schema_created = False
_ws: Any = None
_cached_host: str | None = None
_cached_user: str | None = None
_pool: Any = None
_pool_lock = asyncio.Lock()

TOKEN_TTL = 50 * 60  # refresh after 50 min (tokens expire at 60)

# The conversational state a chat-driven app needs, and nothing else: who is talking, what has been said,
# and what the conversation concluded. Domain tables belong to the use case that owns their vocabulary and
# reach this database through ``ensure_schema(extra_ddl=...)`` — one creator, one privilege-fallback path,
# and no use case inheriting another's columns.
#
# Everything AUDITABLE goes to the governed tables in Unity Catalog via the SQL warehouse, never here.
# Idempotent CREATE IF NOT EXISTS.
_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS chat_sessions (
    session_id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    segment TEXT,
    -- what the caller declared the session is ABOUT; nullable so an existing table adopts the
    -- column, but create_session refuses to write a row without it
    subject_kind TEXT,
    customer_id TEXT,
    client_name TEXT,
    recommendation TEXT,
    confidence_score DOUBLE PRECISION,
    risk_rating TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chat_messages_session ON chat_messages(session_id);
CREATE INDEX IF NOT EXISTS idx_chat_sessions_status ON chat_sessions(status);

-- CREATE TABLE IF NOT EXISTS silently ignores an EXISTING table, so a column added to a definition above
-- never reaches a deployment that already ran — the same drift trap the data model handles by reconciling.
-- Columns added after the first release are therefore ALSO stated as additive ALTERs: a no-op on a fresh
-- table, and the only thing that reaches a live one. Nullable with no default, so adding one never rewrites
-- existing rows.
ALTER TABLE chat_sessions ADD COLUMN IF NOT EXISTS subject_kind TEXT;

-- 'awaiting_review' is a legacy spelling of 'suspended' that some deployments hold. Normalised so one
-- state has one value: a row spelt any other way is invisible both to the reader looking for parked graphs
-- and to the sweep looking for abandoned ones. Idempotent; a no-op where the spelling never occurred.
UPDATE chat_sessions SET status = 'suspended' WHERE status = 'awaiting_review';
"""

_REQUIRED_TABLES = frozenset({"chat_sessions", "chat_messages"})


def _get_ws():
    global _ws
    if _ws is None:
        from databricks.sdk import WorkspaceClient
        _ws = WorkspaceClient()
    return _ws


def _get_instance_name() -> str:
    name = os.environ.get("LAKEBASE_INSTANCE_NAME", "")
    if not name:
        raise RuntimeError("LAKEBASE_INSTANCE_NAME not set — the KYC intake app needs a Lakebase instance")
    return name


def _get_langgraph_schema() -> str:
    schema = os.environ.get("LANGGRAPH_CHECKPOINT_SCHEMA", "public")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", schema):
        raise ValueError("LANGGRAPH_CHECKPOINT_SCHEMA must be a valid PostgreSQL identifier")
    return schema


def _generate_token_sync() -> str:
    cred = _get_ws().database.generate_database_credential(
        request_id=str(uuid.uuid4()), instance_names=[_get_instance_name()])
    return cred.token


async def _get_token() -> str:
    """A fresh OAuth token, refreshing via the SDK after TOKEN_TTL. Bootstraps from the
    platform-injected PGPASSWORD on the first call to avoid an SDK round-trip."""
    global _current_token, _token_ts
    if _current_token is None:
        injected = os.environ.get("PGPASSWORD", "")
        if injected:
            _current_token = injected
            _token_ts = time.monotonic()
            return _current_token
    now = time.monotonic()
    if _current_token and (now - _token_ts) < TOKEN_TTL:
        return _current_token
    async with _lock:
        now = time.monotonic()
        if _current_token and (now - _token_ts) < TOKEN_TTL:
            return _current_token
        _current_token = await asyncio.to_thread(_generate_token_sync)
        _token_ts = time.monotonic()
        logger.info("Lakebase OAuth token refreshed via SDK")
        return _current_token


def _resolve_host() -> str:
    """The Lakebase endpoint, from the SDK by instance name — the one source that is always current.

    The platform also injects ``PGHOST`` from the bound database resource, and that value is used as a
    fallback. But it is NOT preferred, because it goes stale: when the Lakebase instance is recreated (same
    name, new endpoint), the injected ``PGHOST`` keeps the OLD endpoint and every connection then fails with
    ``External authorization failed`` against a database that no longer answers. The SDK, asked by instance
    name, returns the endpoint the instance has NOW. So the SDK is the authority and ``PGHOST`` is only the
    fallback for when the control plane cannot be reached.
    """
    instance = _get_ws().database.get_database_instance(name=_get_instance_name())
    logger.info("Lakebase host resolved via SDK: %s", instance.read_write_dns)
    return instance.read_write_dns


def _resolve_user() -> str:
    user = os.environ.get("PGUSER", "")
    return user or _get_ws().current_user.me().user_name


async def _conninfo(include_password: bool = True) -> str:
    global _cached_host, _cached_user
    if _cached_host is None:
        # SDK first, injected PGHOST only as a fallback. The injected value goes stale when the instance is
        # recreated (it keeps the old endpoint); the SDK, by instance name, always returns the current one.
        #
        # Not a silent fallback: the SDK failure is logged at ERROR with its cause (so a control-plane outage
        # is on record, not softened away), and whichever host is used then either connects or fails loudly
        # at the next step with External authorization failed — the same loud signal that surfaced the stale
        # -host bug in the first place. Falling back to PGHOST only when the SDK cannot be reached AND a host
        # was injected; with neither, the original SDK error propagates.
        try:
            _cached_host = await asyncio.to_thread(_resolve_host)
        except Exception:
            injected = os.environ.get("PGHOST")
            if not injected:
                raise
            logger.error("Could not resolve the Lakebase host via the SDK; falling back to the injected "
                         "PGHOST (%s), which may be stale if the instance was recreated. Connection will "
                         "fail loudly below if it is.", injected, exc_info=True)
            _cached_host = injected
    if _cached_user is None:
        _cached_user = await asyncio.to_thread(_resolve_user)
    port = os.environ.get("PGPORT", "5432")
    dbname = os.environ.get("PGDATABASE", "databricks_postgres")
    base = (f"host={_cached_host} port={port} dbname={dbname} user={_cached_user} sslmode=require "
            f"keepalives=1 keepalives_idle=30 keepalives_interval=10 keepalives_count=5")
    if include_password:
        return f"{base} password={await _get_token()}"
    return base


class _TokenRefreshingConnection(psycopg.AsyncConnection):
    """An async connection that mints a fresh Lakebase token at CONNECT time.

    Lakebase authenticates with a short-lived OAuth token, so a pool cannot be built from one fixed
    connection string: the password it was created with stops working within the hour, and every new
    connection the pool opens after that fails. Overriding ``connect`` means the pool asks for credentials
    each time it actually opens a socket — an existing connection keeps working (Postgres authenticates
    once, at connect), and a replacement gets a valid token without the pool knowing anything about tokens.
    """

    @classmethod
    async def connect(cls, conninfo: str = "", **kwargs):  # noqa: D102 (psycopg API)
        return await super().connect(await _conninfo(), **kwargs)


def _pool_size() -> tuple[int, int]:
    """Pool bounds. Small by default: the intake app is one process serving a handful of reviewers, and an
    idle Postgres connection is not free on the Lakebase side."""
    return (int(os.environ.get("LAKEBASE_POOL_MIN", "2")),
            int(os.environ.get("LAKEBASE_POOL_MAX", "10")))


async def get_pool():
    """The process-wide connection pool, opened on first use.

    WHY a pool at all: opening a Lakebase connection costs a TCP handshake plus a TLS negotiation to a
    managed Postgres endpoint — measured at roughly a second. A reviewer's page issues several queries, so
    connecting per query made a 200ms read take seconds and put the cost where nobody could see it. Pooled,
    the handshake happens once and every later query pays only its own execution time.

    Opened lazily rather than at import so a process that never touches Lakebase (a test, a batch job) does
    not pay for it or fail without an instance configured.
    """
    global _pool
    if _pool is not None:
        return _pool
    async with _pool_lock:
        if _pool is not None:
            return _pool
        from psycopg_pool import AsyncConnectionPool

        min_size, max_size = _pool_size()
        # Warm the credential + host BEFORE the pool opens, so the first real request does not wait on an
        # SDK round-trip behind a connection attempt.
        await _conninfo()
        pool = AsyncConnectionPool(
            conninfo="", connection_class=_TokenRefreshingConnection,
            min_size=min_size, max_size=max_size,
            # Recycle well inside the token's 60-minute life. A connection is authenticated for as long as
            # it lives, so this is hygiene rather than a fix — but it keeps the pool from holding sockets
            # whose credential the platform has long since rotated.
            max_lifetime=30 * 60,
            # A pooled connection can be closed by the server or a network hiccup between uses. Checking it
            # out costs a round-trip and hands back a connection known to work, rather than surfacing a
            # dead socket as a failed review.
            check=AsyncConnectionPool.check_connection,
            timeout=10.0, open=False, name="lakebase")
        await pool.open(wait=True, timeout=30.0)
        _pool = pool
        logger.info("Lakebase connection pool opened (min=%d max=%d)", min_size, max_size)
        return _pool


async def close_pool() -> None:
    """Close the pool on shutdown, so the app does not leave Postgres sessions behind on redeploy."""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
        logger.info("Lakebase connection pool closed")


@asynccontextmanager
async def get_conn():
    """Yield a pooled async psycopg connection.

    Falls back to a direct connection when the pool cannot be established, so a pooling problem degrades to
    the previous (slower) behaviour instead of taking the app down — logged at ERROR, because a silent
    fallback would mean nobody notices the fast path is gone until somebody measures latency.
    """
    try:
        pool = await get_pool()
    except Exception:
        logger.error("Lakebase pool unavailable — connecting directly, which is ~1s slower per call",
                     exc_info=True)
        async with await psycopg.AsyncConnection.connect(await _conninfo()) as conn:
            yield conn
        return
    async with pool.connection() as conn:
        yield conn


async def ensure_schema(*, extra_ddl: str = "", extra_tables: frozenset[str] | None = None) -> None:
    """Create the chat tables if absent (idempotent). If the role lacks CREATE, verify the required
    tables already exist and treat that as success (fail-loud only if they're genuinely missing).

    ``extra_ddl`` is the CALLER's own operational tables, executed in the same statement as the chat ones.
    A use case's tables carry its vocabulary — a review queue keyed on a compliance verdict means nothing to
    a use case that has no verdicts — so they are defined where that vocabulary belongs and passed in.
    Routed through here rather than created by the caller so this database keeps ONE creator: the
    insufficient-privilege path below is the subtle part, and a second implementation of it is a second
    chance to abort a deployment that could have run read-only.

    ``extra_tables`` names what that DDL must leave behind, so the privilege check covers the caller's
    tables too. Omitting it means a use case whose queue could not be created starts anyway and fails later,
    on a read, where the reason is no longer obvious.
    """
    global _schema_created
    if _schema_created:
        return
    required = _REQUIRED_TABLES | (extra_tables or frozenset())
    async with get_conn() as conn:
        try:
            await conn.execute(_SCHEMA_SQL + (extra_ddl or ""))
            await conn.commit()
        except psycopg.errors.InsufficientPrivilege:
            await conn.rollback()
            placeholders = ",".join(["%s"] * len(required))
            cur = await conn.execute(
                f"SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename IN ({placeholders})",
                tuple(required))
            found = {row[0] for row in await cur.fetchall()}
            if not required <= found:
                raise RuntimeError(
                    f"Cannot create tables {required - found} — insufficient privileges"
                ) from None
    _schema_created = True
    logger.info("Lakebase chat schema ready")


async def ensure_langgraph_schema() -> None:
    """Create the dedicated LangGraph checkpoint schema if needed (no-op when it's 'public')."""
    global _langgraph_schema_created
    if _langgraph_schema_created:
        return
    schema = _get_langgraph_schema()
    if schema == "public":
        _langgraph_schema_created = True
        return
    async with get_conn() as conn:
        try:
            await conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema)))
            await conn.commit()
        except psycopg.errors.InsufficientPrivilege:
            await conn.rollback()
            cur = await conn.execute(
                "SELECT schema_name FROM information_schema.schemata WHERE schema_name = %s", (schema,))
            if await cur.fetchone() is None:
                raise RuntimeError(
                    f"Cannot create LangGraph schema '{schema}' — insufficient privileges") from None
    _langgraph_schema_created = True
    logger.info("LangGraph checkpoint schema ready: %s", schema)


async def _conninfo_no_password() -> str:
    return await _conninfo(include_password=False)
