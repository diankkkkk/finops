#!/usr/bin/env python3
"""Databricks helpers shared by the deployment scripts.

Uses the SQL Statement Execution API via the Databricks CLI so we depend only on
the CLI being authenticated -- no third-party Python packages (this machine has
no PyPI access).
"""

import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GENERATED = os.path.join(ROOT, "data", "generated")


def _load_dotenv():
    """Load KEY=VALUE lines from a .env file at the repo root, if present.

    Zero-dependency (no python-dotenv needed). Existing environment variables
    always win, so you can still override per-invocation on the command line.
    """
    path = os.path.join(ROOT, ".env")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key, val = key.strip(), val.strip().strip('"').strip("'")
            os.environ.setdefault(key, val)


_load_dotenv()

# ---------------------------------------------------------------------------
# Configuration — everything workspace-specific lives here and is driven by
# environment variables (see .env.example). The defaults below match the
# original reference deployment; set your own values in .env to redeploy
# into a different workspace.
# ---------------------------------------------------------------------------
PROFILE = os.environ.get("DB_PROFILE", "DEFAULT")
WAREHOUSE_ID = os.environ.get("DB_WAREHOUSE", "")
# If the workspace user has no CREATE CATALOG on the metastore, use the
# workspace's own catalog and namespace the schemas with a prefix (e.g. cc_).
CATALOG = os.environ.get("DB_CATALOG", "")
SCHEMA_PREFIX = os.environ.get("DB_SCHEMA_PREFIX", "cc_")
# Single-schema mode. When set (e.g. DB_SINGLE_SCHEMA=call_centre for the FINS
# gateway schema insur.call_centre), EVERY medallion layer resolves to this one
# schema and the layer becomes a table-name prefix (gold_c360_profile). Blank
# (default) = four schemas <prefix>bronze/silver/gold/rag.
SINGLE_SCHEMA = os.environ.get("DB_SINGLE_SCHEMA", "")
MEDALLION_LAYERS = ("bronze", "silver", "gold", "rag")

# Workspace URL, e.g. https://<your-workspace-host>  (no trailing slash)
WORKSPACE_HOST = os.environ.get("DB_HOST", "").rstrip("/")
# Your user (or a folder path) that owns the dashboards, e.g. you@company.com
WORKSPACE_USER = os.environ.get("DB_USER", "")
# The App's service principal id — granted SELECT on the gold tables/views.
# Leave blank to skip those GRANTs (e.g. if you serve under your own identity).
SERVICE_PRINCIPAL_ID = os.environ.get("DB_APP_SP_ID", "")
# Existing Lakeview dashboard id to update in place (optional; blank = create new).
DASH_ID = os.environ.get("DB_DASH_ID", "")


def schema_fqn(layer):
    """Catalog-qualified schema for a medallion layer.

    Multi-schema (default): <catalog>.<prefix><layer>.
    Single-schema: <catalog>.<single_schema> for every layer.
    """
    if SINGLE_SCHEMA:
        return f"{CATALOG}.{SINGLE_SCHEMA}"
    return f"{CATALOG}.{SCHEMA_PREFIX}{layer}"


def tfqn(layer, name):
    """Fully-qualified table/view/volume name for (layer, name).

    Multi-schema (default): <catalog>.<prefix><layer>.<name> (unchanged).
    Single-schema: <catalog>.<single_schema>.<layer>_<name> (layer as prefix).
    """
    if SINGLE_SCHEMA:
        return f"{CATALOG}.{SINGLE_SCHEMA}.{layer}_{name}"
    return f"{CATALOG}.{SCHEMA_PREFIX}{layer}.{name}"


def require(*names):
    """Fail fast with a clear message if a required env var is unset."""
    missing = [n for n in names if not globals().get(n)]
    if missing:
        raise SystemExit(
            "Missing required configuration: "
            + ", ".join(missing)
            + "\nSet them in .env (copy .env.example) or export them. See DEPLOY.md."
        )


