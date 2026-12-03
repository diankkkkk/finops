"""Gate 3 CS-11: the MCP surface. Its tools are the kit registry's own MCP descriptors (one digest with
/api/tool-registry); no tool approves or writes routing; every call binds the caller's identity and a call
without a user token is refused; the advisory tools write nothing."""

import json
import re

import pytest
from fins_coworker import Capability, OBOIdentity, ToolEffect

from fraud_false_decline_demo.backend import mcp
from fraud_false_decline_demo.backend.datasource import MockDataSource
from fraud_false_decline_demo.backend.live import governance, surface
from fraud_false_decline_demo.backend.live.warehouse import UserIdentityRequired

USER = {"x-forwarded-email": "analyst@example.com", "x-forwarded-access-token": "user-token"}


def rpc(client, method, params=None, mid=1, headers=None):
    msg = {"jsonrpc": "2.0", "id": mid, "method": method}
    if params is not None:
        msg["params"] = params
    r = client.post("/mcp", json=msg, headers=USER if headers is None else headers)
    assert r.status_code == 200, r.text
    return r.json()


def call(client, name, arguments=None, headers=None):
    return rpc(client, "tools/call", {"name": name, "arguments": arguments or {}}, headers=headers)["result"]


# --- the contract: one registry, no approve, no routing write ---

def test_mcp_serves_exactly_the_registry_minus_the_consequential_write():
    served = {t["name"] for t in mcp.tools_list()}
    declared = {t.name for t in surface.SURFACE.publishable()}
    assert served == declared - {governance.TOOL}
    assert governance.TOOL in declared and governance.TOOL not in served
    assert served == set(mcp.HANDLERS), "every served tool has exactly one handler"


def test_no_tool_approves_or_writes_routing():
    for t in surface.MCP_TOOLS:
        g = t.governance
        assert g.effect in (ToolEffect.READ, ToolEffect.PROPOSE), t.name
        assert g.required_capability is not Capability.APPROVE and not g.requires_approval, t.name
        assert not t.annotations.destructive_hint, t.name
        assert not re.search(r"approve_|apply_|write|routing_change|set_routing", t.name), t.name
    assert [t.name for t in surface.MCP_TOOLS if t.governance.effect is ToolEffect.PROPOSE] == \
        ["draft_proposal_note", "request_approval"]


def test_tools_list_is_the_kit_descriptor_verbatim(client):
    tools = rpc(client, "tools/list")["result"]["tools"]
    by_name = {d.name: d.as_dict() for d in surface.MCP_TOOLS}
    for t in tools:
        d = by_name[t["name"]]
        assert t["inputSchema"] == d["inputSchema"] and t["outputSchema"] == d["outputSchema"]
        assert t["annotations"] == d["annotations"] and t["_meta"]["governance"] == d["governance"]
        assert t["_meta"]["registryDigest"] == surface.SURFACE_DIGEST


def test_app_and_mcp_publish_one_digest(client):
    reg = client.get("/api/tool-registry").json()
    assert reg["registryDigest"] == surface.SURFACE_DIGEST
    assert {t["name"] for t in reg["mcpTools"]} == {t.name for t in surface.SURFACE.publishable()}
    init = rpc(client, "initialize", {"protocolVersion": "2025-06-18"})["result"]
    assert init["serverInfo"]["version"] == surface.SURFACE_DIGEST[:12]
    assert init["protocolVersion"] == "2025-06-18" and init["capabilities"]["tools"]


def test_the_broker_registry_digest_is_unchanged():
    # Proposals bind governance.REGISTRY_DIGEST; the surface registry must not move it.
    assert [t.name for t in governance.REGISTRY.publishable()] == [governance.TOOL]
    assert surface.SURFACE_DIGEST != governance.REGISTRY_DIGEST


def test_approve_and_routing_write_cannot_be_called(client):
    for name in (governance.TOOL, "approve_proposal", "write_routing"):
        r = rpc(client, "tools/call", {"name": name, "arguments": {}})
        assert r["error"]["code"] == -32602 and "unknown tool" in r["error"]["message"]


# --- reads, on the mock data source ---

def test_reads_return_the_app_payloads(client):
    feed = call(client, "list_feed", {"limit": 5})
    assert not feed["isError"]
    body = json.loads(feed["content"][0]["text"])
    assert len(body["items"]) == 5 and body["data_mode"] == "mock"
    assert feed["structuredContent"]["audit_id"].startswith("mcp-")
    for name in ("get_comparison", "get_source_matrix", "get_routing", "list_proposals", "get_gate_rows"):
        r = call(client, name)
        assert not r["isError"], (name, r)
    hero = json.loads(feed["content"][0]["text"])["items"][0]["request"]["authorization_id"]
    assert not call(client, "get_authorization", {"authorization_id": hero})["isError"]


