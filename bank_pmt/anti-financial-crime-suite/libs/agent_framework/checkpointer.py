"""LangGraph checkpointer backed by Lakebase/PostgreSQL — resilient, fresh-token pool.

The pool passes conninfo WITHOUT a password and a
connection subclass injects a fresh OAuth token on every connect, so an expired token is never reused
on reconnect (long-running app). The AsyncPostgresSaver persists conversational state across turns
and app restarts, so a multi-turn onboarding survives a redeploy.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import psycopg
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from agent_framework.db import (
    _conninfo_no_password, _get_langgraph_schema, _get_token, ensure_langgraph_schema,
)

logger = logging.getLogger(__name__)


class _FreshTokenConnection(psycopg.AsyncConnection):
    """AsyncConnection that fetches a fresh OAuth token on every connect (the pool calls this per new
    connection with the password-less conninfo), so expired tokens are never reused."""

    @classmethod
    async def connect(cls, conninfo: str = "", **kwargs):  # type: ignore[override]
        kwargs["password"] = await _get_token()
        return await super().connect(conninfo, **kwargs)


@asynccontextmanager
async def create_langgraph_checkpointer():
    """Yield an AsyncPostgresSaver backed by a resilient, fresh-token connection pool."""
    await ensure_langgraph_schema()
    base = await _conninfo_no_password()
    schema = _get_langgraph_schema()
    conninfo_no_pw = f"{base} options='-csearch_path={schema},public'"

    pool = AsyncConnectionPool(
        conninfo=conninfo_no_pw,
        connection_class=_FreshTokenConnection,
        min_size=1,
        max_size=5,
        max_idle=300,
        reconnect_timeout=300,
        check=AsyncConnectionPool.check_connection,
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )
    try:
        await pool.open(wait=True)
        saver = AsyncPostgresSaver(conn=pool)
        await saver.setup()
        logger.info("LangGraph Postgres checkpointer initialised (pooled, fresh-token)")
        yield saver
    finally:
        await pool.close()
