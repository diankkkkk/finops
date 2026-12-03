"""Extract the live conversation's onboarding screens into ``screening_checks`` rows.

The conversational agent runs KYC's screening UC functions (``sanctions_check``, ``pep_screening`` /
``enhanced_pep_screening``, ``check_fraud``, ``news_search``, ``check_sanctioned_country``) as it
onboards a walk-in. Their results land in the checkpointed message history as ``ToolMessage``s — not
in a structured state channel — so at decision time we reconstruct the screens FROM those tool
messages and persist one ``screening_checks`` row per list, exactly as the batch pipeline does. This
is what lets a live-onboarded customer pass ``verify.py``'s ``decided_without_screens`` invariant.

A UC function tool serialises its result to JSON ``{"format":"CSV","value":"<header>\\n<rows>", ...}``
(``unitycatalog.ai`` ``FunctionExecutionResult.to_json``): a header-only CSV = the list is cleared
(``no_match``); data rows = a ``hit``. An ``{"error": ...}`` result means the screen did NOT run —
we SKIP it (fail-closed: never record a fabricated ``no_match`` for a screen that errored). The row
shape (list_type, matched_entry_id, match_score, screened_against_version) mirrors
``persist_batch.write_screening_checks_batch`` field-for-field, and the headless path reconstructs its own
screens through this same extractor, so a live-onboarded customer's rows are indistinguishable from a
batch-reviewed one's.

Pure and offline — no Spark, no I/O; unit-tested against the real ToolMessage/CSV shapes.
"""
from __future__ import annotations

import csv
import io
import json
import logging
from typing import Any

# The column every screening function returns, imported from the module that DEFINES those functions
# and asserts it — so this reader and the DDL cannot drift apart. Its presence in a CSV header is what
# distinguishes an EMPTY result set from a body that is not a result at all.
from kyc.functions.screening import MATCH_ID_COLUMN
from agent_framework.schema import PREFIXES, is_single

logger = logging.getLogger(__name__)

# short tool name → screening_checks.list_type (matches the batch's list_type vocabulary exactly:
# check_fraud writes 'watchlist' — it reads silver.watchlists — and news_search writes 'adverse_media').
_TOOL_TO_LIST_TYPE = {
    "sanctions_check": "sanctions",
    "pep_screening": "pep",
    "enhanced_pep_screening": "pep",
    "check_fraud": "watchlist",
    "news_search": "adverse_media",
    "check_sanctioned_country": "country",
}



def _short_tool_name(raw: str) -> str:
    """Logical tool name from a UC toolkit name (``cat__schema__sanctions_check`` / ``a.b.fn``).

    The KYC screening functions live in the logical ``gold`` schema. In single mode that schema is
    folded into the demo schema as the ``gold_`` table-name prefix, so the physical function — and
    hence the ToolMessage name — reads ``gold_sanctions_check``. Strip that prefix so the name maps
    to its ``_TOOL_TO_LIST_TYPE`` key. In multi mode there is no prefix and this is a no-op.
    """
    if not raw:
        return ""
    if "__" in raw:
        short = raw.rsplit("__", 1)[-1]
    elif "." in raw:
        short = raw.rsplit(".", 1)[-1]
    else:
        short = raw
    gold_prefix = PREFIXES["gold"]
    if is_single() and short.startswith(gold_prefix):
        short = short[len(gold_prefix):]
    return short


def _msg_attr(m: Any, name: str, default=None):
    if isinstance(m, dict):
        return m.get(name, default)
    return getattr(m, name, default)


def _is_tool_message(m: Any) -> bool:
    return _msg_attr(m, "type", None) == "tool" or m.__class__.__name__ == "ToolMessage"