def test_proposal_record_and_advisory_tools_write_nothing(client):
    props = json.loads(call(client, "list_proposals")["content"][0]["text"])["proposals"]
    pid = props[0]["proposal_id"]
    rec = json.loads(call(client, "get_proposal_record", {"proposal_id": pid})["content"][0]["text"])
    assert rec["proposal_id"] == pid and isinstance(rec["trail"], list)
    before = client.get("/api/proposals").json()
    note = json.loads(call(client, "draft_proposal_note", {"proposal_id": pid, "note": "check T3P"})["content"][0]["text"])
    assert note["written"] is False and note["draft"]["by"] == USER["x-forwarded-email"]
    req = call(client, "request_approval", {"proposal_id": pid})
    if props[0]["status"] == "pending_approval":
        out = json.loads(req["content"][0]["text"])
        assert out["approved"] is False and out["written"] is False and out["proposal_hash"] == props[0]["proposal_hash"]
    else:
        assert req["isError"]
    assert client.get("/api/proposals").json() == before


def test_bad_arguments_are_refused_before_any_read(client):
    assert rpc(client, "tools/call", {"name": "list_feed", "arguments": {"limit": 0}})["error"]["code"] == -32602
    assert rpc(client, "tools/call", {"name": "get_proposal_record",
                                      "arguments": {"proposal_id": "x; DROP"}})["error"]["code"] == -32602
    assert rpc(client, "tools/call", {"name": "list_feed", "arguments": {"limit": 5, "as": "app"}})["error"]["code"] == -32602


# --- identity: bound per call, refused without a user token ---

class RecordingLive(MockDataSource):
    """The live contract on mock data: bind records the identity and refuses a call without a user token."""

    def __init__(self):
        super().__init__()
        self.bound: list[OBOIdentity] = []

    def bind(self, identity):
        if identity is None or not (identity.token_value() or "").strip():
            raise UserIdentityRequired("no x-forwarded-access-token on a live read")
        self.bound.append(identity)
        return self


@pytest.fixture
def live_client(client):
    client.app.state.datasource = RecordingLive()
    return client


def test_each_call_binds_the_caller(live_client):
    assert not call(live_client, "get_routing")["isError"]
    (ident,) = live_client.app.state.datasource.bound
    assert ident.email == USER["x-forwarded-email"] and ident.token_value() == USER["x-forwarded-access-token"]


def test_a_call_without_a_user_token_is_refused_not_served(live_client):
    r = call(live_client, "list_feed", {"limit": 5}, headers={"x-forwarded-email": "analyst@example.com"})
    assert r["isError"] and "sign-in required" in r["content"][0]["text"]
    assert "user-token" not in json.dumps(r)
    assert live_client.app.state.datasource.bound == []


def test_protocol_edges(client):
    r = client.post("/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"}, headers=USER)
    assert r.status_code == 202 and r.content == b""
    assert client.get("/mcp").status_code == 405
    assert rpc(client, "nope")["error"]["code"] == -32601
    assert rpc(client, "ping")["result"] == {}
    assert client.post("/mcp", content=b"{not json", headers={**USER, "content-type": "application/json"}).status_code == 400


# --- review fixes (HIGH-1, MEDIUM-1 to 3, LOW-1, LOW-4, LOW-5) ---

import logging  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

from fraud_false_decline_demo.backend.live.warehouse import UserIdentityRequired as _UIR  # noqa: E402

from . import fakes  # noqa: E402


class Blocking(MockDataSource):
    """routing() blocks until released, like a warehouse poll."""

    def __init__(self):
        super().__init__()
        self.entered, self.release = threading.Event(), threading.Event()

    def routing(self):
        self.entered.set()
        self.release.wait(10)
        return super().routing()


def test_a_slow_tool_call_does_not_block_other_requests(client):
    ds = Blocking()
    client.app.state.datasource = ds
    slow = threading.Thread(target=lambda: call(client, "get_routing"))
    slow.start()
    try:
        assert ds.entered.wait(5), "the slow call never started"
        t0 = time.monotonic()
        assert client.get("/api/tool-registry").status_code == 200
        assert time.monotonic() - t0 < 3, "the event loop was blocked by a tool call"
    finally:
        ds.release.set()
        slow.join(15)


def test_oversize_body_batch_and_call_count_are_refused(client):
    big = {"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {"pad": "x" * (mcp.MAX_BODY_BYTES + 1)}}
    assert client.post("/mcp", json=big, headers=USER).status_code == 413
    batch = [{"jsonrpc": "2.0", "id": i, "method": "ping"} for i in range(mcp.MAX_BATCH + 1)]
    assert client.post("/mcp", json=batch, headers=USER).status_code == 400
    calls = [{"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": "get_routing", "arguments": {}}}
             for i in range(mcp.MAX_CALLS_PER_REQUEST + 1)]
    r = client.post("/mcp", json=calls, headers=USER)
    assert r.status_code == 400 and r.json()["error"]["code"] == -32600
    ok = client.post("/mcp", json=calls[: mcp.MAX_CALLS_PER_REQUEST], headers=USER)
    assert ok.status_code == 200 and len(ok.json()) == mcp.MAX_CALLS_PER_REQUEST


def test_the_log_carries_a_principal_hash_not_the_email_or_token(client, caplog):
    with caplog.at_level(logging.INFO, logger=mcp.__name__):
        assert not call(client, "get_routing")["isError"]
    line = next(r.getMessage() for r in caplog.records if "mcp_call" in r.getMessage())
    assert "principal_sha=" in line and "audit_id=mcp-" in line
    assert USER["x-forwarded-email"] not in line and USER["x-forwarded-access-token"] not in line


