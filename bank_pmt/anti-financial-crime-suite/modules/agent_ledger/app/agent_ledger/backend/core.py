"""
Core application infrastructure: config, logging, utilities, dependencies, and bootstrap.

All data access goes through Lakebase (PostgreSQL). Silver tables are synced from
Delta via a continuous streaming sync job.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from importlib import resources
from pathlib import Path
from typing import Annotated, Any, ClassVar, TypeAlias

import psycopg
from psycopg.rows import dict_row

from databricks.sdk import WorkspaceClient
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, Header, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import Response
from starlette.staticfiles import NotModifiedResponse, StaticFiles
from starlette.types import Scope

from .._metadata import api_prefix, app_name, app_slug, dist_dir

# --- Config ---

project_root = Path(__file__).parent.parent.parent.parent
env_file = project_root / ".env"

if env_file.exists():
    load_dotenv(dotenv_path=env_file)


class AppConfig(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        env_file=env_file,
        env_prefix=f"{app_slug.upper()}_",
        extra="ignore",
        env_nested_delimiter="__",
    )
    app_name: str = Field(default=app_name)

    # Unity Catalog
    catalog: str = Field(default="main", description="Unity Catalog name for all FSI schemas")

    # Lakebase (PostgreSQL) -- all app data access
    lakebase_instance_name: str = Field(default="", description="Lakebase instance name")
    lakebase_database_name: str = Field(default="databricks_postgres", description="Lakebase database name")

    # Genie Space for audit queries
    audit_genie_space_id: str = Field(default="", description="Genie Space ID for FSI Investigation Audit")

    # SQL warehouse for on-demand Delta writes (human review actions).
    # Leave empty to auto-discover the first available warehouse.
    warehouse_id: str = Field(default="", description="SQL warehouse ID for Delta writes")

    @property
    def static_assets_path(self) -> Path:
        return Path(str(resources.files(app_slug))).joinpath("__dist__")

    def __hash__(self) -> int:
        return hash(self.app_name)


# --- Logger ---

logger = logging.getLogger(app_name)


# --- Static Files ---


class CachedStaticFiles(StaticFiles):
    """StaticFiles with proper Cache-Control headers for SPA deployments."""

    def file_response(
        self,
        full_path: str | os.PathLike[str],
        stat_result: os.stat_result,
        scope: Scope,
        status_code: int = 200,
    ) -> Response:
        request_headers = Headers(scope=scope)
        response = FileResponse(
            full_path, status_code=status_code, stat_result=stat_result
        )

        if "/assets/" in str(full_path):
            response.headers["cache-control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["cache-control"] = "no-cache"

        if self.is_not_modified(response.headers, request_headers):
            return NotModifiedResponse(response.headers)
        return response


# --- Utils ---


def _add_not_found_handler(app: FastAPI) -> None:
    """Register a handler that serves the SPA index.html for non-API 404s."""

    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 404:
            path = request.url.path
            accept = request.headers.get("accept", "")
            is_api = path.startswith(api_prefix)
            is_get_page_nav = request.method == "GET" and "text/html" in accept
            looks_like_asset = "." in path.split("/")[-1]
            if (not is_api) and is_get_page_nav and (not looks_like_asset):
                return FileResponse(dist_dir / "index.html")
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    app.exception_handler(StarletteHTTPException)(http_exception_handler)


# --- Lakebase (PostgreSQL) Connection ---

_TOKEN_REFRESH_INTERVAL = 50 * 60  # 50 minutes (tokens expire at 60)


class LakebaseClient:
    """Manages Lakebase PostgreSQL connections with automatic OAuth token refresh.

    Supports both Lakebase Provisioned (w.database.*) and Autoscaling (ws.postgres.*)
    APIs. Tries provisioned first, falls back to autoscaling.
    """

    def __init__(self, ws: WorkspaceClient, instance_name: str, database_name: str):
        self._ws = ws
        self._instance_name = instance_name
        self._database_name = database_name or "databricks_postgres"
        if self._database_name == "postgres":
            logger.warning("database_name was 'postgres', overriding to 'databricks_postgres'")
            self._database_name = "databricks_postgres"
        self._lock = threading.Lock()
        self._token: str = ""
        self._token_time: float = 0
        self._provisioned = False

        try:
            instance = ws.database.get_database_instance(name=instance_name)
            self._host = instance.read_write_dns
            self._provisioned = True
            logger.info(f"Lakebase Provisioned instance found: {instance_name}")
        except Exception:
            endpoints = list(ws.postgres.list_endpoints(
                parent=f"projects/{instance_name}/branches/production"
            ))
            self._host = endpoints[0].status.hosts.host
            self._endpoint_path = f"projects/{instance_name}/branches/production/endpoints/primary"
            logger.info(f"Lakebase Autoscaling project found: {instance_name}")

        self._user = ws.current_user.me().user_name
        self._refresh_token()
        logger.info(f"Lakebase connected: {instance_name} ({self._host})")

    def _refresh_token(self) -> None:
        import uuid
        if self._provisioned:
            cred = self._ws.database.generate_database_credential(
                request_id=str(uuid.uuid4()),
                instance_names=[self._instance_name],
            )
        else:
            cred = self._ws.postgres.generate_database_credential(
                endpoint=self._endpoint_path,
            )
        self._token = cred.token
        self._token_time = time.time()

    def _get_token(self) -> str:
        with self._lock:
            if time.time() - self._token_time > _TOKEN_REFRESH_INTERVAL:
                self._refresh_token()
            return self._token

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(
            host=self._host,
            dbname=self._database_name,
            user=self._user,
            password=self._get_token(),
            sslmode="require",
            autocommit=True,
            row_factory=dict_row,
        )

    def execute(
        self,
        query: str,
        params: tuple | dict | None = None,
    ) -> list[dict[str, Any]]:
        """Execute a PostgreSQL query and return rows as list of dicts."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                if cur.description:
                    return [dict(row) for row in cur.fetchall()]
                return []

    def execute_write(
        self,
        query: str,
        params: tuple | dict | None = None,
    ) -> int:
        """Execute a write query (INSERT/UPDATE/DELETE). Returns affected row count."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(query, params)
                return cur.rowcount


# --- Lifespan ---


def _discover_catalog(ws: WorkspaceClient, warehouse_id: str, configured: str) -> str:
    """Return the UC catalog that owns agent_ledger.agent_summary.

    Uses the configured value if set (non-"main"). Falls back to a SQL query
    against system.information_schema so the app works without env var config.
    """
    if configured and configured != "main":
        return configured
    try:
        from databricks.sdk.service.sql import StatementState
        result = ws.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=(
                "SELECT table_catalog FROM system.information_schema.tables "
                "WHERE table_schema = 'agent_ledger' AND table_name = 'agent_summary' LIMIT 1"
            ),
            wait_timeout="30s",
        )
        if (result.status and result.status.state == StatementState.SUCCEEDED
                and result.result and result.result.data_array):
            found = result.result.data_array[0][0]
            logger.info(f"  Catalog auto-discovered: {found}")
            return found
    except Exception as e:
        logger.warning(f"  Catalog auto-discovery failed: {e}")
    return configured or "main"


@asynccontextmanager
async def _default_lifespan(app: FastAPI):
    """Default lifespan that initializes config and workspace client."""
    config = AppConfig()
    logger.info(f"Starting {config.app_name} (Lakebase mode)")
    logger.info(f"  Catalog (configured): {config.catalog}")
    logger.info(f"  Lakebase instance: {config.lakebase_instance_name or '(not set)'}")

    ws = WorkspaceClient()

    app.state.config = config
    app.state.workspace_client = ws

    # Initialize Lakebase connection (optional — frontend can run with dummy data)
    if config.lakebase_instance_name:
        db = LakebaseClient(ws, config.lakebase_instance_name, config.lakebase_database_name)
        app.state.lakebase = db

        # Resolve the Delta catalog, auto-discovering if the env var isn't set.
        wh_id = config.warehouse_id or next((wh.id for wh in ws.warehouses.list() if wh.id), "")
        resolved_catalog = _discover_catalog(ws, wh_id, config.catalog) if wh_id else config.catalog
        app.state.catalog = resolved_catalog
        logger.info(f"  Catalog (resolved): {resolved_catalog}")
    else:
        logger.warning("  Lakebase instance not set — data API routes will be unavailable")
        app.state.lakebase = None
        app.state.catalog = config.catalog

    yield


# --- Factory ---


def create_app(
    *,
    routers: list[APIRouter] | None = None,
    lifespan: Callable[[FastAPI], AbstractAsyncContextManager[None]] | None = None,
) -> FastAPI:
    """Create and configure a FastAPI application."""

    @asynccontextmanager
    async def _composed_lifespan(app: FastAPI):
        async with _default_lifespan(app):
            if lifespan:
                async with lifespan(app):
                    yield
            else:
                yield

    app = FastAPI(title=app_name, lifespan=_composed_lifespan)

    for router in routers or []:
        app.include_router(router)

    app.mount("/", CachedStaticFiles(directory=dist_dir, html=True))
    _add_not_found_handler(app)

    return app


def create_router() -> APIRouter:
    """Create an APIRouter with the application's API prefix."""
    return APIRouter(prefix=api_prefix)


