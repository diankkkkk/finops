"""Shared usage telemetry for FINS Canada demo apps.

Drop-in FastAPI middleware that reports a demo app's own per-human usage to the
Demo Centre's shared Lakebase table `app_usage_events`. Add to any demo's app.py:

    from demo_usage_telemetry import add_usage_telemetry
    add_usage_telemetry(app)

It writes one row per visit (session_start, cookie-gated) directly to the centre's
Lakebase, using the demo app's OWN service principal — which is auto-provisioned as a
Postgres role on the centre's instance once the centre's database is attached as a
resource to the app (see demo-centre/scripts/link_demo.py). No HTTP to the centre
(which is OAuth-gated); the write is a direct, governed Lakebase INSERT.

The table schema (the shared contract) is documented in telemetry/README.md.

Required env (set by link_demo.py):
  DEMO_CENTRE_PGHOST       read_write_dns of the centre's Lakebase instance
  DEMO_CENTRE_PGDATABASE   centre database (default demo_centre_app)
  DEMO_CENTRE_INSTANCE     centre Lakebase instance name (for credential gen; default demo-centre)
Injected by the app runtime: DATABRICKS_CLIENT_ID (the SP = its Postgres role), DATABRICKS_APP_NAME.

asyncpg is already a demo dependency. No-op if DEMO_CENTRE_PGHOST is unset; never blocks
or breaks the host app. Python 3.9 compatible.
"""

import os
import json
import time
import uuid
import asyncio
import logging
from starlette.middleware.base import BaseHTTPMiddleware

logger = logging.getLogger("demo_usage_telemetry")

PGHOST = os.environ.get("DEMO_CENTRE_PGHOST", "")
PGDATABASE = os.environ.get("DEMO_CENTRE_PGDATABASE", "demo_centre_app")
INSTANCE = os.environ.get("DEMO_CENTRE_INSTANCE", "demo-centre")
PGUSER = os.environ.get("DATABRICKS_CLIENT_ID", "") or os.environ.get("PGUSER", "")
APP_NAME = os.environ.get("DATABRICKS_APP_NAME", "")
COOKIE = "dc_sid"
_SKIP = ("/api", "/assets", "/static", "/favicon", "/vite.svg")
CRED_TTL = 45 * 60

_token = {"value": "", "at": 0.0}


def _credential() -> str:
    """The app service principal's OAuth bearer token, used as the Lakebase password.

    Mirrors how each demo connects to its own Lakebase (SP token as password). Works
    across the older databricks-sdk versions in the demos (no `w.database` API needed);
    the SP authenticates to the centre's instance where its role was auto-provisioned.
    """
    if _token["value"] and (time.time() - _token["at"]) < CRED_TTL:
        return _token["value"]
    tok = os.environ.get("DATABRICKS_TOKEN", "")
    if not tok:
        from databricks.sdk import WorkspaceClient
        w = WorkspaceClient()
        tok = w.config.token or w.config.authenticate().get("Authorization", "").replace("Bearer ", "")
    _token["value"], _token["at"] = tok, time.time()
    return tok


async def _write(app_url, email, user_name, sid, path, event_type):
    try:
        import asyncpg
        token = await asyncio.get_event_loop().run_in_executor(None, _credential)
        conn = await asyncpg.connect(host=PGHOST, port=5432, database=PGDATABASE,
                                     user=PGUSER, password=token, ssl="require")
        try:
            await conn.execute(
                """INSERT INTO app_usage_events
                   (event_id, app_name, app_url, event_type, user_email, user_name, session_id, path)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,$8)""",
                uuid.uuid4().hex, APP_NAME, app_url, event_type, email, user_name, sid, path)
        finally:
            await conn.close()
    except Exception as e:
        logger.warning(f"telemetry write failed: {e}")


def _name(email: str) -> str:
    if not email:
        return ""
    local = email.split("@")[0]
    parts = local.replace("_", ".").replace("-", ".").split(".")
    return " ".join(p.capitalize() for p in parts if p)


def _public_base_url(request) -> str:
    """The app's real public base URL, reconstructed from the Databricks Apps proxy headers.

    `request.base_url` reflects the in-container socket (https://localhost:8000), not the
    public URL, because uvicorn isn't started with --proxy-headers. The Apps proxy forwards
    the real host/scheme in X-Forwarded-Host / X-Forwarded-Proto, so the centre can store a
    usable app_url (and match telemetry by URL). Falls back to base_url for local dev."""
    host = (request.headers.get("x-forwarded-host")
            or request.headers.get("host") or request.url.netloc)
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    if host:
        return f"{proto}://{host}".rstrip("/")
    return str(request.base_url).rstrip("/")


class UsageTelemetryMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        try:
            path = request.url.path
            is_page = (request.method == "GET" and not path.startswith(_SKIP)
                       and "text/html" in request.headers.get("accept", ""))
            if is_page:
                sid = request.cookies.get(COOKIE)
                if not sid:  # one row per visit
                    sid = uuid.uuid4().hex
                    response.set_cookie(COOKIE, sid, max_age=86400, httponly=True, samesite="lax")
                    email = (request.headers.get("X-Forwarded-Email")
                             or request.headers.get("X-Forwarded-Preferred-Username")
                             or request.headers.get("X-Forwarded-User") or "").lower()
                    asyncio.create_task(_write(
                        _public_base_url(request), email, _name(email), sid, path, "session_start"))
        except Exception as e:
            logger.debug(f"telemetry middleware error: {e}")
        return response


def add_usage_telemetry(app) -> None:
    """Attach the usage telemetry middleware (no-op if DEMO_CENTRE_PGHOST/PGUSER unset)."""
    if not (PGHOST and PGUSER):
        logger.info("Usage telemetry inactive (DEMO_CENTRE_PGHOST / DATABRICKS_CLIENT_ID unset)")
        return
    app.add_middleware(UsageTelemetryMiddleware)
    logger.info(f"Usage telemetry active → {PGHOST}/{PGDATABASE}.app_usage_events")
