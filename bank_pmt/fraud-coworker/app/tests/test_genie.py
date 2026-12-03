"""G1, "Ask about this": the Genie Conversation API on space 01f1cda1..., as the signed-in user.

The route forwards the request header's token through the kit's fail-closed OBO policy and never the app
service principal's. A token in the body is rejected. A Genie failure is a plain error state. Mock mode
serves the recorded answer and says so. The planted case proves the token check catches an SP route.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import pytest
from databricks.sdk.errors import PermissionDenied, Unauthenticated
from databricks.sdk.service.dashboards import (
    GenieAttachment,
    GenieGetMessageQueryResultResponse,
    GenieMessage,
    GenieQueryAttachment,
    GenieResultMetadata,
    GenieSuggestedQuestionsAttachment,
    MessageStatus,
    TextAttachment,
)
from databricks.sdk.service.sql import ColumnInfo, ResultData, ResultManifest, ResultSchema, StatementResponse
from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend.ai.genie import CLOSING_QUESTION, DEFAULT_SPACE, MOCK_MISS, LiveGenie
from fraud_false_decline_demo.backend.models import GenieAnswerOut

from .fakes import SERVICE_TOKEN, FakeConfig

USER_TOKEN = "user-obo-token-for-genie"
USER = {"X-Forwarded-Access-Token": USER_TOKEN, "X-Forwarded-Email": "spencer.cook@databricks.com"}
SQL = "SELECT segment_code, COUNT(*) AS fraud_chargebacks FROM dispute.dispute_case GROUP BY segment_code"


@dataclass
class Call:
    token: str
    method: str
    args: tuple[Any, ...]


@dataclass
class GeniePlane:
    """Every Genie call, with the token of the client it ran on. `fail` makes the message come back as given."""

    calls: list[Call] = field(default_factory=list)
    made: list[str] = field(default_factory=list)
    fail: Any = None


class FakeGenieApi:
    def __init__(self, token: str, plane: GeniePlane):
        self._token, self._plane = token, plane

    def _log(self, method: str, *args: Any) -> None:
        self._plane.calls.append(Call(self._token, method, args))

    def _message(self, conversation_id: str) -> GenieMessage:
        if isinstance(self._plane.fail, Exception):
            raise self._plane.fail
        if self._plane.fail is not None:
            return GenieMessage(space_id=DEFAULT_SPACE, conversation_id=conversation_id, content="q",
                                message_id="m-1", status=self._plane.fail)
        return GenieMessage(
            space_id=DEFAULT_SPACE, conversation_id=conversation_id, content="q", message_id="m-1",
            status=MessageStatus.COMPLETED,
            attachments=[
                GenieAttachment(attachment_id="a-text", text=TextAttachment(content="Synthetic data. T3PXTRV has 41.")),
                GenieAttachment(attachment_id="a-sql", query=GenieQueryAttachment(
                    query=SQL, title="Fraud chargebacks by segment", description="Approved, then disputed as fraud.",
                    query_result_metadata=GenieResultMetadata(row_count=2, is_truncated=False))),
                GenieAttachment(attachment_id="a-sugg", suggested_questions=GenieSuggestedQuestionsAttachment(
                    questions=["How many days after the transaction were fraud chargebacks filed?"])),
            ],
        )

    def start_conversation_and_wait(self, space_id: str, content: str, **_: Any) -> GenieMessage:
        self._log("start_conversation_and_wait", space_id, content)
        return self._message("c-1")

    def create_message_and_wait(self, space_id: str, conversation_id: str, content: str, **_: Any) -> GenieMessage:
        self._log("create_message_and_wait", space_id, conversation_id, content)
        return self._message(conversation_id)

    def get_message_attachment_query_result(self, space_id: str, conversation_id: str, message_id: str,
                                            attachment_id: str) -> GenieGetMessageQueryResultResponse:
        self._log("get_message_attachment_query_result", space_id, conversation_id, message_id, attachment_id)
        return GenieGetMessageQueryResultResponse(statement_response=StatementResponse(
            manifest=ResultManifest(schema=ResultSchema(columns=[ColumnInfo(name="segment_code"),
                                                                 ColumnInfo(name="fraud_chargebacks")])),
            result=ResultData(data_array=[["T3PXTRV", "41"], ["T3OXTRV", "22"]]),
        ))


class FakeGenieClient:
    config = FakeConfig()

    def __init__(self, token: str, plane: GeniePlane):
        self.token = token
        self.genie = FakeGenieApi(token, plane)


def live_genie(plane: GeniePlane, cls: type[LiveGenie] = LiveGenie) -> LiveGenie:
    def factory(*, host: str, token: str, auth_type: str) -> FakeGenieClient:
        assert auth_type == "pat" and host == FakeConfig.host
        plane.made.append(token)
        return FakeGenieClient(token, plane)

    return cls(FakeGenieClient(SERVICE_TOKEN, plane), DEFAULT_SPACE, client_factory=factory)


def assert_user_token_only(plane: GeniePlane) -> None:
    """The G1 identity rule: at least one Genie call, every one on the user's forwarded token, none on the SP's."""
    assert plane.calls, "expected Genie calls"
    assert not any(c.token == SERVICE_TOKEN for c in plane.calls), "a Genie call ran as the app service principal"
    assert {c.token for c in plane.calls} == {USER_TOKEN}
    assert plane.made == [USER_TOKEN]


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    return app


@pytest.fixture
def live(app):
    plane = GeniePlane()
    with TestClient(app) as c:
        app.state.genie = live_genie(plane)
        yield c, plane


def test_ask_forwards_the_user_token_never_the_sp(live):
    c, plane = live
    r = c.post("/api/genie/ask", json={"question": CLOSING_QUESTION}, headers=USER)
    assert r.status_code == 200, r.text
    a = GenieAnswerOut.model_validate(r.json())
    assert_user_token_only(plane)
    assert [x.method for x in plane.calls] == ["start_conversation_and_wait", "get_message_attachment_query_result"]
    assert plane.calls[0].args == (DEFAULT_SPACE, CLOSING_QUESTION)
    # Genie's text, the SQL it ran and the rows it got, as returned. The app adds nothing.
    assert a.text == "Synthetic data. T3PXTRV has 41."
    assert a.source == "Genie space" and a.data_mode == "live"
    (q,) = a.queries
    assert q.sql == SQL and q.columns == ["segment_code", "fraud_chargebacks"]
    assert q.rows == [["T3PXTRV", "41"], ["T3OXTRV", "22"]] and q.row_count == 2 and not q.truncated
    assert a.suggested_questions == ["How many days after the transaction were fraud chargebacks filed?"]
    assert a.space_url == f"{FakeConfig.host}/genie/rooms/{DEFAULT_SPACE}"


def test_follow_up_stays_in_the_conversation_as_the_user(live):
    c, plane = live
    r = c.post("/api/genie/ask", json={"question": "And by reason code?", "conversation_id": "c-9"}, headers=USER)
    assert r.status_code == 200, r.text
    assert plane.calls[0].method == "create_message_and_wait"
    assert plane.calls[0].args == (DEFAULT_SPACE, "c-9", "And by reason code?")
    assert {c.token for c in plane.calls} == {USER_TOKEN}


def test_a_token_in_the_body_is_rejected_and_nothing_runs(live):
    c, plane = live
    for body in ({"question": "q", "token": USER_TOKEN}, {"question": "q", "access_token": SERVICE_TOKEN}):
        r = c.post("/api/genie/ask", json=body, headers=USER)
        assert r.status_code == 422, r.text
    assert plane.calls == [] and plane.made == []


@pytest.mark.parametrize("headers", [{}, {"X-Forwarded-Email": "spencer.cook@databricks.com"},
                                     {"X-Forwarded-Access-Token": "   "}])
def test_no_user_token_is_401_and_no_call(live, headers):
    c, plane = live
    r = c.post("/api/genie/ask", json={"question": CLOSING_QUESTION}, headers=headers)
    assert r.status_code == 401 and r.json() == {"error": "user_identity_required"}
    assert plane.calls == [] and plane.made == []


@pytest.mark.parametrize("fail", [MessageStatus.FAILED, MessageStatus.CANCELLED, PermissionDenied("no CAN RUN"),
                                  TimeoutError("waited 120s")])
def test_a_genie_error_is_a_plain_error_state(live, fail):
    c, plane = live
    plane.fail = fail
    r = c.post("/api/genie/ask", json={"question": CLOSING_QUESTION}, headers=USER)
    assert r.status_code == 502 and r.json() == {"error": "genie_error"}
    assert {c.token for c in plane.calls} == {USER_TOKEN}


def test_a_rejected_user_token_is_401_not_a_fallback(live):
    c, plane = live
    plane.fail = Unauthenticated("bad token")
    r = c.post("/api/genie/ask", json={"question": CLOSING_QUESTION}, headers=USER)
    assert r.status_code == 401 and r.json() == {"error": "user_identity_required"}
    assert not any(x.token == SERVICE_TOKEN for x in plane.calls)


def test_token_never_logged_or_echoed(live, caplog):
    c, plane = live
    with caplog.at_level(logging.DEBUG):
        ok = c.post("/api/genie/ask", json={"question": CLOSING_QUESTION}, headers=USER)
        plane.fail = MessageStatus.FAILED
        bad = c.post("/api/genie/ask", json={"question": CLOSING_QUESTION}, headers=USER)
    assert USER_TOKEN not in ok.text + bad.text
    logged = "\n".join(rec.getMessage() for rec in caplog.records)
    assert "genie" in logged and USER_TOKEN not in logged


class _PlantedSpGenie(LiveGenie):
    """PLANTED: a route that asks Genie on the app service principal's client."""

    def _user(self, identity):
        return self._policy.service_client