def test_mock_mode_refuses_a_call_without_a_user_token(client):
    r = call(client, "get_routing", headers={"x-forwarded-email": "analyst@example.com"})
    assert r["isError"] and "sign-in required" in r["content"][0]["text"]
    assert call(client, "list_proposals", headers={})["isError"]


def test_the_real_live_bind_path_refuses_without_a_token():
    plane = fakes.live_plane()
    with pytest.raises(_UIR):
        plane.source.bind(None)
    r = mcp.call_tool(plane.source, "get_routing", {}, {"x-forwarded-email": "a@databricks.com"})
    assert r["isError"] and "sign-in required" in r["content"][0]["text"]
    assert plane.log == [] and plane.routing_store.reads == 0 and plane.user_clients == []


def test_a_junk_token_is_refused_before_the_sp_routing_read():
    plane = fakes.live_plane()  # its user clients have no /Me: the workspace "rejects" the token
    mcp._attested.clear()
    r = mcp.call_tool(plane.source, "get_routing", {}, {"x-forwarded-access-token": "junk",
                                                         "x-forwarded-email": "a@databricks.com"})
    assert r["isError"] and "sign-in required" in r["content"][0]["text"]
    assert plane.routing_store.reads == 0


def test_an_attested_token_reads_and_a_mismatched_email_is_refused(monkeypatch):
    class _Api:
        def do(self, method, path):
            assert (method, path) == ("GET", "/api/2.0/preview/scim/v2/Me")
            return {"id": "123456", "userName": "a@databricks.com"}

    init = fakes.FakeWorkspaceClient.__init__

    def with_me(self, *args, **kwargs):
        init(self, *args, **kwargs)
        self.api_client = _Api()

    monkeypatch.setattr(fakes.FakeWorkspaceClient, "__init__", with_me)
    plane = fakes.live_plane()
    mcp._attested.clear()
    good = mcp.call_tool(plane.source, "get_routing", {}, {"x-forwarded-access-token": "tok-a",
                                                            "x-forwarded-email": "a@databricks.com"})
    assert not good["isError"] and plane.routing_store.reads == 1
    mcp._attested.clear()
    bad = mcp.call_tool(plane.source, "get_routing", {}, {"x-forwarded-access-token": "tok-b",
                                                           "x-forwarded-email": "someone-else@databricks.com"})
    assert bad["isError"] and plane.routing_store.reads == 1


def test_a_cached_token_is_still_checked_against_the_forwarded_email(monkeypatch):
    # Gate-3 review L4: the forwarded email is compared with the verified principal on every call, cached or not.
    class _Api:
        def do(self, method, path):
            return {"id": "123456", "userName": "a@databricks.com"}

    init = fakes.FakeWorkspaceClient.__init__

    def with_me(self, *args, **kwargs):
        init(self, *args, **kwargs)
        self.api_client = _Api()

    monkeypatch.setattr(fakes.FakeWorkspaceClient, "__init__", with_me)
    plane = fakes.live_plane()
    mcp._attested.clear()
    first = mcp.call_tool(plane.source, "get_routing", {}, {"x-forwarded-access-token": "tok-a",
                                                             "x-forwarded-email": "a@databricks.com"})
    assert not first["isError"]
    again = mcp.call_tool(plane.source, "get_routing", {}, {"x-forwarded-access-token": "tok-a",
                                                             "x-forwarded-email": "someone-else@databricks.com"})
    assert again["isError"] and plane.routing_store.reads == 1


def test_attestations_older_than_the_ttl_are_evicted(monkeypatch):
    mcp._attested.clear()
    mcp._attested["old"] = ("1", "a@databricks.com", 0.0)
    mcp._attested["new"] = ("2", "b@databricks.com", 10_000.0)
    with mcp._attested_lock:
        mcp._evict(10_000.0 + mcp.ATTEST_TTL_S - 1)
    assert set(mcp._attested) == {"new"}


def test_content_type_and_origin_are_checked(client):
    msg = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    r = client.post("/mcp", content=json.dumps(msg), headers={**USER, "content-type": "text/plain"})
    assert r.status_code == 415
    assert client.post("/mcp", json=msg, headers={**USER, "origin": "https://evil.example.com"}).status_code == 403
    assert client.post("/mcp", json=msg, headers={**USER, "origin": "http://testserver"}).status_code == 200


class Untouchable:
    """A data source no handler may read: any attribute but bind is a test failure (_obo is absent, like mock)."""

    mode = "live"

    def bind(self, identity):
        return self

    def __getattr__(self, name):
        if name == "_obo":
            raise AttributeError(name)
        raise AssertionError(f"reconstruct_change touched the data source: {name}")


def test_reconstruct_change_stays_unrouted_and_never_reads(client):
    client.app.state.datasource = Untouchable()
    r = call(client, "reconstruct_change", {"proposal_id": "prop-0001"})
    assert r["isError"] and "not routed" in r["content"][0]["text"]
