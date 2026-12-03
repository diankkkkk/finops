"""The fraud decision surface as an MCP server (gate 3, CS-11): streamable HTTP at `POST /mcp`, JSON responses.

Tools are the kit's own MCP descriptors from `live.surface` (one ToolRegistry, one `SURFACE_DIGEST`, shared with
`GET /api/tool-registry`). Only READ and PROPOSE tools are served: there is no approve tool and no routing write.
Every call binds the caller's own identity from the Apps proxy headers (`x-forwarded-access-token`,
`x-forwarded-email`) to the same DataSource the app's routes use, so a read runs on-behalf-of the caller under
their UC grants, exactly as in the app. A call without a user token is refused, never served as the app SP.

The two advisory tools draft and write nothing: recording a note or an approval request needs a store and an
INSERT grant that do not exist yet.

Protocol: JSON-RPC 2.0 over one POST, stateless, `application/json` responses (the AI Playground client needs
JSON, not SSE). Methods: initialize, notifications/initialized, ping, tools/list, tools/call.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response
from fins_coworker import MissingUserIdentityError, OBOIdentity
from fins_coworker.identity import InvalidUserIdentityError
from fins_coworker.mechanics.read_cache import identity_key
from starlette.concurrency import run_in_threadpool

from .datasource import DataSource, NotFound, NotReady
from .live.governance import _ME, _SP_SCHEMA
from .live.surface import MCP_TOOLS, SURFACE_BUNDLE, SURFACE_DIGEST
from .live.warehouse import StaleScopes, UserIdentityRequired

logger = logging.getLogger(__name__)

SERVER_NAME = "fraud-decisions"
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
_TOOLS = {t.name: t for t in MCP_TOOLS}

# Request limits (review MEDIUM-1): one body, one batch, and the tool calls one request may make.
MAX_BODY_BYTES = 64 * 1024
MAX_BATCH = 20
MAX_CALLS_PER_REQUEST = 5
# A token's /Me attestation is reused this long, per token, so a batch does not repeat it (review LOW-1).
ATTEST_TTL_S = 60.0

mcp_router = APIRouter()


class ToolError(Exception):
    """A tool refused or failed; the message is safe to show the caller (no token, no SQL)."""


class SignInRequired(Exception):
    """No user token, or the workspace does not accept it."""


# token key -> (subject, verified principal, attested at). Gate-3 review L4: the forwarded email is checked against
# the verified principal on every call, cached or not, and entries older than ATTEST_TTL_S are evicted.
_attested: dict[str, tuple[str, str, float]] = {}
_attested_lock = threading.Lock()


def _evict(now: float) -> None:
    for k in [k for k, (_, _, at) in _attested.items() if now - at >= ATTEST_TTL_S]:
        del _attested[k]


def attest(ds: DataSource, token: str, forwarded_email: str) -> str | None:
    """The token-verified subject: `/Me` on the caller's own OBO session, as the approval path attests (governance
    FraudIdentityAttestor). Mock mode has no workspace to ask and returns None. Runs before any tool read, so a junk
    or expired token is refused before the app SP's Lakebase routing read (review LOW-1)."""
    obo = getattr(ds, "_obo", None)
    if obo is None:
        return None
    key = identity_key(token) or ""
    now = time.monotonic()
    with _attested_lock:
        _evict(now)
        hit = _attested.get(key)
    if hit is not None:
        if forwarded_email and hit[1].casefold() != forwarded_email.casefold():
            raise SignInRequired("the forwarded email is not the token's principal")
        return hit[0]
    try:
        me = obo().client.api_client.do("GET", _ME)
    except Exception:  # noqa: BLE001  the workspace rejected the token
        raise SignInRequired("the workspace rejected the token") from None
    subject = str(me.get("id") or "").strip()
    is_sp = bool(me.get("applicationId")) or _SP_SCHEMA in (me.get("schemas") or ())
    verified = str((me.get("applicationId") if is_sp else me.get("userName")) or "").strip()
    if not subject or not verified:
        raise SignInRequired("/Me did not identify a principal")
    if forwarded_email and verified.casefold() != forwarded_email.casefold():
        raise SignInRequired("the forwarded email is not the token's principal")
    with _attested_lock:
        _attested[key] = (subject, verified, now)
    return subject


