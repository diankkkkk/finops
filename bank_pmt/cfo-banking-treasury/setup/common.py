"""Shared configuration + execution helpers for the demo setup/teardown scripts.

Runs in two environments with no third-party dependencies:

* a machine with only the Databricks CLI configured — REST calls shell out to
  ``databricks api`` (honoring ``DATABRICKS_CONFIG_PROFILE``);
* inside a Databricks notebook/job — the preinstalled ``databricks-sdk`` with
  ambient auth.

Configuration (environment variables, all optional):

    DATABRICKS_CONFIG_PROFILE  CLI/SDK profile (else default profile / ambient auth)
    DATABRICKS_WAREHOUSE_ID    SQL warehouse for seeding (else first available)
    TREASURY_CATALOG           target catalog   (default: bank_pmt)
    TREASURY_SCHEMA            target schema    (default: cfo_banking_treasury)
    GENIE_SPACE_ID             Genie space to update (else the export's id / create new)
"""
import json
import os
import subprocess
import tempfile
import time

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULT_CATALOG = "bank_pmt"
DEFAULT_SCHEMA = "cfo_banking_treasury"


def catalog():
    return os.getenv("TREASURY_CATALOG", DEFAULT_CATALOG)


def schema():
    return os.getenv("TREASURY_SCHEMA", DEFAULT_SCHEMA)


def fq():
    """Fully-qualified schema, e.g. treasury_catalog.treasury_cc."""
    return "%s.%s" % (catalog(), schema())


def profile():
    return os.getenv("DATABRICKS_CONFIG_PROFILE")


# ---------------------------------------------------------------------------
# REST executor: databricks-sdk when importable/authenticated, else the CLI
# ---------------------------------------------------------------------------
_sdk_client = None
_sdk_tried = False


def _sdk():
    global _sdk_client, _sdk_tried
    if not _sdk_tried:
        _sdk_tried = True
        try:
            from databricks.sdk import WorkspaceClient
            _sdk_client = WorkspaceClient(profile=profile()) if profile() else WorkspaceClient()
        except Exception:  # no SDK installed, or no ambient auth — fall back to the CLI
            _sdk_client = None
    return _sdk_client


def api(method, path, payload=None):
    """Call a workspace REST endpoint; returns the parsed JSON response (dict)."""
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
        out = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True)
    finally:
        if tmp:
            os.unlink(tmp)
    if out.returncode != 0:
        raise RuntimeError("%s %s failed: %s" % (method.upper(), path, out.stderr.strip()[:800]))
    return json.loads(out.stdout) if out.stdout.strip() else {}


# ---------------------------------------------------------------------------
# SQL warehouse resolution + statement execution
# ---------------------------------------------------------------------------
_warehouse = None


def warehouse_id():
    """DATABRICKS_WAREHOUSE_ID if set, else the first available SQL warehouse."""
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
        print("  using SQL warehouse: %s (%s)" % (pick.get("name", "?"), _warehouse))
    return _warehouse


def sql(statement, params=None):
    """Execute one SQL statement on the warehouse; returns rows as list-of-lists.

    ``params`` is a list of ``{"name": ..., "value": ..., "type": ...}`` dicts
    (the Statement Execution API shape).
    """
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
        raise RuntimeError("SQL %s: %s :: %s" % (state, r.get("status"), statement[:140]))
    return (r.get("result") or {}).get("data_array") or []
