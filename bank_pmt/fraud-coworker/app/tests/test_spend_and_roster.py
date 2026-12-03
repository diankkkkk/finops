"""Gate 3 CS-8: `/api/spend` reads the kit SpendLedger (the user's note and chat tokens, the process total, the
portfolio agent's latest run from its result line), with USD only when a price is configured. `/api/me` names the
kit roster role from the person's own /Me groups, never fixed desk text."""

import json

from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend.ai import budget as budget_mod
from fraud_false_decline_demo.backend.models import MeOut, SpendOut

from . import fakes
from .test_agent_routes import live  # noqa: F401  (the fixture)
from .test_live_datasource import APPROVER, APPROVER_TOKEN, live_source

READER_TOKEN = "reader-token"
READER = {"X-Forwarded-Access-Token": READER_TOKEN, "X-Forwarded-Email": "marc.reader@databricks.com"}


def _fresh_budget(monkeypatch):
    b = budget_mod.OperatorBudget(ceiling=1000)
    monkeypatch.setattr(budget_mod, "_shared", b)
    return b


def test_spend_reads_the_users_tokens_from_the_ledger(client, monkeypatch):
    b = _fresh_budget(monkeypatch)
    user = "fraud.analyst@demo-issuer.example"
    b.meter({"usage": {"total_tokens": 120}}, {"analyst": user, "run": "case_note.1"})
    b.meter({"usage": {"total_tokens": 30}}, {"analyst": "someone.else@x", "run": "analyst_chat"})
    out = SpendOut.model_validate(client.get("/api/spend").json())
    assert (out.you.operator, out.you.tokens, out.you.ceiling) == (user, 120, 1000)
    assert out.app_total_tokens == 150 and out.agent is None
    # Real metered tokens at the coworker tiles' illustrative price (the kit price table, claude $0.012 / 1K).
    assert out.usd_per_1k_tokens == 0.012 and out.you.usd == 0.0014


def test_usd_follows_the_shared_tile_price_override(client, monkeypatch):
    from fraud_false_decline_demo.backend import datasource as dsm
    b = _fresh_budget(monkeypatch)
    monkeypatch.setitem(dsm.ILLUSTRATIVE_PRICE_TABLE, "claude", 0.5)  # TCO_PRICE_PER_1K_CLAUDE, as every tile reads it (the kit table)
    b.meter({"usage": {"total_tokens": 2000}}, {"analyst": "fraud.analyst@demo-issuer.example"})
    out = SpendOut.model_validate(client.get("/api/spend").json())
    assert out.usd_per_1k_tokens == 0.5 and out.you.usd == 1.0


def test_live_spend_reads_the_agents_latest_run(live, monkeypatch):  # noqa: F811
    _fresh_budget(monkeypatch)
    c, plane, api = live
    run_id = c.post("/api/agent/run", headers=APPROVER).json()["run_id"]
    api.set(run_id, "TERMINATED", "SUCCESS")
    api.logs[run_id * 10] = "PORTFOLIO_AGENT " + json.dumps(
        {"outcome": "no_change", "trail": [], "spend": {"operator": fakes.AGENT_SP, "tokens": 5321, "ceiling": 400000}})
    out = SpendOut.model_validate(c.get("/api/spend", headers=APPROVER).json())
    assert out.agent is not None and (out.agent.tokens, out.agent.ceiling) == (5321, 400000)
    assert out.agent_run_id == run_id and "portfolio_agent run output" in out.source


def test_mock_me_names_the_roster_role(client):
    out = MeOut.model_validate(client.get("/api/me").json())
    assert out.routing_role == "approver" and out.groups == ["fraud-demo-approvers"]


def test_live_me_resolves_the_role_from_the_persons_own_groups(monkeypatch):
    from fraud_false_decline_demo.backend.app import app

    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    source, plane, bp = live_source(json_strings=False)
    bp.me.user(READER_TOKEN, "7002", READER["X-Forwarded-Email"], groups=("fraud-demo-readers",))
    with TestClient(app) as c:
        app.state.datasource = source
        approver = MeOut.model_validate(c.get("/api/me", headers=APPROVER).json())
        reader = MeOut.model_validate(c.get("/api/me", headers=READER).json())
        stranger = MeOut.model_validate(c.get("/api/me", headers={"X-Forwarded-Access-Token": "nobody",
                                                                  "X-Forwarded-Email": "x@y"}).json())
    assert (approver.routing_role, approver.groups) == ("approver", [fakes.APPROVERS])
    assert (reader.routing_role, reader.groups) == (None, ["fraud-demo-readers"])
    assert (stranger.routing_role, stranger.groups) == (None, [])  # a failed /Me read shows no role
    assert APPROVER_TOKEN != READER_TOKEN


def _result(outcome: str, tokens: int) -> str:
    """The `PORTFOLIO_AGENT {...}` line a finished run prints (src/agent/run_agent.py main)."""
    return "PORTFOLIO_AGENT " + json.dumps(
        {"outcome": outcome, "trail": [], "spend": {"operator": fakes.AGENT_SP, "tokens": tokens, "ceiling": 400000}})


def test_a_no_change_tick_does_not_hide_the_run_that_spent(live, monkeypatch):  # noqa: F811
    # The portfolio_agent schedule runs every 15 minutes. A tick with no new metrics halts as no_change before any
    # model call, so its result line says 0 tokens. The dock showed that tick as "the agent's last run: 0 tokens".
    _fresh_budget(monkeypatch)
    c, plane, api = live
    drafted = c.post("/api/agent/run", headers=APPROVER).json()["run_id"]
    api.set(drafted, "TERMINATED", "SUCCESS")
    api.logs[drafted * 10] = _result("pending_approval", 40430)
    tick = c.post("/api/agent/run", headers=APPROVER).json()["run_id"]
    api.set(tick, "TERMINATED", "SUCCESS")
    api.logs[tick * 10] = _result("no_change", 0)
    out = SpendOut.model_validate(c.get("/api/spend", headers=APPROVER).json())
    assert out.agent_run_id == tick and out.agent_run_outcome == "no_change" and out.agent_run_state == "succeeded"
    assert out.agent is not None and out.agent.tokens == 0
    # The run that drafted is still named, with its own tokens.
    assert out.agent_spent is not None and (out.agent_spent.tokens, out.agent_spent_run_id) == (40430, drafted)


def test_a_queued_agent_run_is_reported_not_hidden(live, monkeypatch):  # noqa: F811
    _fresh_budget(monkeypatch)
    c, plane, api = live
    drafted = c.post("/api/agent/run", headers=APPROVER).json()["run_id"]
    api.set(drafted, "TERMINATED", "SUCCESS")
    api.logs[drafted * 10] = _result("pending_approval", 40430)
    queued = c.post("/api/agent/run", headers=APPROVER).json()["run_id"]  # PENDING: no result yet
    out = SpendOut.model_validate(c.get("/api/spend", headers=APPROVER).json())
    assert out.agent is None and out.agent_run_state == "queued" and out.agent_run_id == queued
    assert out.agent_spent_run_id == drafted and out.agent_spent is not None and out.agent_spent.tokens == 40430