def test_planted_sp_route_fails_the_token_check(app):
    plane = GeniePlane()
    with TestClient(app) as c:
        app.state.genie = live_genie(plane, _PlantedSpGenie)
        r = c.post("/api/genie/ask", json={"question": CLOSING_QUESTION}, headers=USER)
    assert r.status_code == 200  # the planted route "works", which is the danger
    with pytest.raises(AssertionError, match="app service principal"):
        assert_user_token_only(plane)


# --- mock mode: the recorded answer, labeled mock ---


def test_mock_serves_the_recorded_closing_answer(client):
    space = client.get("/api/genie/space").json()
    assert space["data_mode"] == "mock" and space["suggestions"][0] == CLOSING_QUESTION
    assert space["space_url"].endswith(f"/genie/rooms/{DEFAULT_SPACE}")
    a = GenieAnswerOut.model_validate(client.post("/api/genie/ask", json={"question": CLOSING_QUESTION}).json())
    assert a.source == "mock fixture" and a.data_mode == "mock"
    assert a.text and a.text.startswith("Synthetic data.") and "simulated" in a.text
    (q,) = a.queries
    assert "fraud_ops.t4_source_matrix" in q.sql and "plant = 'none'" in q.sql
    assert q.columns[:3] == ["chargeback_reason_code", "segment_code", "fraud_chargebacks"]
    assert q.row_count == len(q.rows) == 18


def test_mock_answer_text_uses_only_numbers_in_its_rows(client):
    """The recorded text quotes the rows. 80 is the space's stated catch point, not a result."""
    import re

    a = GenieAnswerOut.model_validate(client.post("/api/genie/ask", json={"question": CLOSING_QUESTION}).json())
    in_rows = {v for r in a.queries[0].rows for v in r if v is not None}
    # Standalone numbers only: the 3 in T3PXTRV is part of a segment code, not a figure.
    quoted = set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?!\w)", a.text or "")) - {"80"}
    assert quoted and quoted <= in_rows, quoted - in_rows


def test_mock_other_question_says_mock_and_shows_no_numbers(client):
    a = GenieAnswerOut.model_validate(client.post("/api/genie/ask", json={"question": "What is the weather?"}).json())
    assert a.text == MOCK_MISS and a.queries == [] and a.source == "mock fixture"
