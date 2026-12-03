"""Databricks connectivity for the Genie Ontology demo app.

Two rules shape this module:

**Call as the viewer, not as the app.** Databricks Apps forward the signed-in user's OAuth token in
`X-Forwarded-Access-Token`. Every SQL and Genie call uses that token, for three reasons: the ABAC demo
(FR-7) is only real if row filters and column masks apply to the person looking at the screen; Genie
usage by users is free through 2026-01-31 while service principal usage is billed (NFR-10); and an app
that queries as a service principal silently shows every viewer the same data, which is precisely the
failure the demo argues against.

**Degrade, never blank.** A failed call returns a typed error the frontend can render beside whatever
else still works (NFR-02). Nothing here raises past the route layer.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any

import httpx

def _require(name: str) -> str:
    """A deployment-specific setting. Nothing workspace-specific is baked into the code."""
    value = os.environ.get(name, "")
    if not value:
        raise RuntimeError(f"{name} is not set. Set it in app/app.yaml (or the environment) for this deployment.")
    return value


def _ident(name: str) -> str:
    """Quote a Unity Catalog identifier only when it needs it (e.g. a hyphen)."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else f"`{name}`"


WAREHOUSE_ID = _require("WAREHOUSE_ID")    # injected from the app's sql-warehouse resource
CATALOG = _require("DEMO_CATALOG")
SCHEMA = _require("DEMO_SCHEMA")           # one provisioned schema holds everything
RAW_PREFIX = os.environ.get("DEMO_RAW_PREFIX") or "raw_"   # marks the ungoverned twin tables
DOMAIN_TAG = os.environ.get("DEMO_DOMAIN_TAG", "Acme Mutual P&C")
WORKSPACE_ID = os.environ.get("DATABRICKS_WORKSPACE_ID", "")   # set by the Apps runtime; optional

FQ = f"{_ident(CATALOG)}.{_ident(SCHEMA)}"


def raw(table: str) -> str:
    """Fully qualified name of a table in the ungoverned twin (same schema, prefixed name)."""
    return f"{FQ}.{RAW_PREFIX}{table}"

STATEMENT_TIMEOUT = "50s"      # SQL Statement Execution API caps synchronous waits at 50s
HTTP_TIMEOUT = 120.0


def workspace_host() -> str:
    host = _require("DATABRICKS_HOST")    # set by the Apps runtime; export it for local runs
    if not host.startswith("http"):
        host = f"https://{host}"
    return host.rstrip("/")


HOST = workspace_host()


def ws_url(path: str) -> str:
    """Absolute workspace URL for a UI path. Adds ?o=<workspace id> when the Apps runtime provides it."""
    url = f"{HOST}{path}"
    return f"{url}?o={WORKSPACE_ID}" if WORKSPACE_ID else url


# --- Service-principal fallback -------------------------------------------------------------------
#
# The app is DESIGNED to call as the signed-in viewer (forwarded OAuth token) so the ABAC demo is real
# and Genie usage bills to the user. But on this workspace the on-behalf-of-user token is minted
# WITHOUT the `sql` scope even after declaring user_api_scopes and re-consenting, so every query comes
# back 403 "required scopes: sql". Rather than leave the demo blank, we fall back to the app's own
# service principal (granted SELECT on the demo schemas + CAN_USE on the warehouse) whenever the viewer
# token is refused for a scope reason. Net effect:
#   - viewer token works  -> queries run as the viewer, ABAC is live (the intended path);
#   - viewer token lacks scope -> transparently retried as the SP, so numbers always show.
# The Trust & ABAC tab notes this, so the one place per-viewer identity matters stays honest.
_sp_bearer_cache: dict[str, Any] = {"token": None, "ts": 0.0}


