"""G2, "Explain this decline": a case note from AI Gateway on one authorization's scored response.

The prompt is that response and nothing else. A note naming any number the response does not carry is
rejected, and the response-only text stands in. Mock mode serves a recorded note through the same check.
The planted case is a note with an invented number: the check must reject it.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest
from databricks.sdk.errors import BadRequest

from fraud_false_decline_demo.backend.ai import note
from fraud_false_decline_demo.backend.ai.note import (
    FIXTURE,
    SYSTEM_PROMPT,
    LiveCaseNotes,
    MockCaseNotes,
    banned_terms,
    check,
    fallback_text,
    numbers,
    prompt,
    view,
)
from fraud_false_decline_demo.backend.contract import ScoringResponse
from fraud_false_decline_demo.backend.fixtures import __file__ as fixtures_init
from pathlib import Path

AUTHS = json.loads((Path(fixtures_init).parent / "authorizations.json").read_text())
BY_ID = {a["request"]["authorization_id"]: a for a in AUTHS}
HERO = 4100231
RECORDED = {n["authorization_id"]: n for n in json.loads(FIXTURE.read_text())["notes"]}
EMAIL = "spencer.cook@databricks.com"


def response(i: int = HERO) -> ScoringResponse:
    return ScoringResponse.model_validate(BY_ID[i]["response"])


# --- the number check ---


def test_number_pattern_skips_codes():
    assert numbers("T3OXTRV new_device_7d 91cf0d8d88738147 XB_TRAVEL") == []
    assert numbers("scored 812.0, under 700. Margin -6.5029.") == ["812.0", "700", "6.5029"]


def test_check_passes_a_grounded_note():
    text = RECORDED[HERO]["text"]
    cited, invented = check(text, response())
    assert invented == []
    assert {c.number for c in cited} >= {"812", "700", "224", "116", "2"}
    assert {c.number: c.field for c in cited}["812"] == "scores[0].score"
    assert banned_terms(text) == []


def test_check_compares_by_value():
    # The response's 812.0 is the note's 812; a rounding of 792.72 is not the response's number.
    assert check("Network score 812, threshold 700.", response())[1] == []
    assert check("Network score 792.7.", response(4113982))[1] == ["792.7"]


@pytest.mark.parametrize("planted", [
    "The network score of 812.0 crossed the threshold. About 81% of cards like this are good.",
    "Network score 812.0. This cardholder has 14 years of tenure.",
    "Declined at 812.0. It would have cost 42 in interchange.",
])
def test_check_rejects_an_invented_number(planted):
    invented = check(planted, response())[1]
    assert invented and "812.0" not in invented


def test_a_rejected_note_shows_the_response_only_text():
    out = MockCaseNotes().note(response(), EMAIL)
    assert out.source == "mock fixture"
    planted = note._note(response(), RECORDED[HERO]["text"] + " Cards like it fail 3 times in 10.", "AI Gateway",
                         "m", "live")
    assert planted.source == "response only" and planted.fallback_reason == "rejected"
    assert planted.rejected_numbers == ["3", "10"]
    assert planted.text == fallback_text(response())


def test_fallback_text_passes_the_check_for_every_fixture_response():
    for a in AUTHS:
        r = ScoringResponse.model_validate(a["response"])
        assert check(fallback_text(r), r)[1] == [], r.authorization_id
        assert banned_terms(fallback_text(r)) == [], r.authorization_id


@pytest.mark.parametrize("planted", [
    "The plaid score of 224 was low.",
    "The EWS score of 116 was low.",
    "network_di_rules decided it at 700.",
    "Its biggest factor was tenure_days.",
    "This is segment T3OXTRV.",
])
def test_a_note_with_a_vendor_brand_or_engineering_name_is_rejected(planted):
    # The case card names the simulated vendors Consortium score and Bureau score and shows no codes (10/22 audit).
    out = note._note(response(), planted, "AI Gateway", "m", "live")
    assert out.source == "response only" and out.fallback_reason == "rejected" and out.rejected_numbers == []


def _ts_record(name: str) -> dict[str, str]:
    ts = (Path(note.__file__).resolve().parents[2] / "ui" / "lib" / "contract.ts").read_text()
    m = re.search(rf"const {name}: Record<string, string> = {{(.*?)}};", ts, re.S)
    assert m, name
    body = m.group(1)
    return dict(re.findall(r'(\w+): "([^"]+)"', body))


def test_note_names_match_the_case_card():
    assert note.SOURCE_NAME == {k: v for k, v in _ts_record("SCRIPT_SOURCE_LABEL").items()}
    assert note.FEATURE_LABEL == _ts_record("FEATURE_LABEL")


def test_scores_use_the_case_card_scale():
    # The issuer model's 1.5 on the 0 to 999 scale is 2 on screen, never 0.0015 or "scored 1.5".
    v = view(response())
    assert [s["score"] for s in v["scores"]] == [812, 224, 116, 2]
    assert v["decline_threshold"] == 700 and all(isinstance(s["score"], int) for s in v["scores"])


# --- the prompt is the scored response only ---


def test_prompt_is_the_scored_response_only():
    a = BY_ID[HERO]
    system, user = prompt(response())
    assert system == {"role": "system", "content": SYSTEM_PROMPT}
    assert re.search(r"\d", SYSTEM_PROMPT) is None
    assert json.loads(user["content"]) == view(response())
    sent = system["content"] + user["content"]
    # Nothing from the feed context or the request: no label, no cardholder, no amount.
    for leak in (a["context"]["cardholder_name"], a["context"]["label_source"], str(a["request"]["amount_requested"]),
                 "is_fraud", "cardholder"):
        assert leak and leak not in sent, leak
    # No vendor brand, engineering name, id, version or hash reaches the model.
    r = response()
    values = " ".join(str(v) for _, v in note._leaves(json.loads(user["content"])))
    assert banned_terms(values) == []
    for leak in (str(r.authorization_id), r.segment_code, r.feature_set_hash, "rule_version", "routing_version",
                 "timing_ms", "inhouse_margin"):
        assert leak not in user["content"], leak


# --- mock mode ---


def test_mock_route_serves_the_recorded_note(client):
    r = client.get(f"/api/auth/{HERO}/note", headers={"X-Forwarded-Email": EMAIL})
    assert r.status_code == 200
    body = r.json()
    assert body["source"] == "mock fixture" and body["data_mode"] == "mock"
    assert body["text"] == RECORDED[HERO]["text"]
    assert body["rejected_numbers"] == [] and body["citations"]


def test_mock_without_a_recording_is_the_response_only_text(client):
    i = AUTHS[0]["request"]["authorization_id"]
    body = client.get(f"/api/auth/{i}/note").json()
    assert body["source"] == "response only" and body["fallback_reason"] == "no_recording"
    assert body["text"] == fallback_text(response(i))


def test_mock_recording_under_another_response_falls_back():
    stale = response().model_copy(update={"decline_threshold": 600.0, "review_threshold": 550.0})
    out = MockCaseNotes().note(stale, EMAIL)
    assert out.source == "response only" and out.fallback_reason == "rejected" and "700" in out.rejected_numbers


def test_note_route_404_for_an_unknown_authorization(client):
    assert client.get("/api/auth/1/note").status_code == 404


# --- live: one tagged, metered gateway call with no tools ---


class FakeApi:
    def __init__(self, reply: Any):
        self.reply, self.calls = reply, []

    def do(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        self.calls.append({"method": method, "path": path, "body": body})
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class FakeServiceClient:
    def __init__(self, reply: Any):
        self.api_client = FakeApi(reply)


def reply(text: str, completion_tokens: int = 180) -> dict[str, Any]:
    return {
        "choices": [{"index": 0, "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": completion_tokens, "total_tokens": 1000 + completion_tokens},
    }


def test_live_call_is_tagged_metered_and_has_no_tools():
    w = FakeServiceClient(reply(RECORDED[HERO]["text"]))
    live = LiveCaseNotes(w, note.DEFAULT_ENDPOINT)
    out = live.note(response(), EMAIL)
    assert out.source == "AI Gateway" and out.text == RECORDED[HERO]["text"]
    (call,) = w.api_client.calls
    assert call["method"] == "POST" and call["path"] == "/serving-endpoints/databricks-claude-haiku-5-5/invocations"
    body = call["body"]
    assert "tools" not in body and "temperature" not in body
    assert body["thinking"] == {"type": "disabled"} and body["max_tokens"] == note.MAX_TOKENS
    assert body["messages"] == prompt(response())
    tags = body["usage_context"]
    assert tags["analyst"] == EMAIL and tags["feature"] == "case_note" and tags["project"] == "fraud-false-decline-demo"
    assert tags["request"] == body["client_request_id"] == f"case-note-{HERO}"
    assert live.budget.used({"analyst": EMAIL}) == 1180


def test_live_note_is_cached_per_case_and_view():
    w = FakeServiceClient(reply(RECORDED[HERO]["text"]))
    live = LiveCaseNotes(w, "e")
    first, again = live.note(response(), EMAIL), live.note(response(), EMAIL)
    assert again == first and len(w.api_client.calls) == 1 and live.budget.used({"analyst": EMAIL}) == 1180
    # A different response (another routing version, another score) is a new call.
    changed = response().model_copy(update={"decline_threshold": 433.0})
    live.note(changed, EMAIL)
    assert len(w.api_client.calls) == 2


def test_a_fallback_note_is_not_cached():
    w = FakeServiceClient(BadRequest("no"))
    live = LiveCaseNotes(w, "e")
    live.note(response(), EMAIL)
    live.note(response(), EMAIL)
    assert len(w.api_client.calls) == 2


def test_live_invented_number_falls_back():
    w = FakeServiceClient(reply("Declined at 812.0. Nine in 10 cards like this are good, about 90%."))
    out = LiveCaseNotes(w, "e").note(response(), EMAIL)
    assert out.source == "response only" and out.rejected_numbers == ["10", "90"]


@pytest.mark.parametrize("bad", [BadRequest("no"), reply("", 10), reply("The network score of 812.0", note.MAX_TOKENS)])
def test_live_model_failure_or_cut_off_note_falls_back(bad):
    out = LiveCaseNotes(FakeServiceClient(bad), "e").note(response(), EMAIL)
    assert out.source == "response only" and out.fallback_reason == "model_error"
    assert out.text == fallback_text(response())
