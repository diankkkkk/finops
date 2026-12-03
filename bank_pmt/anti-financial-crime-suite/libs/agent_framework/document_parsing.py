"""Document parsing via ``ai_parse_document`` over the SQL warehouse — for the intake app (no Spark).

The FastAPI intake app has no SparkSession, so it cannot call ``ai_parse_document`` on a Spark
DataFrame the way the batch does. Instead it passes the uploaded bytes to the warehouse as a bound
base64 parameter and parses them inline: ``ai_parse_document(unbase64(:b64))``. This is reliable
(no dependency on ``read_files`` seeing a just-written volume file, which is eventually-consistent on
managed volumes) and keeps the raw bytes out of the SQL text (bound param, not interpolation).

``parse_document_bytes`` returns the raw parse JSON + a derived ``extraction_quality`` (good | poor |
unreadable) computed from the parse's element confidences — poor/unreadable is the signal the agent
uses to ask the customer to re-upload a clearer photo (the document decides the outcome, not
scaffolding). ``summarise_fields`` pulls the human-readable text elements for the agent to inspect.
"""
from __future__ import annotations

import base64
import json
import logging

logger = logging.getLogger(__name__)

# Confidence thresholds for the derived extraction_quality (documents.extraction_quality enum).
_GOOD_MIN = 0.85     # mean element confidence at/above this → good
_POOR_MIN = 0.50     # between poor_min and good_min → poor (ask re-upload); below → unreadable


def parse_document_bytes(content: bytes, *, warehouse_id: str, workspace_client=None) -> dict:
    """Parse a document's raw bytes via the warehouse. Returns
    ``{"parsed": <raw JSON str|None>, "extraction_quality": good|poor|unreadable, "elements": [...]}``.

    Fail-closed: if the parse errors or yields nothing, quality is ``unreadable`` (→ the agent asks for
    a re-upload) — never a fabricated success.
    """
    from agent_framework.sql import run_query

    b64 = base64.b64encode(content).decode()
    try:
        rows = run_query(
            "SELECT CAST(ai_parse_document(unbase64(:b64)) AS STRING) AS parsed",
            warehouse_id=warehouse_id, workspace_client=workspace_client,
            parameters=[{"name": "b64", "value": b64, "type": "STRING"}])
    except Exception as exc:  # noqa: BLE001 — fail-closed
        # The parse never ran. Quality stays 'unreadable' so nothing downstream treats the document as
        # read — but the caller is told this was a FAILURE, not a bad photo. Telling somebody their scan is
        # unclear when the parser errored sends them to re-photograph a document that was fine, and hides
        # an outage behind what reads as ordinary document quality.
        detail = f"{exc.__class__.__name__}: {exc}"[:300]
        logger.error("ai_parse_document FAILED — the document is recorded as unreadable, but the scan was "
                     "never assessed: %s", detail)
        return {"parsed": None, "extraction_quality": "unreadable", "elements": [],
                "parse_failed": True, "error": detail}
    parsed = rows[0][0] if rows else None
    if not parsed:
        logger.error("ai_parse_document returned no result — the document is recorded as unreadable, but "
                     "the scan was never assessed")
        return {"parsed": None, "extraction_quality": "unreadable", "elements": [],
                "parse_failed": True, "error": "the parser returned no result"}

    elements = _elements(parsed)
    quality = _quality(elements)
    return {"parsed": parsed, "extraction_quality": quality, "elements": elements}


def _elements(parsed: str) -> list[dict]:
    """The document-AI element list (content + confidence per region), or [] if unparseable."""
    try:
        doc = json.loads(parsed)
    except (json.JSONDecodeError, TypeError):
        return []
    els = (doc.get("document") or {}).get("elements") if isinstance(doc, dict) else None
    return els if isinstance(els, list) else []


def _quality(elements: list[dict]) -> str:
    """Derive extraction_quality from the mean element confidence. No readable elements → unreadable."""
    confs = [e.get("confidence") for e in elements
             if isinstance(e, dict) and isinstance(e.get("confidence"), (int, float))
             and (e.get("content") or "").strip()]
    if not confs:
        return "unreadable"
    mean = sum(confs) / len(confs)
    if mean >= _GOOD_MIN:
        return "good"
    if mean >= _POOR_MIN:
        return "poor"
    return "unreadable"


def summarise_fields(elements: list[dict], *, limit: int = 40) -> str:
    """A compact newline-joined dump of the readable text elements, for the agent to inspect the
    parsed name / DOB / nationality against what the customer declared."""
    lines = []
    for e in elements:
        if not isinstance(e, dict):
            continue
        txt = (e.get("content") or "").strip()
        if txt:
            lines.append(txt)
        if len(lines) >= limit:
            break
    return "\n".join(lines)