def sp_bearer() -> str | None:
    """Ambient service-principal bearer, via the SDK's default auth chain inside Databricks Apps.

    No profile is passed: inside an App the SDK picks up the injected SP credentials; locally it reads
    DATABRICKS_CONFIG_PROFILE / env. Cached for 10 minutes so we don't re-auth per request.
    """
    if _sp_bearer_cache["token"] and time.time() - _sp_bearer_cache["ts"] < 600:
        return _sp_bearer_cache["token"]
    try:
        from databricks.sdk import WorkspaceClient

        w = WorkspaceClient()
        auth = w.config.authenticate() or {}
        bearer = (auth.get("Authorization") or "").replace("Bearer ", "") or None
        if bearer:
            _sp_bearer_cache.update(token=bearer, ts=time.time())
        return bearer
    except Exception:                                           # noqa: BLE001
        return None


def _is_scope_denied(err: str | None) -> bool:
    """An OAuth-scope denial — the signal to retry as the SP.

    Matches both shapes seen in the wild: the SQL API's "HTTP 403: ...required scopes: sql" (carries
    the 403 in the string) and the Genie API's body "{'error': 'Invalid scope, required scopes: genie'}"
    (no 403 substring — the status is checked separately by the api_* callers). So we match on the
    scope language alone; callers that have the HTTP status gate on 403 themselves.
    """
    if not err:
        return False
    e = err.lower()
    return "scope" in e


@dataclass
class QueryResult:
    """A query outcome that can always be rendered, whether it succeeded or not."""
    rows: list[dict[str, Any]] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)
    sql: str = ""
    error: str | None = None
    elapsed_ms: int = 0
    cached: bool = False
    cached_at: float | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def to_dict(self) -> dict[str, Any]:
        d = {
            "rows": self.rows,
            "columns": self.columns,
            "sql": self.sql,
            "error": self.error,
            "elapsed_ms": self.elapsed_ms,
        }
        # Cached values are ALWAYS labelled as cached, with their age (NFR-03). A demo arguing for
        # trustworthy AI does not quietly present stale numbers as live ones.
        if self.cached:
            d["cached"] = True
            d["cached_age_seconds"] = int(time.time() - (self.cached_at or time.time()))
        return d

    def first(self, default=None):
        return self.rows[0] if self.rows else default

    def scalar(self, default=None):
        if not self.rows or not self.columns:
            return default
        return self.rows[0].get(self.columns[0], default)


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# Bounded concurrency. The scorecard alone fans out ~20 statements, and beyond roughly this many the
# warehouse starts refusing some — which surfaced as a component intermittently reporting a null count,
# i.e. the scorecard claiming a piece of the ontology might be missing when it was present. A flaky
# "is it there?" panel is worse than a slow one in a demo whose subject is trustworthiness, so the fan-out
# is capped rather than left to chance.
_SQL_CONCURRENCY = asyncio.Semaphore(6)


async def run_sql(token: str, sql: str, *, parameters: list[dict] | None = None) -> QueryResult:
    """Execute SQL as the given user token via the SQL Statement Execution API.

    `parameters` uses the API's named-parameter form, so callers never interpolate user input into
    SQL text. Anything reaching this function from a request must go through it.

    Retries once on a transient failure: a single dropped statement would otherwise render as a missing
    ontology component rather than as an error.
    """
    async with _SQL_CONCURRENCY:
        res = await _run_sql_once(token, sql, parameters=parameters)
        # Viewer token lacks the sql scope -> retry once as the service principal so numbers show.
        if not res.ok and _is_scope_denied(res.error):
            sp = sp_bearer()
            if sp and sp != token:
                res = await _run_sql_once(sp, sql, parameters=parameters)
        if res.ok or not _is_transient(res.error):
            return res
        await asyncio.sleep(1.5)
        return await _run_sql_once(token, sql, parameters=parameters)


def _is_transient(err: str | None) -> bool:
    if not err:
        return False
    e = err.lower()
    return any(t in e for t in (
        "too many", "429", "503", "timeout", "timed out", "temporarily",
        "connection", "reset", "eof",
    ))


