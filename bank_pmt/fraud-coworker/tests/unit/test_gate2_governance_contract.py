"""AC-15 (offline half): the app's approval write path and the governance tables agree. Every column the app's
SQL names exists in the DDL this stream owns, and every NOT NULL column without a default is written. A drift
would otherwise surface only on the first live approval.

The app's broker behaviour itself (one N+1 under concurrency, UC-then-Lakebase recovery) is app/tests/test_kit_broker.py.
"""
import re
from pathlib import Path

import pytest

from src.gates import t5_kit
from src.schema.grants import apply_grants as G

ROOT = Path(__file__).resolve().parents[2]
P = {"catalog": "cat", "app_sp": "app-1", "agent_sp": "agent-1", "scoring_sp": "score-1", "approvers_group": "fraud-demo-approvers"}


def uc_columns(table):
    ddl = G.render(G.DDL_FILE.read_text(), P)
    stmt = next(s for s in G.statements(ddl) if f"`{table}` (" in s)
    body = stmt[stmt.index("(") + 1:stmt.rindex(") COMMENT")]
    return {m.group(1): m.group(2) for m in re.finditer(r"^\s+`(\w+)` ([^\n]*)", body, re.M)}


def pg_columns(table):
    stmt = next(s for s in G.statements(G.render(G.LAKEBASE_FILE.read_text(), P))
                if s.startswith(f"CREATE TABLE IF NOT EXISTS {table} ("))
    body = stmt[stmt.index("(") + 1:stmt.rindex(")")]
    cols = {}
    for part in re.split(r",\s*(?![^()]*\))", body):
        name, _, rest = part.strip().partition(" ")
        if name != "PRIMARY":
            cols[name] = rest
    return cols


def required(cols):
    return {c for c, spec in cols.items() if "NOT NULL" in spec and "DEFAULT" not in spec and "PRIMARY KEY" not in spec} | \
           {c for c, spec in cols.items() if "PRIMARY KEY" in spec}


def insert_columns(sql):
    return [c.strip() for c in re.search(r"INSERT INTO [\w.]+\s*\(([^)]*)\)", sql, re.S).group(1).split(",")]


def select_columns(sql):
    cols = re.search(r"SELECT (.*?)\s+FROM", sql, re.S).group(1)
    return [re.split(r"\s+AS\s+", c.strip())[-1].strip() for c in re.split(r",(?![^(]*\))", cols)]


@pytest.fixture(scope="module")
def app():
    governance, uc = t5_kit.load(ROOT)
    import importlib
    approval_state = importlib.import_module(f"{t5_kit.PACKAGE}.backend.live.approval_state")
    return governance, uc, approval_state


def test_audit_insert_writes_exactly_the_audit_columns(app):
    _, uc, _ = app
    cols = uc_columns("routing_change_audit")
    written = insert_columns(uc._AUDIT_INSERT_SQL)
    assert sorted(written) == sorted(cols)
    assert required(cols) <= set(written)


def test_ledger_reads_columns_the_proposal_table_has(app):
    _, uc, _ = app
    assert set(select_columns(uc._PROPOSAL_SQL)) <= set(uc_columns("routing_proposal"))
    assert set(select_columns(uc._APPLIED_SQL)) <= set(uc_columns("routing_change_audit"))
    # P10: the attestor reads the insert commit from the change feed, which the DDL turns on from version 0, starting at
    # the row's own created_at (never version 0: change-feed files age out after 168 h).
    assert "table_changes('fraud_ops.routing_proposal'" in uc._COMMIT_VERSION_SQL
    assert "', 0)" not in uc._COMMIT_VERSION_SQL and ":start" in uc._COMMIT_VERSION_SQL
    assert set(select_columns(uc._COMMIT_START_SQL)) - {"start"} <= set(uc_columns("routing_proposal")) | {"created_at"}


def test_app_reads_the_t5_refusal_columns_gate_t5_writes():
    src = (ROOT / "app" / "src" / "fraud_false_decline_demo" / "backend" / "datasource.py").read_text()
    sql = re.search(r'_T5_REFUSAL_SQL = """(.*?)"""', src, re.S).group(1)
    assert set(select_columns(sql)) <= set(uc_columns("t5_refusal"))
    assert "plant = 'none'" in sql


def test_kit_approval_state_matches_the_lakebase_approvals_tables(app):
    _, _, st = app
    claims, executions = pg_columns("approvals.coworker_approval_claims"), pg_columns("approvals.coworker_approval_executions")
    assert set(insert_columns(st._CLAIM_SQL)) == required(claims)
    written = insert_columns(st._COMPLETE_SQL)
    assert sorted(written) == sorted(executions) and required(executions) <= set(written)
    # One approval, one execution (NFR-5): replays are refused by the store, not only by the claim.
    for col in ("exact_proposal_digest", "approval_digest", "idempotency_key"):
        assert "PRIMARY KEY" in executions[col] or "UNIQUE" in executions[col]


def test_parsers_are_not_vacuous():
    assert insert_columns("INSERT INTO a.b (x, y) VALUES (1, 2)") == ["x", "y"]
    assert select_columns("SELECT a, date_format(at, 'x') AS at, b FROM t") == ["a", "at", "b"]
    assert required({"a": "TEXT NOT NULL", "b": "TIMESTAMPTZ NOT NULL DEFAULT now()", "c": "TEXT PRIMARY KEY", "d": "TEXT"}) == {"a", "c"}