def _parse_csv_rows(value: str) -> list[dict[str, str]] | None:
    """Rows from a UC CSV result, or ``None`` when the body is not a readable answer from a screen.

    Zero rows means "screened, nothing found" ONLY when the body genuinely is this screen's result set with
    nothing in it. Any other text ALSO parses to zero rows — an error string, a truncated response, a
    proxy's HTML — and reading those as nothing-found records the screen as CLEAR on the strength of being
    unreadable: a designated person cleared because the screening service was down.

    So the header has to carry the column every screen returns. A body without it is not an answer from a
    screen, whatever it parses to, and ``None`` tells the caller to record nothing (fail-closed) — which the
    gate then sees as a screen never established rather than as a clean one.
    """
    if not value or not value.strip():
        return None
    reader = csv.DictReader(io.StringIO(value))
    if MATCH_ID_COLUMN not in {(h or "").strip() for h in (reader.fieldnames or [])}:
        return None
    return [dict(r) for r in reader]


def _screen_from_tool(list_type: str, rows: list[dict[str, str]]) -> dict | None:
    """Build one ``screening_checks`` row-dict from a tool's parsed CSV rows, or None to skip.

    A row is a MATCH when it names a matched entry. Emptiness alone does not decide it: the sanctions screen
    reports one row with ``matched_entry_id`` NULL when it found nothing, so that a clean result can still
    say which list editions it was screened against — a clean screen is the claim "we looked and this person
    is not designated", and that is only auditable if the record says what was looked at. Keying on the
    matched entry rather than on the row count means the reader agrees with the data whichever shape a
    function returns.

    For sanctions the match_score carries the exact-active reject signal (1.0 exact+active, else 0.5) and
    screened_against_version pins the matched entry's list_version on a hit (Rule 6), or the editions in
    force on a clean screen. For the other lists matched_entry_id already pins the exact version row.
    """
    matches = [r for r in rows if (r.get(MATCH_ID_COLUMN) or "").strip()]

    if not matches:
        # Clean. Where the function reported the editions it screened, keep them: this is the only record of
        # WHAT a clean result was checked against, and without it nobody can tell a screen against a current
        # list from one against a stale edition afterwards.
        versions = next((str(r.get("screened_versions")).strip() for r in rows
                         if (r.get("screened_versions") or "").strip()), None)
        return {"list_type": list_type, "match_status": "no_match",
                "matched_entry_id": None, "match_score": None,
                "screened_against_version": versions}

    if list_type == "sanctions":
        # exact_active over all hits = "any confirmed live match"; pin THAT entry's id + list_version
        # so both the matched entry and the screened version correspond to the reject reason (Rule 6).
        exact = next((r for r in matches if str(r.get("exact_active", "")).strip().lower() == "true"), None)
        chosen = exact or matches[0]
        return {"list_type": "sanctions", "match_status": "hit",
                "matched_entry_id": chosen.get("matched_entry_id") or None,
                "match_score": 1.0 if exact else 0.5,
                "screened_against_version": chosen.get("list_version") or None}

    # pep / watchlist / adverse_media / country: matched_entry_id already pins the exact version row.
    #
    # The STRONGEST match is the one recorded, and its score travels with it where the function reports one
    # (the PEP screen scores every entry — KYC-020). A screen reporting several entries has found one subject
    # at several confidences, so keeping the weakest would understate the finding; dropping the score
    # entirely would make a confirmed exposure and a one-letter near-miss identical in the record, and that
    # difference is exactly what a reviewer acts on.
    def _score(row: dict) -> float:
        try:
            return float(row.get("match_score"))
        except (TypeError, ValueError):
            return 0.0

    scored = [r for r in matches if r.get("match_score") is not None]
    best = max(scored, key=_score) if scored else matches[0]
    try:
        score = None if best.get("match_score") is None else float(best["match_score"])
    except (TypeError, ValueError):
        score = None
    return {"list_type": list_type, "match_status": "hit",
            "matched_entry_id": best.get("matched_entry_id") or None,
            "match_score": score, "screened_against_version": None}