# --- Dependencies ---


def get_config(request: Request) -> AppConfig:
    """Returns the AppConfig instance from app.state."""
    if not hasattr(request.app.state, "config"):
        raise RuntimeError("AppConfig not initialized.")
    return request.app.state.config


def get_ws(request: Request) -> WorkspaceClient:
    """Returns the WorkspaceClient instance from app.state."""
    if not hasattr(request.app.state, "workspace_client"):
        raise RuntimeError("WorkspaceClient not initialized.")
    return request.app.state.workspace_client


def get_db(request: Request) -> LakebaseClient:
    """Returns the LakebaseClient instance from app.state."""
    db = getattr(request.app.state, "lakebase", None)
    if db is None:
        raise RuntimeError("Lakebase not configured. Set AGENT_LEDGER_LAKEBASE_INSTANCE_NAME")
    return db


def get_catalog(request: Request) -> str:
    """Returns the resolved Delta catalog name from app.state."""
    return getattr(request.app.state, "catalog", "main")


def get_user_ws(
    token: Annotated[str | None, Header(alias="X-Forwarded-Access-Token")] = None,
) -> WorkspaceClient | None:
    """Returns a WorkspaceClient authenticated on behalf of the current user, or None if unavailable."""
    if not token:
        return None
    return WorkspaceClient(token=token, auth_type="pat")


class Dependency:
    """FastAPI dependency injection shorthand for route handler parameters."""

    Client: TypeAlias = Annotated[WorkspaceClient, Depends(get_ws)]
    """Databricks WorkspaceClient using app-level credentials."""

    UserClient: TypeAlias = Annotated[WorkspaceClient | None, Depends(get_user_ws)]
    """WorkspaceClient authenticated on behalf of the current user (None if token unavailable)."""

    Config: TypeAlias = Annotated[AppConfig, Depends(get_config)]
    """Application configuration from environment variables."""

    DB: TypeAlias = Annotated[LakebaseClient, Depends(get_db)]
    """Lakebase PostgreSQL client for all app data (reference, transactional, silver)."""

    Catalog: TypeAlias = Annotated[str, Depends(get_catalog)]
    """Resolved Unity Catalog name for Delta writes (auto-discovered if not configured)."""

