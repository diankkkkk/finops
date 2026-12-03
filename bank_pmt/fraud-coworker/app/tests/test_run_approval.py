"""Per-presenter runs, slice 3 (live/runs.py): a run's approval writes the run's store and branch, never live routing."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from fins_coworker.runs import Hat

from fraud_false_decline_demo.backend import datasource as D
from fraud_false_decline_demo.backend.live import runs as R
from fraud_false_decline_demo.backend.live.governance import ProposalRecord


class Session:
    def __init__(self, rows=None):
        self.calls, self._rows = [], rows or {}

    def query(self, tag, sql, **params):
        self.calls.append((tag, sql, params))
        return self._rows.get(tag, [])


def test_branch_routing_reads_the_run_branch_as_the_app_sp():
    seen = {}

    class Conn:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def execute(self, sql):
            seen["sql"] = sql
            return SimpleNamespace(fetchall=lambda: [])

    def connect(**kw):
        seen["kw"] = kw
        return Conn()

    assert R.BranchRouting("ep-run.host", "fraud_online", "app-sp", lambda: "tok", connect=connect).rows() == []
    assert seen["kw"]["host"] == "ep-run.host" and seen["kw"]["user"] == "app-sp" and seen["kw"]["password"] == "tok"
    assert "routing.segment_routing_active" in seen["sql"]


def test_run_rows_map_and_say_when_they_ended():
    run = R.run_from_row({"run_id": "r1", "presenter": "p@x", "lakebase_branch": "projects/p/branches/run-1",
                          "lakebase_host": "h", "lakebase_endpoint": "e", "expires_at": "2026-11-03 20:00:00", "ended": "true"})
    assert run.ended and run.host == "h" and run.branch.endswith("run-1")


RECORD = ProposalRecord(proposal_id="prop-1-rabc", proposal_digest="d" * 64, proposed_by="agent-sp", segment_codes=("T3MXTRV",),
                        current_rows=[], proposed_rows=[], evidence_refs=(), run_id="r1")


def live(run_row, email="spencer.cook@databricks.com", hats=None):
    ds = D.LiveDataSource.__new__(D.LiveDataSource)
    ds._run_governance_for = lambda run: pytest.fail("no governance before the run checks pass")
    ds._run_book_for = lambda run: SimpleNamespace(hat_of=lambda run_name, person: (hats or {}).get(person))
    ds._run_writer_for = lambda run, identity: pytest.fail("no write before the run checks pass")
    ds._warehouse = cast(Any, SimpleNamespace(as_app=lambda: Session({"run_for_approval": [run_row] if run_row else []})))
    ds._identity = cast(Any, SimpleNamespace(email=email))
    return ds


RUN_ROW = {"run_id": "r1", "presenter": "spencer.cook@databricks.com", "lakebase_branch": "projects/p/branches/run-1711f4ac",
           "lakebase_host": "h", "lakebase_endpoint": "e", "expires_at": "2026-11-03 20:00:00", "ended": "false"}


def test_run_approval_is_refused_while_runs_are_off(monkeypatch):
    monkeypatch.delenv("PER_PRESENTER_RUNS", raising=False)
    with pytest.raises(D.NotReady):
        live(RUN_ROW)._approve_in_run(RECORD, "d" * 64)


def test_an_ended_run_and_another_presenters_run_are_refused(monkeypatch):
    monkeypatch.setenv("PER_PRESENTER_RUNS", "true")
    with pytest.raises(D.Conflict, match="run_ended"):
        live({**RUN_ROW, "ended": "true"})._approve_in_run(RECORD, "d" * 64)
    marc = "marc.leprince@databricks.com"
    with pytest.raises(D.ApprovalDenied, match="not_your_run"):
        live(RUN_ROW, email=marc)._approve_in_run(RECORD, "d" * 64)
    with pytest.raises(D.ApprovalDenied, match="auditor_hat"):  # an auditor reads the run; the hat is the reason, not the owner check
        live(RUN_ROW, email=marc, hats={marc: Hat.AUDITOR})._approve_in_run(RECORD, "d" * 64)
    with pytest.raises(pytest.fail.Exception, match="no governance"):  # a co-approver gets past the run checks
        live(RUN_ROW, email=marc, hats={marc: Hat.CO_APPROVER})._approve_in_run(RECORD, "d" * 64)
    with pytest.raises(D.NotFound):
        live(None)._approve_in_run(RECORD, "d" * 64)


def test_an_unreachable_run_record_before_the_approval_is_not_ready(monkeypatch):
    monkeypatch.setenv("PER_PRESENTER_RUNS", "true")

    def applied(digest):
        raise ConnectionError("run branch unreachable")

    ds = live(RUN_ROW)
    ds._run_governance_for = lambda run: SimpleNamespace(store=SimpleNamespace(applied=applied))
    with pytest.raises(D.NotReady):
        ds._approve_in_run(RECORD, "d" * 64)


def test_presenter_view_reads_the_run_and_its_versions_and_is_off_without_the_flag(monkeypatch):
    assert "WHERE p.run_id = :run_id" in D._RUN_PROPOSALS_SQL and "WHERE p.run_id IS NULL" not in D._RUN_PROPOSALS_SQL
    monkeypatch.delenv("PER_PRESENTER_RUNS", raising=False)
    ds = D.LiveDataSource.__new__(D.LiveDataSource)
    ds._run_governance_for = lambda run: pytest.fail("no run lookup while the flag is off")
    assert ds._my_open_run() is None


def test_redecide_uses_the_run_routing_and_the_scores_the_item_carries():
    item = {"request": {"amount_requested": 100.0, "is_card_present": False, "is_cross_border": True,
                        "payment_channel": "online", "merchant_category_code": "4511"},
            "response": {"segment_code": "T3OXTRV", "recommendation": "decline", "deciding_source": "network_di",
                         "scores": [{"source": "network_di", "score": 728.0}, {"source": "issuer_inhouse", "score": 0.4}]},
            "context": {"auth_status": "declined", "response_code": "59"}}
    run_row = {"segment_code": "T3OXTRV", "deciding_source": "issuer_inhouse", "decline_threshold": 700.0,
               "review_threshold": 650.0, "static_rules": [], "rule_version_id": 101002, "version_number": "2"}
    out = D.redecide(item, "2", {"T3OXTRV": run_row})
    assert out["response"]["recommendation"] == "approve" and out["context"]["auth_status"] == "approved"
    assert out["response"]["routing_version"] == "2" and set(out["response"]) == set(item["response"]) | {
        "decline_threshold", "review_threshold", "rule_version_id", "routing_version"}  # the contract's keys only
    assert D.redecide(item, "2", {}) is item  # a segment the run does not cover keeps its stored decision


def test_a_run_proposal_takes_its_approval_from_the_branch_record():
    pending = {"proposal_id": "prop-1-rabc", "applied_version": None, "approver_email": None, "executed_at": None,
               "approval_envelope_digest": None, "run_id": "r1"}
    other = {**pending, "proposal_id": "prop-2-rabc"}
    audit = {"prop-1-rabc": {"proposal_id": "prop-1-rabc", "version_number": "2", "approver_email": "marc@x",
                             "executed_at": "2026-11-05T18:00:00.000000Z", "approval_envelope_digest": "c" * 64}}
    got = D.with_run_audit([pending, other], audit)
    assert got[0]["applied_version"] == "2" and got[0]["approver_email"] == "marc@x" and got[0]["approval_envelope_digest"] == "c" * 64
    assert got[1] == other and pending["applied_version"] is None


def test_run_record_facts_come_from_the_branch():
    rows = [{"proposal_digest": "d" * 64, "segment_code": "A"}, {"proposal_digest": "e" * 64, "segment_code": "B"}]
    book = SimpleNamespace(all_audit=lambda: rows)
    mine, every = D.run_record_facts(book, "d" * 64)
    assert mine == [rows[0]] and every == rows


def test_the_run_views_read_no_unity_catalog_run_record():
    src = Path(D.__file__).read_text() + Path(R.__file__).read_text()
    assert "idm_ext.rule_version_run" not in src and not hasattr(D, "_RUN_RECORD_VERSIONS_SQL")
    assert "run_book_for=self._run_book_for" in src and "run_book_for=run_book_for" in src


class _DownBook:
    """A RunBook whose branch is unreachable: every read raises a raw connection error."""

    def __getattr__(self, name):
        def read(*a, **k):
            raise ConnectionError("branch down")
        return read


def _proposals_ds(monkeypatch, book, checked=None):
    monkeypatch.setenv("PER_PRESENTER_RUNS", "true")
    ds: Any = D.LiveDataSource.__new__(D.LiveDataSource)
    rows = [{"proposal_id": f"prop-{i}-rabc", "proposal_digest": str(i) * 64, "run_id": "r1"} for i in (1, 2)]
    ds._my_open_run = lambda: SimpleNamespace(run_id="r1")
    ds._read = lambda *a, **k: rows
    ds.routing = lambda: SimpleNamespace(rows=[])
    ds._run_book_for = lambda run: book
    monkeypatch.setattr(D, "_proposal_from_row", lambda r: SimpleNamespace(proposal_id=r["proposal_id"], status="approved"))
    monkeypatch.setattr(D, "mark_superseded", lambda out, active: out)
    monkeypatch.setattr(D, "ProposalsOut", lambda proposals: SimpleNamespace(proposals=proposals))
    ds._with_quorum = lambda out, book, run: out
    if checked:
        ds._checked = checked
    return ds


def test_an_unreachable_branch_makes_the_run_proposals_not_ready(monkeypatch):
    with pytest.raises(D.NotReady):
        _proposals_ds(monkeypatch, _DownBook()).proposals()


def test_the_checks_and_binding_reads_of_a_run_are_not_ready_when_the_branch_is_down(monkeypatch):
    ds: Any = D.LiveDataSource.__new__(D.LiveDataSource)
    row = {"proposal_digest": "d" * 64, "run_id": "r1", "proposal_id": "p"}
    with pytest.raises(D.NotReady):
        ds._checked(cast(Any, SimpleNamespace(trail=[])), row, [], _DownBook())
    book = SimpleNamespace(all_audit=lambda: [{"proposal_digest": "d" * 64, "rule_version_id": 1, "idempotency_key": "k"}],
                           audit_rows=lambda digest: [], executions_by_key=lambda key: [],
                           rule_version_ids=lambda ids: (_ for _ in ()).throw(ConnectionError("down")))
    ds._approval_binding = lambda *a, **k: SimpleNamespace(status="matched")
    with pytest.raises(D.NotReady):
        ds._checked(cast(Any, SimpleNamespace(trail=[])), row, [], book)


def test_a_refresh_reads_the_run_audit_once_for_all_its_proposals(monkeypatch):
    calls = []
    book = SimpleNamespace(all_audit=lambda: calls.append(1) or [], audit_for=lambda ids: {})
    seen = []
    ds = _proposals_ds(monkeypatch, book, lambda p, row, active, b=None, run_audit=None: seen.append(run_audit) or p)
    assert len(ds.proposals().proposals) == 2
    assert len(calls) == 1 and seen == [[], []]


def test_the_binding_reads_the_run_audit_on_the_branch_and_is_not_ready_when_it_is_down():
    from fins_coworker.mechanics.read_cache import ReadCache
    ds: Any = D.LiveDataSource.__new__(D.LiveDataSource)
    ds._governance = cast(Any, SimpleNamespace(ledger=SimpleNamespace(get=lambda pid: object())))
    ds._executions_for = lambda identity, key: []
    ds._identity = cast(Any, SimpleNamespace(token_value=lambda: "tok"))
    ds._cache = ReadCache(D.WINDOWS)
    ds._ikey = "k"

    def down(digest):
        raise ConnectionError("branch down")
    with pytest.raises(D.NotReady):
        ds._approval_binding({"proposal_digest": "d" * 64, "proposal_id": "p"}, audit_rows=down)


def test_an_unresolved_identity_in_a_run_is_refused(monkeypatch):
    monkeypatch.setenv("PER_PRESENTER_RUNS", "true")
    with pytest.raises(D.ApprovalDenied) as denied:
        live(RUN_ROW, email="")._approve_in_run(RECORD, "d" * 64)
    assert denied.value.reason == "refused"  # no identity is not "not your run": nobody could be checked
