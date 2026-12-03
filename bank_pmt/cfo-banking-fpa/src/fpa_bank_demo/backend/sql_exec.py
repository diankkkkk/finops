"""Execute SQL on a Databricks SQL warehouse using the Workspace Statement Execution API."""

from __future__ import annotations

import time
from typing import Any

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import Disposition, Format, StatementResponse, StatementState

from .core import logger

# Statement Execution API: wait_timeout must be 0 (async) or 5s–50s inclusive.
_WAIT = "50s"
_POLL_INTERVAL_S = 2.0
_POLL_MAX_EXTRA_S = 300.0


def _statement_failed(resp: StatementResponse) -> str:
    err = resp.status.error if resp.status else None
    if err and err.message:
        return err.message
    return "Statement execution failed"


def _poll_until_terminal(ws: WorkspaceClient, resp: StatementResponse) -> StatementResponse:
    """Finish execution if warehouse returns RUNNING/PENDING after initial wait."""
    if not resp.statement_id:
        return resp
    deadline = time.monotonic() + _POLL_MAX_EXTRA_S
    while resp.status and resp.status.state in (
        StatementState.PENDING,
        StatementState.RUNNING,
    ):
        if time.monotonic() > deadline:
            raise TimeoutError(f"Statement {resp.statement_id} still running after poll window")
        time.sleep(_POLL_INTERVAL_S)
        resp = ws.statement_execution.get_statement(resp.statement_id)
    return resp


def run_sql_json_rows(
    ws: WorkspaceClient,
    *,
    warehouse_id: str,
    statement: str,
    catalog: str | None = None,
    schema: str | None = None,
    wait_timeout: str = _WAIT,
) -> list[dict[str, Any]]:
    """Run SQL and return rows as dicts (JSON_ARRAY / INLINE)."""
    resp = ws.statement_execution.execute_statement(
        statement=statement,
        warehouse_id=warehouse_id,
        catalog=catalog,
        schema=schema,
        disposition=Disposition.INLINE,
        format=Format.JSON_ARRAY,
        wait_timeout=wait_timeout,
    )
    resp = _poll_until_terminal(ws, resp)
    if resp.status is None or resp.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(_statement_failed(resp))
    if resp.manifest is None or resp.manifest.schema is None:
        return []
    cols = [c.name for c in (resp.manifest.schema.columns or []) if c.name]
    rows_out: list[dict[str, Any]] = []
    data_array: list[Any] = (
        list(resp.result.data_array) if resp.result and resp.result.data_array else []
    )
    for row in data_array:
        item: dict[str, Any] = {}
        for i, col in enumerate(cols):
            val = row[i] if i < len(row) else None
            if isinstance(val, str) and val.upper() == "NULL":
                val = None
            item[col] = val
        rows_out.append(item)
    return rows_out


def run_sql_exec(
    ws: WorkspaceClient,
    *,
    warehouse_id: str,
    statement: str,
    catalog: str | None = None,
    schema: str | None = None,
) -> None:
    """DDL/DML — no result rows."""
    resp = ws.statement_execution.execute_statement(
        statement=statement,
        warehouse_id=warehouse_id,
        catalog=catalog,
        schema=schema,
        disposition=Disposition.INLINE,
        format=Format.JSON_ARRAY,
        wait_timeout=_WAIT,
    )
    resp = _poll_until_terminal(ws, resp)
    if resp.status is None or resp.status.state != StatementState.SUCCEEDED:
        logger.error(_statement_failed(resp))
        raise RuntimeError(_statement_failed(resp))


def sql_string(value: str) -> str:
    """Escape single quotes for SQL string literals."""
    return "'" + value.replace("'", "''") + "'"
