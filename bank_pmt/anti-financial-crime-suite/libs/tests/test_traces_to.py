"""The scoped trace-destination redirect (``agent_framework.mlflow_tracing.traces_to``).

One journey can be produced by two processes: a batch job suspends a case's human-review step, and the intake
app resumes it when a reviewer decides. MLflow 3 binds an experiment permanently to one UC trace location, so
each writes to its own tables — and the Agent Ledger groups a session WITHIN one source table, so the journey
renders as two disconnected graphs. This redirects the resuming half so both land together.

It reaches past a deliberate guard in MLflow's public API into a private ContextVar, which is why these tests
exist: they pin the properties that make that acceptable — the location must be RESOLVED (a hand-built one
makes the exporter silently drop every span, which is how this failed the first time), it is scoped, it
restores, and it degrades loudly rather than failing the review it only decorates.

Run: ``python3 -m pytest libs/tests/test_traces_to.py``.
"""
from __future__ import annotations

import asyncio
import threading

import pytest

import agent_framework.mlflow_tracing as mt
from agent_framework.mlflow_tracing import traces_to


class _Location:
    """A resolved UC location — the shape the backend returns, with its table names filled in."""

    def __init__(self, table="cat.audit.kyc_batch_otel_spans"):
        self.full_otel_spans_table_name = table


@pytest.fixture(autouse=True)
def _no_cache():
    mt._resolved_locations.clear()
    yield
    mt._resolved_locations.clear()


@pytest.fixture
def resolved(monkeypatch):
    """Stub the resolution so these tests exercise the redirect, not the workspace."""
    calls = []

    def _fake(name):
        calls.append(name)
        return _Location()

    monkeypatch.setattr(mt, "_resolved_trace_location", _fake)
    return calls


def _destination():
    from mlflow.tracing.provider import _MLFLOW_TRACE_USER_DESTINATION

    return _MLFLOW_TRACE_USER_DESTINATION.get()


def test_the_redirect_sets_the_target_experiments_resolved_location(resolved):
    with traces_to(experiment_name="/Shared/batch"):
        d = _destination()
        assert d is not None, "no destination was set, so traces go to this process's own tables"
        assert d.full_otel_spans_table_name == "cat.audit.kyc_batch_otel_spans"
    assert resolved == ["/Shared/batch"]


def test_a_location_without_a_resolved_table_name_is_refused():
    """THE defect that broke this the first time. A ``UnityCatalog(catalog, schema, table_prefix)`` built by
    hand has no ``_otel_spans_table_name`` — the backend fills that in when it links the experiment. The UC
    exporter reads exactly that field, so a hand-built location makes it log "No active spans table name
    found" and DROP the batch: the reviewer's decision is recorded in the governed record and its trace
    vanishes entirely, which is worse than landing in the wrong table.

    So the resolver refuses a location that would export nothing, rather than installing it."""
    class _Store:
        def get_experiment(self, _id):
            return type("E", (), {"trace_location": type("L", (), {
                "full_otel_spans_table_name": None})()})()

    import sys
    import types

    fake_mlflow = types.SimpleNamespace(
        get_experiment_by_name=lambda name: type("E", (), {"experiment_id": "1"})())
    utils = types.ModuleType("mlflow.tracking._tracking_service.utils")
    utils._get_store = lambda: _Store()
    saved = {k: sys.modules.get(k) for k in ("mlflow", "mlflow.tracking._tracking_service.utils")}
    sys.modules["mlflow"] = fake_mlflow
    sys.modules["mlflow.tracking._tracking_service.utils"] = utils
    try:
        with pytest.raises(RuntimeError, match="no resolved UC trace location"):
            mt._resolved_trace_location("/Shared/batch")
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


def test_the_resolved_location_is_looked_up_once_and_then_cached(monkeypatch):
    """The experiment→location link is permanent (MLflow 3 binds one experiment to one location for good), so
    re-reading it on every decision would be a workspace round-trip for a value that cannot change. Asserted
    against the REAL resolver, counting how often it reaches the store."""
    import sys
    import types

    lookups = []

    class _Store:
        def get_experiment(self, _id):
            lookups.append(_id)
            return type("E", (), {"trace_location": _Location()})()

    fake_mlflow = types.SimpleNamespace(
        get_experiment_by_name=lambda name: type("E", (), {"experiment_id": "exp-1"})())
    utils = types.ModuleType("mlflow.tracking._tracking_service.utils")
    utils._get_store = lambda: _Store()
    monkeypatch.setitem(sys.modules, "mlflow", fake_mlflow)
    monkeypatch.setitem(sys.modules, "mlflow.tracking._tracking_service.utils", utils)

    first = mt._resolved_trace_location("/Shared/batch")
    second = mt._resolved_trace_location("/Shared/batch")
    assert first is second
    assert lookups == ["exp-1"], f"the location was looked up {len(lookups)} times, not once"


def test_the_previous_destination_is_restored_afterwards(resolved):
    """A leaked redirect would send every later trace in this process to the batch tables — silently, and for
    conversations that have nothing to do with a batch case."""
    before = _destination()
    with traces_to(experiment_name="/Shared/batch"):
        pass
    assert _destination() == before


def test_another_thread_does_not_inherit_the_redirect(resolved):
    """A concurrent request must never have its traces diverted into another's destination. Context-local is
    what makes this usable in a web app at all — a global would be a race on an audit record."""
    seen = {}
    with traces_to(experiment_name="/Shared/batch"):
        t = threading.Thread(target=lambda: seen.setdefault("d", _destination()))
        t.start()
        t.join()
    assert seen["d"] is None


def test_the_awaited_work_inside_the_block_inherits_it(resolved):
    """The redirect has to reach the graph work being awaited, which runs in child tasks — otherwise it
    decorates nothing. ContextVars copy into new tasks, which is the behaviour relied on."""
    async def _inner():
        with traces_to(experiment_name="/Shared/batch"):
            return await asyncio.create_task(asyncio.sleep(0, result=_destination()))

    assert asyncio.run(_inner()).full_otel_spans_table_name.endswith("kyc_batch_otel_spans")


def test_a_failed_redirect_degrades_instead_of_failing_the_work(monkeypatch, caplog):
    """The block wraps a REVIEWER'S DECISION. Losing the redirect costs the ledger a stitched graph; raising
    would cost the reviewer their decision, so it must never do that — and must say so at ERROR, because a
    silently split journey is what would mislead an auditor."""
    def _boom(_name):
        raise RuntimeError("no such experiment")

    monkeypatch.setattr(mt, "_resolved_trace_location", _boom)
    ran = False
    with caplog.at_level("ERROR"):
        with traces_to(experiment_name="/Shared/missing"):
            ran = True
    assert ran, "the block did not execute, so a tracing problem stopped real work"
    assert any(r.levelname == "ERROR" for r in caplog.records), "the failure was silent"


if __name__ == "__main__":
    import sys

    sys.exit(pytest.main([__file__, "-q"]))
