"""Parameterized SQL execution over a SQL warehouse — the safe way KYC's app/tool paths query.

Every value a caller supplies (customer_id, name, country, segment) is passed as a bound PARAMETER
(``:name`` markers + the Statement Execution API's ``parameters`` list), never string-interpolated
into the SQL text. This removes SQL injection as a class rather than relying on quote-escaping being
correct at every call site — the future-proof choice for a compliance system.

Catalog/schema and UC function names are NOT parameterizable (they are identifiers, not values, and
the API only binds values). Callers must pass those as validated identifiers via
:func:`safe_identifier` — which accepts only ``[A-Za-z0-9_]`` (optionally dotted) — so an identifier
can never carry SQL. Anything else raises (fail-loud) rather than being interpolated blindly.
"""
from __future__ import annotations

import re

_IDENT_RE = re.compile(r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*")


def safe_identifier(name: str, *, what: str = "identifier") -> str:
    """Return ``name`` if it is a bare (optionally dotted) SQL identifier, else raise.

    Use for catalog/schema/table/function names that must be interpolated into SQL text (the API
    cannot bind identifiers). Rejects quotes, whitespace, semicolons, comments — anything that could
    carry SQL. Fail-loud: a bad identifier aborts rather than being escaped-and-hoped.
    """
    if not name or not _IDENT_RE.fullmatch(name):
        raise ValueError(f"unsafe {what} {name!r} — only [A-Za-z0-9_] and '.' are allowed")
    return name


def run_query(statement: str, *, warehouse_id: str, parameters: list[dict] | None = None,
              workspace_client=None, wait_timeout: str = "30s", catalog: str | None = None) -> list[list]:
    """Execute a (parameterized) SQL statement and return the result rows as a list of lists.

    ``parameters`` is a list of ``{"name": ..., "value": ..., "type": ...}`` bound to ``:name``
    markers in ``statement``. Returns ``[]`` when the statement produced no rows. ``catalog`` sets the
    session default catalog so an unqualified reference resolves against it.

    Returns only on SUCCEEDED — see :func:`_require_succeeded`, which is why a statement that merely did not
    FAIL is not treated as one that ran.
    """
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.service.sql import StatementParameterListItem

    ws = workspace_client or WorkspaceClient()
    params = None
    if parameters:
        params = [StatementParameterListItem(name=p["name"], value=p.get("value"),
                                             type=p.get("type")) for p in parameters]
    resp = ws.statement_execution.execute_statement(
        warehouse_id=warehouse_id, statement=statement, parameters=params, wait_timeout=wait_timeout,
        catalog=catalog)
    _require_succeeded(resp, statement, wait_timeout)
    return resp.result.data_array if resp.result and resp.result.data_array else []


def _require_succeeded(resp, statement: str, wait_timeout: str) -> None:
    """Raise unless the statement finished successfully.

    Four states reach here and only one of them is a result. FAILED and CANCELED are plain errors. PENDING and
    RUNNING mean the statement outlived ``wait_timeout`` and is still executing somewhere: the API answers 200
    with a statement id and no outcome, so a caller checking only for FAILED reads "I do not know whether this
    ran" as "this ran". On a SELECT that yields a silently empty result; on an INSERT it yields a governed row
    the caller believes it wrote — while every side-effect keyed to that row goes ahead. A live walk-in hit
    exactly this: three verdicts reached the reviewer's queue with no ``cdd_records`` row behind them, so the
    queue offered cases the record had never heard of.

    The statement id is named because the statement may well have succeeded a second later; the point is that
    the caller cannot assume so, and can look it up.
    """
    from databricks.sdk.service.sql import StatementState

    state = resp.status.state if resp.status else None
    if state == StatementState.SUCCEEDED:
        return
    head = " ".join(str(statement).split())[:160]
    if state in (StatementState.PENDING, StatementState.RUNNING):
        raise RuntimeError(
            f"agent_framework.sql: statement {resp.statement_id!r} was still {state.value} after "
            f"{wait_timeout} — its outcome is UNKNOWN and must not be read as done. If this was a write, "
            f"check whether the row landed before retrying. Statement: {head}")
    msg = (resp.status.error.message if resp.status and resp.status.error else f"state={state}")
    raise RuntimeError(f"agent_framework.sql: {msg} — statement: {head}")


def result_columns(statement: str, *, warehouse_id: str, parameters: list[dict] | None = None,
                   workspace_client=None, wait_timeout: str = "30s") -> tuple[list[str], list[list]]:
    """Like :func:`run_query` but also returns the column names — ``(columns, rows)``."""
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.service.sql import StatementParameterListItem

    ws = workspace_client or WorkspaceClient()
    params = None
    if parameters:
        params = [StatementParameterListItem(name=p["name"], value=p.get("value"),
                                             type=p.get("type")) for p in parameters]
    resp = ws.statement_execution.execute_statement(
        warehouse_id=warehouse_id, statement=statement, parameters=params, wait_timeout=wait_timeout)
    _require_succeeded(resp, statement, wait_timeout)
    cols = [c.name for c in resp.manifest.schema.columns] if resp.manifest and resp.manifest.schema else []
    rows = resp.result.data_array if resp.result and resp.result.data_array else []
    return cols, rows