def extract_screens(messages: list[Any]) -> list[dict]:
    """Reconstruct the onboarding screens the agent ran, one dict per list_type.

    Skips a screen whose tool errored or returned an unreadable body (fail-closed — never a fabricated
    ``no_match``) and any non-screening tool.

    Dedup keeps the WORST result per list_type, not the last. A screen that found something and a later
    screen that found nothing are not two attempts at one question: something WAS found, and only a human
    may decide it does not apply. Last-wins would let a confirmed designation be erased by any subsequent
    call — re-running the check on a corrected spelling, or on a director's name after the company's — and
    the erasure leaves no trace, because the hit simply is not in the output. A reviewer keeps the finding
    and the case keeps its escalation; that is what the review is for.

    Returns a list of ``{list_type, match_status, matched_entry_id, match_score,
    screened_against_version}`` ready for :func:`persist_live_decision`'s ``screens`` argument.
    """
    by_list: dict[str, dict] = {}
    for m in messages:
        if not _is_tool_message(m):
            continue
        short = _short_tool_name(_msg_attr(m, "name", "") or "")
        list_type = _TOOL_TO_LIST_TYPE.get(short)
        if not list_type:
            continue  # a non-screening tool (score_risk, compliance_check, ownership, doc-parse)
        content = _msg_attr(m, "content", "")
        if not isinstance(content, str) or not content.strip():
            continue
        try:
            payload = json.loads(content)
        except (json.JSONDecodeError, ValueError):
            logger.warning("extract_screens: %s result was not JSON — skipping (not recorded)", short)
            continue
        if not isinstance(payload, dict) or payload.get("error"):
            # the screen didn't run cleanly → do NOT record a no_match for it (fail-closed).
            logger.warning("extract_screens: %s errored/invalid — skipping (fail-closed): %s",
                           short, (payload.get("error") if isinstance(payload, dict) else payload))
            continue
        # A result this reader cannot read tells us nothing about what the screen found. Parsing it anyway
        # yields zero rows, and zero rows means no_match — which records the screen as CLEAR on the
        # strength of not having been able to read it. Both an unrecognised envelope and a CSV envelope
        # with no body are therefore skipped as unread, like the error and non-JSON cases above. Only a
        # readable body may produce a clean screen: that is what distinguishes "screened, nothing found"
        # from "we could not tell".
        if payload.get("format") != "CSV" or not str(payload.get("value") or "").strip():
            logger.warning("extract_screens: %s returned no readable result (format=%r, body=%s) — "
                           "skipping (fail-closed; NOT recorded as no_match)", short,
                           payload.get("format"), "empty" if payload.get("format") == "CSV" else "n/a")
            continue
        rows = _parse_csv_rows(payload["value"])
        if rows is None:
            logger.warning("extract_screens: %s returned a body that is not a screening result — skipping "
                           "(fail-closed; NOT recorded as no_match)", short)
            continue
        row = _screen_from_tool(list_type, rows)
        if row is not None:
            by_list[list_type] = _worse_screen(by_list.get(list_type), row)
    return list(by_list.values())


def _worse_screen(existing: dict | None, incoming: dict) -> dict:
    """The more adverse of two results for the same list — a finding is never undone by a later clean run."""
    if existing is None:
        return incoming
    if existing["match_status"] == "hit" and incoming["match_status"] != "hit":
        return existing
    if incoming["match_status"] == "hit" and existing["match_status"] != "hit":
        return incoming
    # both hits: keep the higher score, so a confirmed live designation outranks an alias/near miss.
    return max((existing, incoming), key=lambda r: (r.get("match_score") or 0))


def extract_risk_tier(messages: list[Any]) -> str | None:
    """The risk tier the agent READ, from its own ``score_risk`` call.

    The Risk Engine's stored champion profile was scored before this review ran, so it cannot know what the
    agent's screens found — reading it would depth-label a freshly discovered sanctions hit against a
    stale-clean tier. The agent scores with the facts IT established, and that is the tier the CDD depth
    must follow.

    Returns None when the tool never ran or came back ``unknown`` — fail-closed: the gate treats an absent
    tier as needing the deepest diligence, never the lightest.
    """
    for m in reversed(messages):
        if not _is_tool_message(m):
            continue
        if not _short_tool_name(_msg_attr(m, "name", "") or "").endswith("score_risk"):
            continue
        try:
            result = json.loads(str(_msg_attr(m, "content", "") or ""))
        except (json.JSONDecodeError, ValueError):
            return None
        if not isinstance(result, dict):
            return None
        band = result.get("risk_band")
        return band if band in ("low", "medium", "substantial", "high") else None
    return None
