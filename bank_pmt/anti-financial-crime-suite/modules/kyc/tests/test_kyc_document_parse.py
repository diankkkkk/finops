"""A parser that failed is not a document that was unreadable.

Both end up recorded as ``extraction_quality='unreadable'``, and they must — nothing downstream may treat a
document nobody read as read. But the two are different events, and the agent acts on the difference: it
tells the customer their scan is unclear and asks for another photo. Do that for a parser outage and somebody
is sent away to re-photograph a document that was fine, or refused for it.

This was found on a byte-identical synthetic passport: 21 parses returned ``good``, 2 returned
``unreadable`` with no parse stored at all — the parse had failed, not the scan.

Run: ``python3 -m pytest modules/kyc/tests/test_kyc_document_parse.py``.
"""
from __future__ import annotations

import json

import agent_framework.document_parsing as dp
import agent_framework.sql as afs


def _with_query(fn, *, content=b"passport-bytes"):
    original = afs.run_query
    afs.run_query = fn
    try:
        return dp.parse_document_bytes(content, warehouse_id="w")
    finally:
        afs.run_query = original


def _doc(*confidences: float) -> list:
    elements = [{"content": f"FIELD-{i}", "confidence": c} for i, c in enumerate(confidences)]
    return [[json.dumps({"document": {"elements": elements}})]]


def test_a_failed_parse_says_so_rather_than_blaming_the_document():
    """The caller needs to tell an outage from a bad photo, so a failure carries ``parse_failed``. Quality
    still reads unreadable: a document nobody read must never be treated as read."""
    def _raise(*_a, **_k):
        raise RuntimeError("warehouse timeout")

    result = _with_query(_raise)
    assert result["extraction_quality"] == "unreadable"
    assert result["parse_failed"] is True
    assert "timeout" in result["error"]


def test_an_empty_result_is_also_a_failure_not_a_verdict():
    """The parser returning nothing says nothing about the scan — it is the same event as an error."""
    result = _with_query(lambda *_a, **_k: [])
    assert result["extraction_quality"] == "unreadable" and result["parse_failed"] is True

    result = _with_query(lambda *_a, **_k: [[None]])
    assert result["extraction_quality"] == "unreadable" and result["parse_failed"] is True


def test_a_genuinely_poor_scan_is_not_flagged_as_a_failure():
    """A parse that RAN and read little is a real verdict about the document, so the agent should ask for a
    clearer photo. It must not be confused with the parser failing — mixing them either hides outages or
    stops the agent asking for a re-upload when it should."""
    blurry = _with_query(lambda *_a, **_k: _doc(0.2, 0.3))
    assert blurry["extraction_quality"] == "unreadable"
    assert not blurry.get("parse_failed"), "a low-confidence parse was reported as a parser failure"

    middling = _with_query(lambda *_a, **_k: _doc(0.6, 0.7))
    assert middling["extraction_quality"] == "poor"
    assert not middling.get("parse_failed")

    clean = _with_query(lambda *_a, **_k: _doc(0.98, 0.95))
    assert clean["extraction_quality"] == "good"
    assert not clean.get("parse_failed")


def test_the_upload_path_retries_a_failed_parse_before_believing_it():
    """The parser has failed on bytes it read cleanly minutes earlier, so a single failure is not evidence
    about the document. The upload endpoint retries once before the agent tells a customer their photo is
    unclear."""
    from pathlib import Path
    src = (Path(__file__).parents[1] / "kyc" / "app" / "documents.py").read_text()
    assert src.count("parse_document_bytes(") >= 2, "a failed parse is believed on the first attempt"
    assert 'pr.get("parse_failed")' in src, "the upload path cannot tell a failure from a bad scan"


if __name__ == "__main__":
    import sys

    import pytest
    sys.exit(pytest.main([__file__, "-q"]))
