"""Thin wrapper over the Databricks StatementExecutionAPI.

Runs SQL against the serverless warehouse and returns rows as dicts keyed by
column name, with light type coercion (numeric strings -> float).
"""
from typing import Any

from databricks.sdk.service.sql import StatementParameterListItem, StatementState

from .config import WAREHOUSE_ID, get_workspace_client


def _coerce(value: Any, type_name: str) -> Any:
    if value is None:
        return None
    if type_name in ("DOUBLE", "FLOAT", "DECIMAL"):
        try:
            return float(value)
        except (TypeError, ValueError):
            return value
    if type_name in ("INT", "LONG", "BIGINT", "SHORT", "SMALLINT"):
        try:
            return int(value)
        except (TypeError, ValueError):
            return value
    if type_name == "BOOLEAN":
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() == "true"
    return value


def run_query(statement: str, parameters: list[dict] | None = None) -> list[dict]:
    """Execute SQL and return a list of row dicts.

    `parameters` follows the StatementExecutionAPI named-parameter format:
    [{"name": "ticker", "value": "HON", "type": "STRING"}]
    Reference them in SQL as `:ticker`.
    """
    w = get_workspace_client()
    sdk_params = None
    if parameters:
        sdk_params = [
            StatementParameterListItem(
                name=p["name"], value=p.get("value"), type=p.get("type")
            )
            for p in parameters
        ]
    resp = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID,
        statement=statement,
        parameters=sdk_params,
        wait_timeout="30s",
    )

    state = resp.status.state
    if state != StatementState.SUCCEEDED:
        msg = ""
        if resp.status.error:
            msg = resp.status.error.message or ""
        raise RuntimeError(f"SQL statement {state}: {msg}")

    result = resp.result
    schema = resp.manifest.schema
    if result is None or result.data_array is None or schema is None:
        return []

    cols = schema.columns or []
    out: list[dict] = []
    for row in result.data_array:
        rec = {}
        for i, col in enumerate(cols):
            # col.type_name is an SDK enum; its .value (e.g. "BOOLEAN") is the
            # bare type string the coercer matches on. Fall back to str() if a
            # plain string is ever passed.
            tn = getattr(col.type_name, "value", None) or str(col.type_name)
            rec[col.name] = _coerce(row[i], tn)
        out.append(rec)
    return out
