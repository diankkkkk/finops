#!/usr/bin/env python3
"""stdio <-> streamable-HTTP bridge for the Databricks managed Genie MCP server.

Claude Code (and other stdio MCP clients) launch this script, which forwards
JSON-RPC messages to the workspace's managed MCP endpoint:

    https://<host>/api/2.0/mcp/genie/<space_id>

Why a bridge instead of a plain HTTP server entry: the endpoint needs an OAuth
bearer token that expires after ~1 hour. This script pulls a fresh token from
the Databricks CLI cache (`databricks auth token`) as needed, so no token is
ever written to config. Stdlib-only (npm/PyPI are unreachable from this VM)
and Python 3.6 compatible.

Configuration (all optional, defaults match this project):
    DATABRICKS_HOST            workspace URL
    DATABRICKS_CONFIG_PROFILE  CLI profile used for `databricks auth token`
    GENIE_SPACE_ID             Genie space to bridge to
    MCP_HTTP_TIMEOUT           per-request timeout in seconds (default 180)

Requires a one-time `databricks auth login` for the profile.
"""
import json
import os
import subprocess
import sys
import threading
import time
from urllib import request as urlrequest
from urllib.error import HTTPError, URLError

HOST = os.environ.get(
    "DATABRICKS_HOST", "https://fevm-fins-demo.cloud.databricks.com"
).rstrip("/")
PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE", "fe-vm-naeem")
SPACE_ID = os.environ.get("GENIE_SPACE_ID", "01f190f52f7c1942a4902e2730275336")
ENDPOINT = "{}/api/2.0/mcp/genie/{}".format(HOST, SPACE_ID)
TIMEOUT = int(os.environ.get("MCP_HTTP_TIMEOUT", "180"))
TOKEN_TTL = 60  # re-ask the CLI at most once a minute; it refreshes itself

_token_lock = threading.Lock()
_token_cache = {"value": None, "fetched": 0.0}
_stdout_lock = threading.Lock()
_session = {"id": None}


def log(msg):
    sys.stderr.write("[genie-mcp-proxy] {}\n".format(msg))
    sys.stderr.flush()


def get_token():
    with _token_lock:
        if _token_cache["value"] and time.time() - _token_cache["fetched"] < TOKEN_TTL:
            return _token_cache["value"]
        proc = subprocess.run(
            ["databricks", "auth", "token", "-p", PROFILE],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                "databricks auth token failed for profile '{}': {}".format(
                    PROFILE, proc.stderr.strip()[:500]
                )
            )
        token = json.loads(proc.stdout)["access_token"]
        _token_cache["value"] = token
        _token_cache["fetched"] = time.time()
        return token


def emit(message):
    """Write one JSON-RPC message as a single stdout line."""
    with _stdout_lock:
        sys.stdout.write(json.dumps(message, separators=(",", ":")) + "\n")
        sys.stdout.flush()


def emit_error(request_id, code, text):
    if request_id is None:
        log("dropping error for notification: {}".format(text))
        return
    emit(
        {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": code, "message": text},
        }
    )


def parse_sse(response):
    """Yield JSON messages from a text/event-stream response."""
    data_lines = []
    for raw in response:
        line = raw.decode("utf-8", "replace").rstrip("\r\n")
        if line == "":
            if data_lines:
                payload = "\n".join(data_lines)
                data_lines = []
                try:
                    yield json.loads(payload)
                except ValueError:
                    log("skipping non-JSON SSE payload: {}".format(payload[:200]))
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    if data_lines:
        try:
            yield json.loads("\n".join(data_lines))
        except ValueError:
            pass


def forward(message):
    request_id = message.get("id") if isinstance(message, dict) else None
    try:
        headers = {
            "Authorization": "Bearer " + get_token(),
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if _session["id"]:
            headers["Mcp-Session-Id"] = _session["id"]
        req = urlrequest.Request(
            ENDPOINT,
            data=json.dumps(message).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        response = urlrequest.urlopen(req, timeout=TIMEOUT)
        try:
            session_id = response.headers.get("Mcp-Session-Id")
            if session_id:
                _session["id"] = session_id
            if response.status in (202, 204):
                return  # accepted notification/response, no body
            content_type = response.headers.get("Content-Type", "")
            if content_type.startswith("text/event-stream"):
                for msg in parse_sse(response):
                    emit(msg)
            else:
                body = response.read().decode("utf-8", "replace").strip()
                if not body:
                    return
                parsed = json.loads(body)
                if isinstance(parsed, list):  # JSON-RPC batch
                    for msg in parsed:
                        emit(msg)
                else:
                    emit(parsed)
        finally:
            response.close()
    except HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace")[:500]
        except Exception:
            pass
        emit_error(
            request_id,
            -32000,
            "upstream HTTP {} from managed MCP: {}".format(exc.code, detail),
        )
    except (URLError, RuntimeError, ValueError, OSError) as exc:
        emit_error(request_id, -32000, "proxy error: {}".format(exc))


def main():
    log("bridging stdio <-> {} (profile {})".format(ENDPOINT, PROFILE))
    workers = []
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            log("ignoring non-JSON input line: {}".format(line[:200]))
            continue
        worker = threading.Thread(target=forward, args=(message,))
        worker.start()
        workers.append(worker)
        workers = [w for w in workers if w.is_alive()]
    for worker in workers:
        worker.join(TIMEOUT)


if __name__ == "__main__":
    main()