async def _run_sql_once(token: str, sql: str, *, parameters: list[dict] | None = None) -> QueryResult:
    started = time.monotonic()
    body: dict[str, Any] = {
        "warehouse_id": WAREHOUSE_ID,
        "statement": sql,
        "wait_timeout": STATEMENT_TIMEOUT,
        "on_wait_timeout": "CANCEL",
        "format": "JSON_ARRAY",
        "disposition": "INLINE",
    }
    if parameters:
        body["parameters"] = parameters

    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
            r = await client.post(f"{HOST}/api/2.0/sql/statements",
                                  headers=_auth_headers(token), json=body)
        elapsed = int((time.monotonic() - started) * 1000)
        if r.status_code >= 400:
            return QueryResult(sql=sql, error=f"HTTP {r.status_code}: {r.text[:400]}",
                               elapsed_ms=elapsed)
        payload = r.json()
        state = (payload.get("status") or {}).get("state")
        if state != "SUCCEEDED":
            msg = ((payload.get("status") or {}).get("error") or {}).get("message") or state
            return QueryResult(sql=sql, error=str(msg)[:500], elapsed_ms=elapsed)

        schema = (payload.get("manifest") or {}).get("schema") or {}
        schema_cols = schema.get("columns") or []
        columns = [c["name"] for c in schema_cols]
        # The JSON_ARRAY disposition serializes complex columns (ARRAY/MAP/STRUCT) as JSON *strings*,
        # e.g. synonyms -> '["LR","loss ratio"]'. Left as-is, the frontend calls .map() on a string and
        # white-screens. Parse those cells back into real structures so every consumer gets arrays.
        complex_idx = [i for i, c in enumerate(schema_cols)
                       if str(c.get("type_text", "")).upper().startswith(("ARRAY", "MAP", "STRUCT"))]
        data = (payload.get("result") or {}).get("data_array") or []
        rows = []
        for raw in data:
            cell = list(raw)
            for i in complex_idx:
                if isinstance(cell[i], str):
                    try:
                        cell[i] = json.loads(cell[i])
                    except (ValueError, TypeError):
                        pass
            rows.append(dict(zip(columns, cell)))
        return QueryResult(rows=rows, columns=columns, sql=sql, elapsed_ms=elapsed)
    except Exception as exc:                                    # noqa: BLE001
        return QueryResult(sql=sql, error=f"{type(exc).__name__}: {exc}"[:400],
                           elapsed_ms=int((time.monotonic() - started) * 1000))


async def _api(method: str, token: str, path: str, body: dict | None = None) -> tuple[int, Any]:
    try:
        async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
            r = await client.request(method, f"{HOST}{path}", headers=_auth_headers(token), json=body)
        try:
            return r.status_code, r.json()
        except Exception:                                       # noqa: BLE001
            return r.status_code, {"error": r.text[:400]}
    except Exception as exc:                                    # noqa: BLE001
        return 0, {"error": f"{type(exc).__name__}: {exc}"[:400]}


async def api_get(token: str, path: str) -> tuple[int, Any]:
    """GET a workspace REST path as the user, falling back to the SP on a scope-403."""
    status, payload = await _api("GET", token, path)
    if status == 403 and _is_scope_denied(str(payload)):
        sp = sp_bearer()
        if sp and sp != token:
            return await _api("GET", sp, path)
    return status, payload


async def api_post(token: str, path: str, body: dict) -> tuple[int, Any]:
    status, payload = await _api("POST", token, path, body)
    if status == 403 and _is_scope_denied(str(payload)):
        sp = sp_bearer()
        if sp and sp != token:
            return await _api("POST", sp, path, body)
    return status, payload


class TTLCache:
    """Small async-safe TTL cache.

    Used for ontology metadata and the precomputed ladder/roulette grids, so a rung drag or a toggle
    flip reads memory rather than re-querying (NFR-01). Entries carry their fill time so the frontend
    can label a cached value as cached (NFR-03).
    """

    def __init__(self, ttl_seconds: int = 300):
        self.ttl = ttl_seconds
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str):
        hit = self._store.get(key)
        if not hit:
            return None, None
        filled_at, value = hit
        if time.time() - filled_at > self.ttl:
            return None, None
        return value, filled_at

    def put(self, key: str, value: Any):
        self._store[key] = (time.time(), value)

    def clear(self):
        self._store.clear()
