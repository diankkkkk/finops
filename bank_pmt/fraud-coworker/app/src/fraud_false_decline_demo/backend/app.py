import os

from fastapi import Request
from fastapi.responses import JSONResponse
from fins_coworker import MissingUserIdentityError
from fins_coworker.identity import InvalidUserIdentityError
from fins_coworker.stale_scopes import STALE_SCOPES_CODE

from .core import create_app
from .core._config import configure_app_logging
from . import datasource as _datasource  # noqa: F401  registers the DataSource lifespan
from .datasource import NotReady
from .live.warehouse import StaleScopes, UserIdentityRequired
from .mcp import mcp_router
from .router import router
from .usage import install_usage_tracker

configure_app_logging()  # the approve path's step timings and refusal lines reach `databricks apps logs`

# mcp_router: POST /mcp (the governed surface over MCP, gate 3 CS-11) and GET /api/tool-registry.
app = create_app(routers=[router, mcp_router])
# dbdemos-tracker usage reporting (demo id fins-fraud-coworker). Off with the bundle variable usage_tracking = "off".
install_usage_tracker(app, os.environ)


async def _user_identity_required(_: Request, __: Exception) -> JSONResponse:
    # Live mode only: mock never binds a user. No detail, so nothing about the token is echoed.
    return JSONResponse(status_code=401, content={"error": "user_identity_required"})


async def _stale_scopes(_: Request, __: Exception) -> JSONResponse:
    # The UI shows one banner with "Refresh my sign-in" on this code (kit StaleScopesBanner, ui/components/fraud/signout.tsx).
    return JSONResponse(status_code=401, content={"error": STALE_SCOPES_CODE})


async def _not_ready(_: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(status_code=503, content={"error": "not_ready", "detail": str(exc)})


for _exc in (UserIdentityRequired, MissingUserIdentityError, InvalidUserIdentityError):
    app.add_exception_handler(_exc, _user_identity_required)
app.add_exception_handler(NotReady, _not_ready)
app.add_exception_handler(StaleScopes, _stale_scopes)
