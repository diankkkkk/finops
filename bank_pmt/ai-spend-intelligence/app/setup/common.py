"""Shared config + execution helpers for AI Spend Intelligence setup scripts.

Uses the Databricks CLI (honoring DATABRICKS_CONFIG_PROFILE) or the ambient SDK
inside a notebook. No third-party deps required on a CLI-only machine.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_CATALOG = "finance_hub"
DEFAULT_SCHEMA = "ai_tokenomics"


def apply_cli_args(argv=None):
    """Override config from CLI/job parameters before anything reads it.

    Accepts --warehouse-id=, --catalog=, --schema= (used by the bundle setup /
    teardown jobs so they are fully driven by bundle variables). Env vars still
    win as defaults when a flag is absent; safe to call more than once.
    """
    argv = argv if argv is not None else sys.argv[1:]
    mapping = {
        "--warehouse-id": "DATABRICKS_WAREHOUSE_ID",
        "--catalog": "DATABRICKS_CATALOG",
        "--schema": "DATABRICKS_SCHEMA",
    }
    for a in argv:
        for flag, env in mapping.items():
            if a.startswith(flag + "="):
                val = a.split("=", 1)[1].strip()
                if val:
                    os.environ[env] = val


def catalog():
    return os.getenv("DATABRICKS_CATALOG", DEFAULT_CATALOG)


def schema():
    return os.getenv("DATABRICKS_SCHEMA", DEFAULT_SCHEMA)


def fq():
    return "%s.%s" % (catalog(), schema())


def profile():
    return os.getenv("DATABRICKS_CONFIG_PROFILE")


_sdk_client = None
_sdk_tried = False


def _sdk():
    global _sdk_client, _sdk_tried
    if not _sdk_tried:
        _sdk_tried = True
        try:
            from databricks.sdk import WorkspaceClient
            _sdk_client = WorkspaceClient(profile=profile()) if profile() else WorkspaceClient()
        except Exception:
            _sdk_client = None
    return _sdk_client


def api(method, path, payload=None):
    """Call a workspace REST endpoint; returns parsed JSON (dict)."""
    w = _sdk()
    if w is not None:
        return w.api_client.do(method.upper(), path, body=payload) or {}
    args = ["databricks", "api", method.lower(), path]
    if profile():
        args += ["--profile", profile()]
    tmp = None
    if payload is not None:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(payload, f)
            tmp = f.name
        args += ["--json", "@" + tmp]
    try:
        out = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    finally:
        if tmp:
            os.unlink(tmp)
    if out.returncode != 0:
        raise RuntimeError("%s %s failed: %s" % (method.upper(), path, out.stderr.strip()[:800]))
    return json.loads(out.stdout) if out.stdout.strip() else {}


_warehouse = None


def warehouse_id():
    global _warehouse
    if _warehouse:
        return _warehouse
    _warehouse = os.getenv("DATABRICKS_WAREHOUSE_ID")
    if not _warehouse:
        whs = (api("get", "/api/2.0/sql/warehouses") or {}).get("warehouses") or []
        if not whs:
            raise SystemExit("No SQL warehouse found — set DATABRICKS_WAREHOUSE_ID")
        pick = next((w for w in whs if w.get("state") == "RUNNING"), whs[0])
        _warehouse = pick["id"]
    return _warehouse


def sql(statement, params=None):
    """Execute one SQL statement; returns rows as list-of-lists."""
    body = {"warehouse_id": warehouse_id(), "statement": statement,
            "catalog": catalog(), "wait_timeout": "30s", "on_wait_timeout": "CONTINUE"}
    if params:
        body["parameters"] = params
    r = api("post", "/api/2.0/sql/statements", body)
    while r.get("status", {}).get("state") in ("PENDING", "RUNNING"):
        time.sleep(3)
        r = api("get", "/api/2.0/sql/statements/%s" % r["statement_id"])
    state = r.get("status", {}).get("state")
    if state != "SUCCEEDED":
        raise RuntimeError("SQL %s: %s :: %s" % (state, r.get("status"), statement[:160]))
    return (r.get("result") or {}).get("data_array") or []
