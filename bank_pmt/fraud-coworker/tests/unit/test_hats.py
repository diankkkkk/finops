"""ADR 0023 items 3 and 5: a run's own record on its branch (src/schema/lakebase/run_record.sql) and the Fraud tile's
hats as a kit HatPolicy (src/demo/hats.py)."""
import re
from pathlib import Path

import pytest
from fins_coworker.runs import Hat, RunError, hat_grant_statements

from src.demo import hats as H

ROOT = Path(__file__).resolve().parents[2]
DDL = (ROOT / "src" / "schema" / "lakebase" / "run_record.sql").read_text()
CREATED = set(re.findall(r"CREATE TABLE IF NOT EXISTS (run\.[a-z_]+)", DDL))
P = "marc.leprince@databricks.com"


def _table(name):
    m = re.search(rf"CREATE TABLE IF NOT EXISTS {re.escape(name)} \((.*?)\n\);", DDL, re.S)
    assert m, name
    return m.group(1)


def test_every_run_table_a_hat_or_the_app_sp_touches_is_created_on_the_branch():
    named = {g.table for rows in H.FRAUD_HAT_POLICY.grants.values() for g in rows} | set(H.APP_SP_READS)
    assert named - {H.ROUTING} == CREATED == {"run.rule_version", "run.routing_change_audit", "run.quorum_lock",
                                               "run.approval", "run.approval_claims", "run.approval_executions",
                                               "run.hat_grant"}


def test_only_the_co_approver_writes_and_nothing_updates_the_run_record():
    for hat, rows in H.FRAUD_HAT_POLICY.grants.items():
        writes = {g.table for g in rows if set(g.privileges) - {"SELECT"}}
        assert writes == ({H.ROUTING, *H.APPROVAL_WRITES} if hat is Hat.CO_APPROVER else set()), hat
        assert not [g for g in rows if g.table.startswith("run.") and "UPDATE" in g.privileges], hat
    assert "run.hat_grant" not in H.APPROVAL_WRITES  # only join_run (the deployer) records a hat


def test_an_auditor_reads_the_record_and_cannot_write_routing():
    stmts = hat_grant_statements(Hat.AUDITOR, P, H.FRAUD_HAT_POLICY)
    assert f'GRANT SELECT ON routing.segment_routing_active TO "{P}"' in stmts
    assert f'GRANT SELECT ON run.approval_executions TO "{P}"' in stmts
    assert not [s for s in stmts if "INSERT" in s or "UPDATE" in s]


def test_the_co_approver_writes_routing_and_the_approval_record():
    stmts = hat_grant_statements(Hat.CO_APPROVER, P, H.FRAUD_HAT_POLICY)
    assert stmts[:2] == [f'GRANT USAGE ON SCHEMA routing TO "{P}"', f'GRANT USAGE ON SCHEMA run TO "{P}"']
    assert f'GRANT SELECT, INSERT, UPDATE ON routing.segment_routing_active TO "{P}"' in stmts
    assert f'GRANT SELECT, INSERT ON run.approval TO "{P}"' in stmts
    with pytest.raises(RunError):
        hat_grant_statements(Hat.CO_APPROVER, 'x"; DROP TABLE y; --', H.FRAUD_HAT_POLICY)


def test_the_app_sp_reads_the_record_and_never_the_claims():
    assert "run.approval_claims" not in H.APP_SP_READS and "run.hat_grant" in H.APP_SP_READS


def test_one_hat_per_person_and_one_approval_per_person_per_proposal():
    assert "UNIQUE (run_name, person)" in _table("run.hat_grant")
    assert "CHECK (hat IN ('viewer', 'auditor', 'co_approver'))" in _table("run.hat_grant")
    assert "UNIQUE (kit_proposal_digest, approver_subject)" in _table("run.approval")
    assert "CHECK (quorum IN (1, 2))" in _table("run.quorum_lock")
    assert "co_approver_subjects TEXT[]" in _table("run.approval_executions")
    assert "co_approver_emails TEXT[]" in _table("run.routing_change_audit")


def test_the_run_record_is_never_created_on_production():
    online = (ROOT / "src" / "schema" / "lakebase" / "online_store.sql").read_text()
    assert "CREATE SCHEMA IF NOT EXISTS run;" not in online


def test_issued_approval_and_quorum_lock_rows_are_bound_to_the_writing_role():
    approval = _table("run.approval")
    assert "approver_email TEXT NOT NULL DEFAULT current_user" in approval
    assert "CHECK (approver_email = current_user)" in approval
    lock = _table("run.quorum_lock")
    assert "locked_by TEXT NOT NULL DEFAULT current_user" in lock
    assert "CHECK (locked_by = current_user)" in lock