def principal_hash(subject: str | None, token: str) -> str:
    """What the log carries for a caller: a hash of the attested subject (live) or of the token (mock). Never the
    header email, never the token (review MEDIUM-2)."""
    basis = f"subject:{subject}" if subject else f"token:{identity_key(token)}"
    return hashlib.sha256(basis.encode()).hexdigest()[:16]


# --- tool handlers: (bound DataSource, arguments, request context) -> JSON-able result ---

def _dump(model: Any) -> Any:
    return model.model_dump(mode="json") if hasattr(model, "model_dump") else model


def _proposal(ds: DataSource, proposal_id: str) -> Any:
    for p in ds.proposals().proposals:
        if p.proposal_id == proposal_id:
            return p
    raise ToolError(f"no proposal {proposal_id} is visible to you")


def _record(ds: DataSource, a: Mapping[str, Any], _: Mapping[str, str]) -> Any:
    p = _proposal(ds, a["proposal_id"])
    return {"proposal_id": p.proposal_id, "status": p.status, "applied_routing_version": p.applied_routing_version,
            "approval": _dump(p.approval) if p.approval else None, "trail": [_dump(t) for t in p.trail]}


def _reconstruct(ds: DataSource, a: Mapping[str, Any], _: Mapping[str, str]) -> Any:
    # Stays unrouted until the app routes reconstruction through the caller's OBO session (review LOW-5): it must
    # never read the approval records as the app SP for an MCP caller. It touches no data source.
    raise ToolError("reconstruction is not routed in this build yet")


def _app_url(ctx: Mapping[str, str]) -> str:
    base = os.environ.get("FRAUD_APP_URL") or (f"https://{ctx['host']}" if ctx.get("host") else "")
    return base.rstrip("/") + "/proposals" if base else "/proposals"


def _draft_note(ds: DataSource, a: Mapping[str, Any], ctx: Mapping[str, str]) -> Any:
    p = _proposal(ds, a["proposal_id"])
    return {"written": False, "draft": {"proposal_id": p.proposal_id, "note": a["note"], "by": ctx.get("email")},
            "why_not_written": "Advisory only: the app has no reviewer-note store yet, so nothing was recorded."}


def _request_approval(ds: DataSource, a: Mapping[str, Any], ctx: Mapping[str, str]) -> Any:
    p = _proposal(ds, a["proposal_id"])
    if p.status != "pending_approval":
        raise ToolError(f"{p.proposal_id} is {p.status}, not pending approval")
    return {"written": False, "approved": False, "proposal_id": p.proposal_id, "proposal_hash": p.proposal_hash,
            "segment_codes": list(p.segment_codes), "approve_in_app": _app_url(ctx),
            "who_can_approve": "A person in the approvers group, in the app, on this exact digest. No tool can."}


HANDLERS: dict[str, Callable[[DataSource, Mapping[str, Any], Mapping[str, str]], Any]] = {
    "list_feed": lambda ds, a, _: _dump(ds.feed(int(a.get("limit", 60)))),
    "get_authorization": lambda ds, a, _: _dump(ds.authorization(int(a["authorization_id"]))),
    "get_comparison": lambda ds, a, _: _dump(ds.comparison()),
    "get_source_matrix": lambda ds, a, _: _dump(ds.source_matrix()),
    "get_segment_cases": lambda ds, a, _: _dump(ds.cases(a["segment_code"])),
    "get_routing": lambda ds, a, _: _dump(ds.routing()),
    "list_proposals": lambda ds, a, _: _dump(ds.proposals()),
    "get_proposal_record": _record,
    "reconstruct_change": _reconstruct,
    "get_gate_rows": lambda ds, a, _: _dump(ds.gate_rows()),
    "draft_proposal_note": _draft_note,
    "request_approval": _request_approval,
}


# --- argument check against the kit descriptor's closed schema dialect ---

