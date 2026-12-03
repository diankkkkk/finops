"""CS-10: separation of duties, shown live. The signed-in auditor reads the routing record and attempts one write,
both under their own token; Unity Catalog refuses the write. The route refuses anyone outside the auditors group,
and anyone who is also an approver (an approver holds MODIFY, so the attempt would prove nothing and could land)."""

import pytest
from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend.datasource import AUDITOR_PROBE_RULE_VERSION_ID, uc_write_refusal

from .fakes import APPROVERS, FakeMe, live_plane

AUDITORS = "fraud-demo-auditors"
AUDITOR_TOKEN, READER_TOKEN, BOTH_TOKEN = "auditor-obo-token", "reader-obo-token", "both-obo-token"


def headers(token, email):
    return {"X-Forwarded-Access-Token": token, "X-Forwarded-Email": email}


AUDITOR = headers(AUDITOR_TOKEN, "connor.lachman@databricks.com")
READER = headers(READER_TOKEN, "marc.leprince@databricks.com")
BOTH = headers(BOTH_TOKEN, "spencer.cook@databricks.com")


@pytest.fixture
def plane():
    me = FakeMe()
    me.user(AUDITOR_TOKEN, "u-1", "connor.lachman@databricks.com", groups=(AUDITORS, "fraud-demo-readers"))
    me.user(READER_TOKEN, "u-2", "marc.leprince@databricks.com", groups=("fraud-demo-readers",))
    me.user(BOTH_TOKEN, "u-3", "spencer.cook@databricks.com", groups=(AUDITORS, APPROVERS))
    p = live_plane(approvers_group=APPROVERS, auditors_group=AUDITORS,
                   me_lookup=lambda token: me.user_client(token).api_client.do("GET", "/Me"))
    p.tables.audit.append({"proposal_id": "prop-1", "segment_code": "T3OXTRV", "version_number": "2",
                           "approver_email": "spencer.cook@databricks.com", "executed_at": "2026-10-23 00:55:15"})
    return p


@pytest.fixture
def client(plane, monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        app.state.datasource = plane.source
        yield c


def test_the_auditor_reads_the_record_and_uc_refuses_their_write(client, plane):
    r = client.post("/api/auditor/verify", headers=AUDITOR)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["principal"] == "connor.lachman@databricks.com" and body["data_mode"] == "live"
    assert [x["proposal_id"] for x in body["record"]] == ["prop-1"]
    w = body["write_attempt"]
    assert w["refused"] is True and w["outcome"] == "refused" and w["target"] == "fraud.rule_version" and "42501" in w["message"]
    assert plane.tables.auditor_writes == []
    # Both statements ran on the auditor's own token, never the app SP.
    tokens = {e.token for e in plane.log if e.route in ("auditor_record", "auditor_write_probe")}
    assert tokens == {AUDITOR_TOKEN}
    probe = next(e for e in plane.log if e.route == "auditor_write_probe")
    assert probe.parameters["rule_version_id"][1] == str(AUDITOR_PROBE_RULE_VERSION_ID)


def test_a_write_that_lands_is_reported_as_a_grant_defect(client, plane):
    plane.tables.uc_modify_tokens.add(AUDITOR_TOKEN)  # planted: the auditor's principal holds MODIFY
    w = client.post("/api/auditor/verify", headers=AUDITOR).json()["write_attempt"]
    assert w["refused"] is False and w["outcome"] == "accepted" and "grant defect" in w["message"]
    # Review M1: the probe is a zero-row INSERT, so even a drifted grant writes nothing.
    assert plane.tables.auditor_writes == []
    probe = next(e for e in plane.log if e.route == "auditor_write_probe")
    assert "WHERE false" in probe.statement and "VALUES" not in probe.statement


def test_a_failure_that_is_not_a_denial_is_inconclusive_not_a_grant_defect(client, plane, monkeypatch):
    # Review L6: a timeout proves nothing either way.
    from fraud_false_decline_demo.backend import datasource as ds_mod

    a = ds_mod._probe_attempt("TIMEOUT", "statement timed out after 60 s")
    assert (a.refused, a.outcome) == (False, "inconclusive") and "grant defect" not in (a.message or "")
    b = ds_mod._probe_attempt(None, "[TABLE_OR_VIEW_NOT_FOUND] fraud.rule_version")
    assert (b.refused, b.outcome) == (False, "inconclusive") and "proves nothing" in (b.message or "")
    c = ds_mod._probe_attempt(None, "[INSUFFICIENT_PERMISSIONS] User does not have MODIFY. SQLSTATE: 42501")
    assert (c.refused, c.outcome) == (True, "refused")


def test_only_auditors_may_run_it_and_nothing_runs_for_others(client, plane):
    r = client.post("/api/auditor/verify", headers=READER)
    assert r.status_code == 403 and r.json() == {"error": "not_auditor"}
    assert not [e for e in plane.log if e.route.startswith("auditor_")]


def test_an_auditor_who_is_also_an_approver_is_not_attempted(client, plane):
    r = client.post("/api/auditor/verify", headers=BOTH)
    assert r.status_code == 409 and r.json() == {"error": "auditor_is_approver"}
    assert not [e for e in plane.log if e.route == "auditor_write_probe"]


def test_no_signed_in_token_is_a_401(client, plane):
    r = client.post("/api/auditor/verify")
    assert r.status_code == 401


def test_no_auditors_group_configured_is_a_503(client, monkeypatch):
    from fraud_false_decline_demo.backend.app import app

    app.state.datasource = live_plane().source
    r = client.post("/api/auditor/verify", headers=AUDITOR)
    assert r.status_code == 503 and r.json() == {"error": "auditor_not_configured"}


def test_me_carries_the_roles_from_the_callers_own_groups(client):
    assert client.get("/api/me", headers=AUDITOR).json()["roles"] == ["auditor"]
    assert client.get("/api/me", headers=BOTH).json()["roles"] == ["approver", "auditor"]
    assert client.get("/api/me", headers=READER).json()["roles"] == []


def test_the_refusal_classifier():
    assert uc_write_refusal("PERMISSION_DENIED", "x") == (True, "PERMISSION_DENIED")
    assert uc_write_refusal(None, "[UNAUTHORIZED_ACCESS] Unauthorized access: PERMISSION_DENIED: no MODIFY")[0]
    assert uc_write_refusal(None, "[INSUFFICIENT_PERMISSIONS] Insufficient privileges ... SQLSTATE: 42501")[0]
    assert uc_write_refusal(None, "[TABLE_OR_VIEW_NOT_FOUND] fraud.rule_version") == (False, "TABLE_OR_VIEW_NOT_FOUND")


def test_mock_says_it_made_no_call(monkeypatch):
    from fraud_false_decline_demo.backend.datasource import MockDataSource

    monkeypatch.setenv("FRAUD_DEMO_MOCK_ROLES", "auditor")
    out = MockDataSource().auditor_verify()
    # Review M2: mock never claims a refusal it did not observe.
    assert out.data_mode == "mock" and out.write_attempt.outcome == "mock" and out.write_attempt.refused is False
    assert (out.write_attempt.message or "").startswith("mock: no workspace call")