def cli(args, timeout=180, check=True):
    """Run a databricks CLI command and return stdout."""
    cmd = ["databricks"] + args + ["--profile", PROFILE]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if check and proc.returncode != 0:
        raise RuntimeError(f"CLI failed: {' '.join(cmd)}\n{proc.stderr.strip()}")
    return proc.stdout


def api(method, path, payload=None, timeout=300):
    """Call the Databricks REST API through the CLI.

    Large payloads are passed via a temp file (@path) rather than inline: a long
    inline JSON argument gets mangled by shell/arg parsing and surfaces as a
    confusing "Invalid Token" error from the CLI.
    """
    args = ["api", method.lower(), path]
    tmp = None
    if payload is not None:
        body = json.dumps(payload)
        if len(body) > 8000:
            fd, tmp = tempfile.mkstemp(suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(body)
            args += ["--json", f"@{tmp}"]
        else:
            args += ["--json", body]
    try:
        out = cli(args, timeout=timeout)
    finally:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)
    return json.loads(out) if out.strip() else {}


def sql(statement, timeout=300, catalog=None, schema=None):
    """Execute a SQL statement and wait for the result."""
    payload = {
        "warehouse_id": WAREHOUSE_ID,
        "statement": statement,
        "wait_timeout": "30s",
        "on_wait_timeout": "CONTINUE",
        "format": "JSON_ARRAY",
        "disposition": "INLINE",
    }
    if catalog:
        payload["catalog"] = catalog
    if schema:
        payload["schema"] = schema

    res = api("POST", "/api/2.0/sql/statements", payload, timeout=timeout)
    sid = res.get("statement_id")
    state = res.get("status", {}).get("state")

    deadline = time.time() + timeout
    while state in ("PENDING", "RUNNING") and time.time() < deadline:
        time.sleep(2)
        res = api("GET", f"/api/2.0/sql/statements/{sid}", timeout=60)
        state = res.get("status", {}).get("state")

    if state != "SUCCEEDED":
        err = res.get("status", {}).get("error", {})
        snippet = statement.strip().split("\n")[0][:110]
        raise RuntimeError(
            f"SQL {state}: {err.get('message', 'unknown')}\n  stmt: {snippet}"
        )

    return res.get("result", {}).get("data_array", []) or []


def sql_quiet(statement, **kw):
    """Execute SQL, returning (ok, error_message)."""
    try:
        sql(statement, **kw)
        return True, None
    except Exception as exc:
        return False, str(exc)


def esc(value):
    """Escape a Python value into a SQL literal."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    # Databricks SQL uses backslash string-escaping by default, so a single quote
    # must be escaped as \' (not doubled ''). Escape backslashes first, then quotes.
    return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'"


def load_generated(name):
    with open(os.path.join(GENERATED, name), encoding="utf-8") as fh:
        return json.load(fh)


def insert_rows(table, columns, rows, batch_size=20, label=None):
    """Insert rows in batches of multi-row VALUES clauses."""
    label = label or table
    total = 0
    for start in range(0, len(rows), batch_size):
        chunk = rows[start:start + batch_size]
        values = []
        for row in chunk:
            values.append("(" + ", ".join(esc(row.get(c)) for c in columns) + ")")
        stmt = (f"INSERT INTO {table} ({', '.join(columns)}) VALUES\n"
                + ",\n".join(values))
        sql(stmt)
        total += len(chunk)
        print(f"    {label}: {total}/{len(rows)}", flush=True)
    return total


def grant_sp(obj):
    """GRANT SELECT on a table/view to the App service principal, if configured.

    No-ops (with a note) when DB_APP_SP_ID is unset, so the deploy still works
    when the app runs under the deploying user's own identity.
    """
    if not SERVICE_PRINCIPAL_ID:
        return
    sql(f"GRANT SELECT ON {obj} TO `{SERVICE_PRINCIPAL_ID}`")


def step(msg):
    print(f"\n>>> {msg}", flush=True)


def ok(msg):
    print(f"    OK  {msg}", flush=True)


def warn(msg):
    print(f"    !!  {msg}", flush=True)
