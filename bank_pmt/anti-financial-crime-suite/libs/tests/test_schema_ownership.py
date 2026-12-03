"""Which tables the framework owns, and which belong to the use case that named them.

The framework's Lakebase schema is conversational state: who is talking, what was said, what the
conversation concluded. A use case's own operational tables reach the same database through
``ensure_schema(extra_ddl=...)`` — one creator, one insufficient-privilege path — while their vocabulary
stays in the module that means something by it.

These pin the boundary, because it erodes silently: adding one domain column to the shared DDL is easier
than passing it in, and the cost lands on whoever writes the second use case and inherits a table they
cannot use and dare not drop.

Run: ``python3 -m pytest libs/tests/test_schema_ownership.py``.
"""
from __future__ import annotations

import agent_framework.db as db


def test_the_framework_schema_holds_only_conversational_state():
    """No domain vocabulary in the shared DDL. Named per term rather than per table, so a domain column
    added to an existing framework table is caught too — that is the easier mistake to make."""
    ddl = db._SCHEMA_SQL.lower()
    for term in ("review_queue", "cdd_id", "cdd_decision", "cdd_type", "customer_risk", "verdict",
                 "disposition", "screening", "beneficial"):
        assert term not in ddl, f"the framework schema carries the domain term {term!r}"


def test_the_framework_creates_only_the_tables_it_requires():
    assert db._REQUIRED_TABLES == frozenset({"chat_sessions", "chat_messages"})


def test_a_caller_can_add_its_own_tables_to_the_same_statement():
    """The seam that keeps ONE creator for this database. A use case defining its own DDL is right; a use
    case running its own CREATE is a second implementation of the privilege fallback, and that path is the
    subtle one — it must treat "cannot create, already exists" as success and everything else as fatal."""
    import inspect

    sig = inspect.signature(db.ensure_schema)
    assert "extra_ddl" in sig.parameters, "a use case cannot pass its own tables"
    assert "extra_tables" in sig.parameters, "a caller's tables would escape the privilege check"

    src = inspect.getsource(db.ensure_schema)
    assert "_SCHEMA_SQL + (extra_ddl or \"\")" in src, "the caller's DDL is not executed with the framework's"
    assert "_REQUIRED_TABLES | (extra_tables or frozenset())" in src, (
        "the privilege check does not cover the caller's tables, so a use case whose queue could not be "
        "created starts anyway and fails later on a read")


def test_the_renamed_session_status_is_normalised_for_rows_that_hold_the_old_spelling():
    """A status is a framework constant AND persisted data. One state must have one value: a row spelt
    otherwise is invisible to the reader looking for parked graphs and to the sweep looking for abandoned
    ones — neither active nor completed, so nothing finds it."""
    from agent_framework.chat_service import ChatService

    assert ChatService.SUSPENDED_STATUS == "suspended"
    assert "UPDATE chat_sessions SET status = 'suspended' WHERE status = 'awaiting_review'" \
        in db._SCHEMA_SQL
