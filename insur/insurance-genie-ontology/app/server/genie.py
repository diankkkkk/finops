"""Genie Conversation API: ask a specific Agent, and run the governed-vs-ungoverned comparison.

The Conversation API is per-Agent, which is what the A/B screen needs. `databricks genie ask` talks to
Genie One and cannot address a named Agent, so it is not usable here.

The A/B comparison always returns the SQL each agent generated, on both sides. That is the point of the
screen: an audience should be able to read the ungoverned agent's query and see for themselves that it
pattern-matched cryptic column names, rather than being told to accept that it did.
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from . import dbx
from .dbx import FQ, api_get, api_post, run_sql

POLL_INTERVAL = 1.0            # a live Genie call takes ~13s; don't add 2s of poll slack on top
MAX_WAIT = 150.0
TERMINAL = {"COMPLETED", "FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED"}

# A Genie round-trip is ~13s of inherent NL->SQL reasoning (the warehouse is warm; that's not the
# cost). For a quick demo we pre-run the canonical A/B at warmup and serve it instantly, with a "Run
# live" path that bypasses this cache. The cache holds the LAST REAL run, timestamped, so showing it
# is honest: it's a genuine prior answer the presenter can re-run on demand, not a mock.
_AB_CACHE: dict[str, dict[str, Any]] = {}
_AB_TTL = 3600.0


async def registry(token: str) -> dict[str, Any]:
    """The Genie Agents backing this demo, read from Delta rather than held in config."""
    res = await run_sql(token, f"""
        SELECT agent_title, agent_kind, space_id, description
        FROM {FQ}.ontology_genie_agents
        ORDER BY agent_kind DESC, agent_title
    """)
    agents = res.rows
    return {
        "agents": agents,
        "governed": [a for a in agents if a.get("agent_kind") == "governed"],
        "raw": next((a for a in agents if a.get("agent_kind") == "raw"), None),
        "control_note":
            "The 'Raw Tables' agent is the control group. It has no instructions, no table or column "
            "descriptions beyond the bare table name, and no metric views — only the deliberately "
            "ungoverned twin schema. It exists so the Maturity Ladder's lower rungs are measurements "
            "rather than assertions.",
        "error": res.error,
    }


def _extract(message: dict) -> dict[str, Any]:
    """Pull prose, SQL and any citation out of a completed Genie message."""
    prose, sql, citations = [], None, []
    for att in (message.get("attachments") or []):
        if txt := (att.get("text") or {}).get("content"):
            prose.append(txt)
        q = att.get("query") or {}
        if q.get("query"):
            sql = q["query"]
        if desc := q.get("description"):
            prose.append(desc)
    if not prose and message.get("content"):
        prose.append(message["content"])

    blob = "\n".join(prose)
    # Only citations that Genie itself returns count. Matching Page names against the prose used to stand in
    # for them, but a Page term such as "loss ratio" appears in ANY answer to a loss-ratio question, the
    # ungoverned agent's wrong one included, so it reported a citation where none existed.
    for att in (message.get("attachments") or []):
        for c in (att.get("citations") or []):
            citations.append({"type": c.get("type"), "title": c.get("title") or c.get("name"),
                              "url": c.get("url")})

    return {
        "prose": blob.strip() or None,
        "sql": sql,
        "citations": citations,
        "status": message.get("status"),
    }


WHAT_TO_LOOK_FOR = [
    "The governed agent should answer on an ULTIMATE basis and say why — General Liability is "
    "long-tail, so case-incurred at twelve months is not yet meaningful.",
    "It states the basis and the reason because that rule is written into its instructions, its curated "
    "example queries (this exact question is one of them) and the mv_loss_ratio metric view, the same rule "
    "the Loss Ratio Page records. The source it cites in the Genie Agent screen is that example query, not "
    "a Page: Page citations are a Genie One feature, and Genie Agents do not return them yet.",
    "The ungoverned agent has no IBNR in its schema at all, so no query it writes can reach "
    "the right number. Read its SQL: it pattern-matches cryptic column names.",
]


def _scrub(payload: dict) -> dict:
    """Drop the old text-matched `page_mentioned` pseudo-citations from a payload cached before they were
    removed, so a warm cache (in memory or in Delta) cannot keep showing them."""
    out = dict(payload)
    if "what_to_look_for" in out:
        out["what_to_look_for"] = WHAT_TO_LOOK_FOR      # cached payloads carry the guidance text of their day
    for side in ("governed", "ungoverned"):
        if isinstance(out.get(side), dict):
            s = dict(out[side])
            s["citations"] = [c for c in (s.get("citations") or []) if c.get("type") != "page_mentioned"]
            out[side] = s
    return out


async def ask(token: str, *, space_id: str, question: str,
              conversation_id: str | None = None) -> dict[str, Any]:
    """Start (or continue) a conversation and poll to completion."""
    if not space_id:
        return {"error": "space_id is required"}

    started = time.monotonic()
    if conversation_id:
        st, r = await api_post(
            token, f"/api/2.0/genie/spaces/{space_id}/conversations/{conversation_id}/messages",
            {"content": question})
    else:
        st, r = await api_post(
            token, f"/api/2.0/genie/spaces/{space_id}/start-conversation", {"content": question})

    if st not in (200, 201):
        return {"error": f"could not start conversation: HTTP {st} {str(r)[:300]}"}

    conv = r.get("conversation_id") or (r.get("conversation") or {}).get("id") or conversation_id
    msg = r.get("message_id") or (r.get("message") or {}).get("id") or r.get("id")
    if not conv or not msg:
        return {"error": f"no conversation/message id in response: {str(r)[:300]}"}

    while time.monotonic() - started < MAX_WAIT:
        st, m = await api_get(
            token, f"/api/2.0/genie/spaces/{space_id}/conversations/{conv}/messages/{msg}")
        if st == 200 and (m or {}).get("status") in TERMINAL:
            out = _extract(m)
            out.update({"conversation_id": conv, "message_id": msg,
                        "elapsed_ms": int((time.monotonic() - started) * 1000)})
            return out
        await asyncio.sleep(POLL_INTERVAL)

    return {"error": f"timed out after {int(MAX_WAIT)}s",
            "conversation_id": conv, "message_id": msg}


async def ab_compare(token: str, *, question: str,
                     cached_only: bool = False, force: bool = False) -> dict[str, Any]:
    """Ask the governed Actuarial agent and the ungoverned control the same question, concurrently.

    Concurrently and not sequentially, because on stage the wait is the whole cost — and because asking
    them in series invites the suspicion that the second answer was influenced by the first.

    Caching for demo speed (see _AB_CACHE):
      - force=False and a fresh cache entry exists  -> return it instantly, flagged cached + ran_at.
      - cached_only=True and nothing cached          -> return {pending} without running (fast mount).
      - otherwise                                    -> run live (~15s) and cache the result.
    """
    hit = _AB_CACHE.get(question)
    fresh = hit and (time.time() - hit["ts"] < _AB_TTL)
    if fresh and not force:
        return {**_scrub(hit["payload"]), "cached": True, "ran_at_seconds": int(time.time() - hit["ts"])}

    # In-memory miss (e.g. the app just cold-started). Fall back to the Delta-persisted baseline so the
    # demo is still instant across restarts, not just within one process lifetime.
    if not force:
        persisted = await _read_persisted_ab(token, question)
        if persisted:
            persisted = _scrub(persisted)
            _AB_CACHE[question] = {"ts": time.time(), "payload": persisted}
            return {**persisted, "cached": True, "cached_from": "delta"}

    if cached_only:
        return {"question": question, "pending": True,
                "note": "Not run yet — press Run live, or it is pre-run at warmup."}

    reg = await registry(token)
    governed = next((a for a in reg.get("governed", []) if "Actuarial" in a["agent_title"]), None)
    raw = reg.get("raw")

    if not governed or not raw:
        return {"error": "agent registry incomplete — has notebook 07 run?",
                "registry": reg}

    g, r = await asyncio.gather(
        ask(token, space_id=governed["space_id"], question=question),
        ask(token, space_id=raw["space_id"], question=question),
    )

    payload = {
        "question": question,
        "governed": {"agent": governed["agent_title"], **g},
        "ungoverned": {"agent": raw["agent_title"], **r},
        "what_to_look_for": WHAT_TO_LOOK_FOR,
    }
    # Cache only a clean run (both sides answered) so a transient failure isn't frozen in.
    if not g.get("error") and not r.get("error"):
        _AB_CACHE[question] = {"ts": time.time(), "payload": payload}
        await _persist_ab(token, question, payload)   # survives app restarts (best-effort; needs write)
    return payload


AB_TABLE = f"{FQ}.ontology_ab_cache"


async def _read_persisted_ab(token: str, question: str) -> dict | None:
    """Read the last persisted A/B for this question from Delta. Returns None if absent/unreadable."""
    res = await run_sql(
        token,
        f"SELECT payload_json FROM {AB_TABLE} WHERE question = :q ORDER BY ran_at DESC LIMIT 1",
        parameters=[{"name": "q", "value": question, "type": "STRING"}],
    )
    if not res.ok or not res.rows:
        return None
    try:
        return json.loads(res.rows[0]["payload_json"])
    except (ValueError, KeyError, TypeError):
        return None


async def _persist_ab(token: str, question: str, payload: dict) -> None:
    """Persist a clean A/B run to Delta so cold starts stay instant. Best-effort — a viewer without
    MODIFY simply won't write, and the in-memory cache still covers the live process."""
    try:
        await run_sql(token, f"CREATE TABLE IF NOT EXISTS {AB_TABLE} "
                             f"(question STRING, payload_json STRING, ran_at TIMESTAMP)")
        await run_sql(token, f"DELETE FROM {AB_TABLE} WHERE question = :q",
                      parameters=[{"name": "q", "value": question, "type": "STRING"}])
        await run_sql(token, f"INSERT INTO {AB_TABLE} VALUES (:q, :p, current_timestamp())",
                      parameters=[{"name": "q", "value": question, "type": "STRING"},
                                  {"name": "p", "value": json.dumps(payload), "type": "STRING"}])
    except Exception:   # noqa: BLE001 — persistence is a nicety, never fail the request on it
        pass