def check_arguments(schema: Mapping[str, Any], args: Any) -> dict[str, Any]:
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    props = schema.get("properties", {})
    extra = set(args) - set(props)
    if extra:
        raise ValueError(f"unknown arguments: {sorted(extra)}")
    missing = [k for k in schema.get("required", []) if k not in args]
    if missing:
        raise ValueError(f"missing arguments: {missing}")
    for k, v in args.items():
        p = props[k]
        if p["type"] == "integer":
            if isinstance(v, bool) or not isinstance(v, int):
                raise ValueError(f"{k} must be an integer")
            if "minimum" in p and v < p["minimum"] or "maximum" in p and v > p["maximum"]:
                raise ValueError(f"{k} is out of range")
        elif p["type"] == "string":
            if not isinstance(v, str):
                raise ValueError(f"{k} must be a string")
            if len(v) < p.get("minLength", 0) or ("maxLength" in p and len(v) > p["maxLength"]):
                raise ValueError(f"{k} has the wrong length")
            if "pattern" in p and not re.fullmatch(p["pattern"], v):
                raise ValueError(f"{k} does not match {p['pattern']}")
    return dict(args)


# --- protocol ---

def tools_list() -> list[dict[str, Any]]:
    out = []
    for t in MCP_TOOLS:
        d = t.as_dict()
        out.append({"name": d["name"], "description": d["description"], "inputSchema": d["inputSchema"],
                    "outputSchema": d["outputSchema"], "annotations": d["annotations"],
                    "_meta": {"governance": d["governance"], "brokerRoute": d["brokerRoute"],
                              "registryDigest": SURFACE_DIGEST}})
    return out


def call_tool(ds_root: DataSource, name: str, args: Any, headers: Mapping[str, str]) -> dict[str, Any]:
    """One tools/call. Returns the MCP result (isError set on a refusal); raises ValueError for bad params."""
    if name not in _TOOLS or name not in HANDLERS:
        raise ValueError(f"unknown tool {name!r}")
    checked = check_arguments(_TOOLS[name].as_dict()["inputSchema"], args if args is not None else {})
    audit_id = f"mcp-{uuid.uuid4().hex[:16]}"
    h = {k.lower(): v for k, v in headers.items()}
    token = (h.get("x-forwarded-access-token") or "").strip()
    forwarded = (h.get("x-forwarded-email") or "").strip()
    ctx = {"email": forwarded, "host": h.get("x-forwarded-host") or h.get("host") or ""}
    ok, text, subject = False, "", None
    try:
        if not token:  # every data mode, before any bind or read (review MEDIUM-3)
            raise SignInRequired("no user token")
        ds = ds_root.bind(OBOIdentity.from_headers(h))
        subject = attest(ds, token, forwarded)
        result = HANDLERS[name](ds, checked, ctx)
        ok, text = True, json.dumps(result, default=str)
    except (SignInRequired, UserIdentityRequired, MissingUserIdentityError, InvalidUserIdentityError):
        text = "sign-in required: call with your own Databricks OAuth token (on-behalf-of); nothing is served as the app"
    except StaleScopes:
        text = "stale_scopes: your sign-in predates this app's permissions; sign in again"
    except NotFound as e:
        text = f"not found: {e}"
    except NotReady as e:
        text = f"not ready: {e}"
    except ToolError as e:
        text = str(e)
    except Exception as e:  # noqa: BLE001  logged in full; the caller gets the class name only
        logger.exception("mcp tool %s failed (audit_id %s)", name, audit_id)
        text = f"{type(e).__name__}: the tool failed; see the app log for audit_id {audit_id}"
    logger.info("mcp_call tool=%s audit_id=%s principal_sha=%s ok=%s", name, audit_id,
                principal_hash(subject, token) if token else "-", ok)
    structured = {"audit_id": audit_id, "result": text if ok else json.dumps({"error": text})}
    return {"content": [{"type": "text", "text": text}], "structuredContent": structured, "isError": not ok}


