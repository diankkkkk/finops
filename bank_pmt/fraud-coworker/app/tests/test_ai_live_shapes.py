"""G8: the G2 case note and the G3 chat on live data shapes, which the mock fixtures do not carry.

- Live feed and detail responses are scored on replayed point-in-time features (`feature_source` "replay");
  every mock fixture is "batch_seed". The note must not call replayed features live.
- The gateway can return the content blocks serialized as a JSON string (the portfolio agent's live run, 10/22).
- A segment with no fraud in the window has `catch` None (494f539). The chat tool result says "not defined" in
  words, so the model is not left to render a null as 0 next to the row's n_fraud 0.
"""

from __future__ import annotations

import json

import pytest

from fraud_false_decline_demo.backend.ai import chat, note
from fraud_false_decline_demo.backend.ai.genie import MockGenie
from fraud_false_decline_demo.backend.contract import ScoringResponse
from fraud_false_decline_demo.backend.datasource import MockDataSource
from fraud_false_decline_demo.backend.models import GateRowsOut

from .test_case_note import EMAIL, HERO, RECORDED, FakeServiceClient, response

BLOCKS = [{"type": "reasoning", "summary": [{"type": "summary_text", "text": "Score 999 of 1000."}]}]


def live_response(feature_source: str) -> ScoringResponse:
    return response().model_copy(update={"feature_source": feature_source})


@pytest.mark.parametrize("content, text", [
    (json.dumps([*BLOCKS, {"type": "text", "text": "The note."}]), "The note."),
    ([*BLOCKS, {"type": "output_text", "text": "The note."}], "The note."),
    ([*BLOCKS, {"type": "text", "text": "The "}, {"type": "text", "text": "note."}], "The note."),
    ("The note.", "The note."),
    ('[{"type": not json', '[{"type": not json'),
])
def test_text_unwraps_every_block_shape(content, text):
    assert note._text(content) == text


def test_live_note_on_blocks_serialized_as_a_string():
    """Unwrapped, the recorded note passes; left as the raw JSON string, the reasoning's 999 and 1000 would be
    numbers the view does not have, and the analyst would get the fallback instead of the note."""
    raw = json.dumps([*BLOCKS, {"type": "text", "text": RECORDED[HERO]["text"]}])
    w = FakeServiceClient({
        "choices": [{"index": 0, "message": {"role": "assistant", "content": raw}}],
        "usage": {"prompt_tokens": 1000, "completion_tokens": 180, "total_tokens": 1180}})
    out = note.LiveCaseNotes(w, note.DEFAULT_ENDPOINT).note(live_response("replay"), EMAIL)
    assert out.source == "AI Gateway" and out.text == RECORDED[HERO]["text"] and out.rejected_numbers == []


@pytest.mark.parametrize("feature_source", ["replay", "missing", "batch_seed", "rtm"])
def test_note_prompt_names_where_the_features_came_from(feature_source):
    r = live_response(feature_source)
    system, user = note.prompt(r)
    assert json.loads(user["content"])["issuer_model_features_from"] == note.FEATURES_FROM[feature_source]
    assert ("Never call the features live, current or real time unless the JSON says they are kept current by the "
            "real-time stream.") in system["content"]
    assert ("real-time stream" in note.FEATURES_FROM[feature_source]) == (feature_source == "rtm")
    fb = note.fallback_text(r)
    assert note.check(fb, r)[1] == [] and "\u2014" not in fb and note.banned_terms(fb) == []


def _no_fraud_matrix(ds: MockDataSource) -> GateRowsOut:
    g = MockDataSource.gate_rows(ds)
    rows = [r.model_copy(update={"n_fraud": 0, "catch": None}) if r.segment_code == "T3PXTRV" and r.source == "ews"
            else r for r in g.matrix_rows]
    return g.model_copy(update={"matrix_rows": rows})


def test_gate_rows_tool_says_not_defined_for_a_null_catch(monkeypatch):
    ds = MockDataSource()
    monkeypatch.setattr(ds, "gate_rows", lambda: _no_fraud_matrix(ds))
    out = chat.execute(chat.tools(ds, MockGenie(), None), "c-1", "read_gate_rows", {"segment_code": "T3PXTRV"})
    assert out.ok
    ews = next(r for r in out.result["matrix_rows"] if r["source"] == "Bureau score")  # display form (P1-11)
    assert ews["catch"] == chat.UNDEFINED["catch"] and ews["n_fraud"] == 0
    assert all(v is not None for r in out.result["matrix_rows"] for v in r.values())
    assert "Never write it as 0." in chat.SYSTEM_PROMPT
    answer = "For T3PXTRV the simulated Bureau score's fraud catch is not defined: no fraud in this segment in the window."
    assert chat.check(answer, [out])[1] == []
