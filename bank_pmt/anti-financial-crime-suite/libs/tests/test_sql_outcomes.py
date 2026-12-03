"""A statement is done only when the warehouse says SUCCEEDED.

The Statement Execution API answers 200 as soon as it has accepted the work. If the statement outlives
``wait_timeout`` the response carries a statement id and a PENDING or RUNNING state — no outcome. A caller
that checks only for FAILED therefore reads "I do not know whether this ran" as "this ran": a SELECT returns
silently empty, and an INSERT reports a row it may never have written while every side-effect keyed to that
row proceeds.

That is not hypothetical. Three live walk-in verdicts reached the reviewer's queue with no ``cdd_records``
row behind them — the queue offered a reviewer cases the governed record had never heard of.

Run: ``python3 -m pytest libs/tests/test_sql_outcomes.py``.
"""
from __future__ import annotations

import pytest
from databricks.sdk.service.sql import StatementState

from agent_framework.sql import result_columns, run_query


class _Status:
    def __init__(self, state, error=None):
        self.state = state
        self.error = error


class _Resp:
    def __init__(self, state, *, rows=None, error=None, statement_id="stmt-1"):
        self.status = _Status(state, error)
        self.statement_id = statement_id
        self.manifest = None
        self.result = type("_R", (), {"data_array": rows})() if rows is not None else None


class _Ws:
    """A workspace client whose statement execution returns whatever state the test names."""

    def __init__(self, resp):
        self.statement_execution = type("_SE", (), {"execute_statement": lambda _s, **kw: resp})()
        self.calls: list[dict] = []


def _client(resp):
    return _Ws(resp)


def test_a_succeeded_statement_returns_its_rows():
    ws = _client(_Resp(StatementState.SUCCEEDED, rows=[["a", 1]]))
    assert run_query("SELECT 1", warehouse_id="w", workspace_client=ws) == [["a", 1]]


def test_a_succeeded_statement_with_no_rows_returns_empty():
    ws = _client(_Resp(StatementState.SUCCEEDED))
    assert run_query("INSERT INTO t VALUES (1)", warehouse_id="w", workspace_client=ws) == []


@pytest.mark.parametrize("state", [StatementState.PENDING, StatementState.RUNNING])
def test_an_unfinished_statement_is_not_a_successful_one(state):
    """The defect this exists for: a write whose outcome is unknown must never read as a write that landed."""
    ws = _client(_Resp(state, statement_id="stmt-42"))
    with pytest.raises(RuntimeError, match="UNKNOWN"):
        run_query("INSERT INTO gold.cdd_records VALUES (1)", warehouse_id="w", workspace_client=ws)


def test_the_unfinished_error_names_the_statement_so_the_outcome_can_be_looked_up():
    """The statement may well have succeeded a second later — the point is the caller cannot assume it, and
    can go and find out."""
    ws = _client(_Resp(StatementState.RUNNING, statement_id="stmt-42"))
    with pytest.raises(RuntimeError) as e:
        run_query("INSERT INTO gold.cdd_records VALUES (1)", warehouse_id="w", workspace_client=ws)
    assert "stmt-42" in str(e.value)


def test_a_failed_statement_still_raises_with_its_reason():
    ws = _client(_Resp(StatementState.FAILED,
                       error=type("_E", (), {"message": "TABLE_OR_VIEW_NOT_FOUND"})()))
    with pytest.raises(RuntimeError, match="TABLE_OR_VIEW_NOT_FOUND"):
        run_query("SELECT * FROM nope", warehouse_id="w", workspace_client=ws)


def test_a_cancelled_statement_is_not_a_successful_one():
    """Neither a result nor an error message — and previously indistinguishable from success."""
    ws = _client(_Resp(StatementState.CANCELED))
    with pytest.raises(RuntimeError):
        run_query("SELECT 1", warehouse_id="w", workspace_client=ws)


@pytest.mark.parametrize("state", [StatementState.PENDING, StatementState.RUNNING,
                                   StatementState.CANCELED])
def test_the_column_reading_variant_holds_the_same_rule(state):
    """``result_columns`` is the read path behind the reviewer's queue and the case pack. A pack assembled
    from a statement that never finished would show a reviewer a case that looks unremarkable because its
    adverse facts failed to load."""
    ws = _client(_Resp(state))
    with pytest.raises(RuntimeError):
        result_columns("SELECT * FROM gold.screening_checks", warehouse_id="w", workspace_client=ws)