def handle(ds_root: DataSource | None, message: Any, headers: Mapping[str, str]) -> dict[str, Any] | None:
    """One JSON-RPC message in, one response out (None for a notification)."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0" or not isinstance(message.get("method"), str):
        return _err(None, -32600, "invalid request")
    mid, method, params = message.get("id"), message["method"], message.get("params") or {}
    if "id" not in message:  # a notification (notifications/initialized and the like): no response
        return None
    if method == "initialize":
        asked = params.get("protocolVersion") if isinstance(params, dict) else None
        return _ok(mid, {"protocolVersion": asked if asked in PROTOCOL_VERSIONS else PROTOCOL_VERSIONS[0],
                         "capabilities": {"tools": {"listChanged": False}},
                         "serverInfo": {"name": SERVER_NAME, "version": SURFACE_DIGEST[:12]},
                         "instructions": "Governed fraud decision surface. Reads run as you (on-behalf-of). "
                                         "No tool approves or writes routing; approval is a person in the app."})
    if method == "ping":
        return _ok(mid, {})
    if method == "tools/list":
        return _ok(mid, {"tools": tools_list()})
    if method == "tools/call":
        if ds_root is None:
            return _err(mid, -32603, "the data source is not started")
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return _err(mid, -32602, "tools/call needs a tool name")
        try:
            return _ok(mid, call_tool(ds_root, params["name"], params.get("arguments"), headers))
        except ValueError as e:
            return _err(mid, -32602, str(e))
    return _err(mid, -32601, f"method not found: {method}")


def _ok(mid: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _err(mid: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def _same_origin(headers: Mapping[str, str]) -> bool:
    """No Origin (a desktop or proxy client) or an Origin on the app's own host (review LOW-4)."""
    origin = headers.get("origin")
    if not origin:
        return True
    host = (headers.get("x-forwarded-host") or headers.get("host") or "").split(":")[0].lower()
    return bool(host) and (urlparse(origin).hostname or "").lower() == host


def process(ds_root: DataSource | None, body: Any, headers: Mapping[str, str]) -> tuple[int, Any]:
    """The whole request, blocking (warehouse reads poll): run off the event loop (review HIGH-1)."""
    if isinstance(body, list):
        if not body or len(body) > MAX_BATCH:
            return 400, _err(None, -32600, f"a batch holds 1 to {MAX_BATCH} messages")
        calls = sum(1 for m in body if isinstance(m, dict) and m.get("method") == "tools/call")
        if calls > MAX_CALLS_PER_REQUEST:
            return 400, _err(None, -32600, f"at most {MAX_CALLS_PER_REQUEST} tool calls per request")
        out = [r for r in (handle(ds_root, m, headers) for m in body) if r is not None]
        return (200, out) if out else (202, None)
    resp = handle(ds_root, body, headers)
    return (200, resp) if resp is not None else (202, None)


@mcp_router.post("/mcp", include_in_schema=False)
async def mcp_endpoint(request: Request) -> Response:
    headers = {k.lower(): v for k, v in request.headers.items()}
    if not _same_origin(headers):
        return JSONResponse(_err(None, -32600, "cross-origin request refused"), status_code=403)
    if not (headers.get("content-type") or "").split(";")[0].strip().lower() == "application/json":
        return JSONResponse(_err(None, -32600, "Content-Type must be application/json"), status_code=415)
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        return JSONResponse(_err(None, -32600, f"request body over {MAX_BODY_BYTES} bytes"), status_code=413)
    try:
        body = json.loads(raw)
    except Exception:  # noqa: BLE001
        return JSONResponse(_err(None, -32700, "parse error"), status_code=400)
    ds_root = getattr(request.app.state, "datasource", None)
    status, payload = await run_in_threadpool(process, ds_root, body, headers)
    return JSONResponse(payload, status_code=status) if payload is not None else Response(status_code=status)


@mcp_router.get("/mcp", include_in_schema=False)
async def mcp_get() -> Response:
    # Stateless server: no server-initiated stream (streamable HTTP lets a server refuse GET with 405).
    return Response(status_code=405, headers={"Allow": "POST"})


@mcp_router.get("/api/tool-registry", include_in_schema=False)
async def tool_registry() -> dict[str, Any]:
    """The surface contract (kit SurfaceBundle): the same digest MCP serves its tools from."""
    return SURFACE_BUNDLE.as_dict()
