"""Lakebase (PostgreSQL-compatible) async client using asyncpg."""

import os
import time
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Will be set during app lifespan
_pool = None
_pool_created_at: float = 0.0
TOKEN_REFRESH_INTERVAL = 45 * 60  # Refresh pool every 45 minutes (tokens expire at 60 min)


def _get_connection_config() -> dict:
    """Read Lakebase connection config from environment variables.

    Supports two modes:
    1. Database resource (PGHOST/PGUSER injected by Databricks Apps) + OAuth token
    2. Explicit LAKEBASE_* env vars (legacy / secrets-based)
    """
    host = os.environ.get("LAKEBASE_HOST") or os.environ.get("PGHOST", "localhost")
    port = int(os.environ.get("LAKEBASE_PORT") or os.environ.get("PGPORT", "5432"))
    database = os.environ.get("LAKEBASE_DATABASE") or os.environ.get("PGDATABASE", "fund_ops_app")
    user = os.environ.get("LAKEBASE_USER") or os.environ.get("PGUSER", "")
    password = os.environ.get("LAKEBASE_PASSWORD", "")

    # If no password set but running in Databricks App, use OAuth token
    if not password and os.environ.get("DATABRICKS_APP_NAME"):
        try:
            from server.config import get_auth_headers
            headers = get_auth_headers()
            token = headers.get("Authorization", "").replace("Bearer ", "")
            if token:
                password = token
                logger.info("Using OAuth token for Lakebase authentication")
        except Exception as e:
            logger.warning(f"Could not get OAuth token for Lakebase: {e}")

    return {
        "host": host,
        "port": port,
        "database": database,
        "user": user,
        "password": password,
    }


async def init_pool() -> None:
    """Create the asyncpg connection pool. Call during app startup."""
    global _pool, _pool_created_at
    try:
        import asyncpg
        import asyncio as _aio
        config = _get_connection_config()
        logger.info(f"Connecting to Lakebase at {config['host']}:{config['port']}/{config['database']}")
        _pool = await _aio.wait_for(
            asyncpg.create_pool(
                host=config["host"],
                port=config["port"],
                database=config["database"],
                user=config["user"],
                password=config["password"],
                ssl="require",
                min_size=2,
                max_size=10,
                command_timeout=30,
            ),
            timeout=10,  # Don't hang for more than 10s on pool creation
        )
        _pool_created_at = time.time()
        logger.info("Lakebase connection pool initialized successfully")
    except Exception as e:
        logger.warning(f"Failed to initialize Lakebase pool (will fall back to SQL Warehouse): {e}")
        _pool = None


async def _refresh_pool_if_needed() -> None:
    """Recreate pool if OAuth token is near expiry (~45 min)."""
    global _pool, _pool_created_at
    if _pool is None or _pool_created_at == 0:
        return
    elapsed = time.time() - _pool_created_at
    if elapsed < TOKEN_REFRESH_INTERVAL:
        return
    logger.info(f"Refreshing Lakebase pool (age: {elapsed/60:.0f} min)")
    try:
        old_pool = _pool
        _pool = None
        await old_pool.close()
    except Exception:
        pass
    await init_pool()


async def close_pool() -> None:
    """Close the connection pool. Call during app shutdown."""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
        logger.info("Lakebase connection pool closed")


def is_available() -> bool:
    """Check if Lakebase pool is available."""
    return _pool is not None


async def get_pool():
    """Get the connection pool, refreshing the token if needed. Returns None if unavailable."""
    await _refresh_pool_if_needed()
    return _pool


async def execute_query(query: str, params: Optional[list] = None) -> list[dict]:
    """Execute a SQL query against Lakebase and return results as list of dicts."""
    await _refresh_pool_if_needed()

    if _pool is None:
        raise RuntimeError("Lakebase pool not initialized")

    async with _pool.acquire() as conn:
        if params:
            rows = await conn.fetch(query, *params)
        else:
            rows = await conn.fetch(query)
        return [dict(row) for row in rows]


async def execute_write(query: str, params: Optional[list] = None) -> str:
    """Execute a write (INSERT/UPDATE/DELETE/DDL) against Lakebase.

    Returns asyncpg's status string (e.g. 'INSERT 0 1'). Raises if the pool
    is unavailable so callers can surface a clean error.
    """
    await _refresh_pool_if_needed()

    if _pool is None:
        raise RuntimeError("Lakebase pool not initialized")

    async with _pool.acquire() as conn:
        if params:
            return await conn.execute(query, *params)
        return await conn.execute(query)
