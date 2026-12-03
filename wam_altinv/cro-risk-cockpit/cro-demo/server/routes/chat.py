"""
Chat endpoint — powered by Databricks Genie AI/BI for data queries,
with Llama 3.3 70B for natural language response generation.

Flow:
  1. Send user question to Genie (natural language → SQL → Delta results)
  2. Format Genie's data output with Llama for readable response
  3. Fall back to Llama-only with mock context if Genie is unavailable
"""
import os
import json
import time
import requests as _req
from typing import List, AsyncGenerator
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import server.db as _db
from server import mock_store
from server import chat_store
from server import genie_router as _gr

router = APIRouter()



def _user_email(request: Request) -> str:
    """Resolve the authenticated user's email from the Databricks Apps proxy headers."""
    return (
        request.headers.get("x-forwarded-email")
        or request.headers.get("x-forwarded-preferred-username")
        or "anonymous@databricks.com"
    )


def _persist(conv_id: str, user: str, fund_id: str,
             role: str, content: str,
             sql_used: str = "", source: str = "", is_error: bool = False) -> None:
    """Best-effort persist; never fail the request on a logging hiccup."""
    if not conv_id:
        return
    try:
        chat_store.ensure_conversation(conv_id, user, fund_id)
        chat_store.save_message(
            conv_id=conv_id, user_email=user, fund_id=fund_id,
            role=role, content=content,
            sql_used=sql_used or None, source=source or None,
            is_error=is_error,
        )
    except Exception as e:
        print(f"[chat] persist failed (ignored): {e}")

GENIE_SPACE_ID = "01f138c1028b17b2bd4291fab85f7580"
MODEL          = "databricks-meta-llama-3-3-70b-instruct"
MAX_TOKENS     = 1024
TEMPERATURE    = 0.3

# Latency optimisations:
#   - SKIP_LLM_MAX_ROWS — when Genie returns ≤ N rows of clean data, render the
#     table directly with a one-line lead-in instead of spending another 1–2s
#     on Llama formatting.
#   - RESPONSE_CACHE — (question, fund_id, space) → cached reply for 15 min.
#     Cuts subsequent identical asks to a near-instant return.
SKIP_LLM_MAX_ROWS  = 20
RESPONSE_CACHE_TTL = 15 * 60   # seconds
RESPONSE_CACHE_MAX = 256
_RESPONSE_CACHE: dict[str, dict] = {}


def _cache_key(message: str, fund_id: str, space_name: str) -> str:
    norm = " ".join(message.lower().split())[:300]
    return f"{space_name}|{fund_id}|{norm}"


def _cache_get(key: str) -> dict | None:
    entry = _RESPONSE_CACHE.get(key)
    if not entry:
        return None
    if time.time() - entry["ts"] > RESPONSE_CACHE_TTL:
        _RESPONSE_CACHE.pop(key, None)
        return None
    return entry["payload"]


def _cache_put(key: str, payload: dict) -> None:
    if len(_RESPONSE_CACHE) >= RESPONSE_CACHE_MAX:
        for k in list(_RESPONSE_CACHE)[: RESPONSE_CACHE_MAX // 8]:
            _RESPONSE_CACHE.pop(k, None)
    _RESPONSE_CACHE[key] = {"ts": time.time(), "payload": payload}


def _format_clean_table_reply(message: str, rows: list, sql: str) -> str:
    """Direct markdown rendering — used when Genie returns a small clean table
    and we want to skip the Llama formatting round-trip."""
    if not rows:
        return f"I ran the query but it returned no rows. SQL:\n```sql\n{sql}\n```"
    cols = list(rows[0].keys())
    lines = [
        f"Here are the results for *{message}*:",
        "",
        "| " + " | ".join(cols) + " |",
        "| " + " | ".join("---" for _ in cols) + " |",
    ]
    for r in rows[:SKIP_LLM_MAX_ROWS]:
        cells = []
        for c in cols:
            v = r.get(c)
            if v is None:
                cells.append("—")
            elif isinstance(v, float):
                cells.append(f"{v:,.2f}")
            elif isinstance(v, int):
                cells.append(f"{v:,}")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _is_clean_table(rows: list) -> bool:
    """Decide whether to bypass Llama formatting. Heuristics:
       - ≤ SKIP_LLM_MAX_ROWS rows
       - At least 1 row
       - Every row has the same key set (uniform shape)
       - At most ~6 columns (otherwise prose summary is more readable)
    """
    if not rows or len(rows) > SKIP_LLM_MAX_ROWS:
        return False
    cols = set(rows[0].keys())
    if len(cols) > 6:
        return False
    return all(set(r.keys()) == cols for r in rows)


class ChatMessage(BaseModel):
    role:    str
    content: str


class ChatRequest(BaseModel):
    message:   str
    fund_id:   str = "GLOBAL_ALPHA"
    history:   List[ChatMessage] = []
    conv_id:   str = ""  # optional: existing Genie conversation to continue


def _get_host_and_token(request: Request) -> tuple[str, str]:
    """Return (host_url, bearer_token) for LLM serving calls.

    Uses the signed-in user's x-forwarded-access-token when available; falls
    back to PAT/M2M for local dev. The user OAuth scope includes
    serving:invoke, so Llama serving calls succeed with this token.
    """
    token = request.headers.get("x-forwarded-access-token", "")
    if not token:
        token = os.environ.get("DATABRICKS_TOKEN", "")
    if not token:
        token = _db._get_token()  # M2M / CLI fallback
    host = os.environ.get("DATABRICKS_HOST", "fevm-serverless-stable-suresh.cloud.databricks.com")
    if not host.startswith("http"):
        host = f"https://{host}"
    return host.rstrip("/"), token


def _genie_host_and_token() -> tuple[str, str]:
    """Return (host, bearer_token) for Genie API calls.

    The Genie space API (/api/2.0/genie/spaces/...) is NOT in the default
    Databricks Apps user OAuth scope, so user-token calls return 403. Use
    the app's service principal token (M2M) — the SP has full Genie access.
    User identity for audit is captured separately via _user_email(request)
    and persisted to Lakebase, so we don't lose the trail.
    """
    token = _db._get_token()  # SP / M2M token
    if not token:
        token = os.environ.get("DATABRICKS_TOKEN", "")
    host = os.environ.get("DATABRICKS_HOST", "fevm-serverless-stable-suresh.cloud.databricks.com")
    if not host.startswith("http"):
        host = f"https://{host}"
    return host.rstrip("/"), token


def _genie_ask(host: str, token: str, question: str, space_id: str, conv_id: str = "") -> dict:
    """
    Send a question to Genie and poll until result is ready.
    Returns dict with keys: conv_id, msg_id, sql, result_rows, result_text, error
    """
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    space   = space_id

    # Start or continue conversation
    if conv_id:
        url  = f"{host}/api/2.0/genie/spaces/{space}/conversations/{conv_id}/messages"
        body = {"content": question}
    else:
        url  = f"{host}/api/2.0/genie/spaces/{space}/start-conversation"
        body = {"content": question}

    try:
        r = _req.post(url, headers=headers, json=body, timeout=30)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        return {"error": str(e), "conv_id": conv_id}

    new_conv_id = data.get("conversation_id", conv_id)
    msg_id      = data.get("message_id", "")

    if not msg_id:
        return {"error": "No message_id returned", "conv_id": new_conv_id}

    # Poll for completion
    poll_url = f"{host}/api/2.0/genie/spaces/{space}/conversations/{new_conv_id}/messages/{msg_id}"
    for _ in range(30):  # up to 90 seconds
        try:
            pr = _req.get(poll_url, headers=headers, timeout=15)
            pr.raise_for_status()
            pd = pr.json()
        except Exception:
            break

        status = pd.get("status", "")
        if status in ("COMPLETED", "FAILED", "CANCELLED"):
            if status != "COMPLETED":
                return {"error": f"Genie status: {status}", "conv_id": new_conv_id}

            # Extract SQL and result text from attachments
            attachments = pd.get("attachments", [])
            sql_query   = ""
            result_rows = []
            result_text = ""

            for att in attachments:
                if "query" in att:
                    sql_query  = att["query"].get("query", "")
                    stmt_id    = att["query"].get("statement_id", "")
                    if stmt_id:
                        result_rows = _fetch_stmt_result(host, token, stmt_id)
                if "text" in att:
                    result_text = att["text"].get("content", "")

            return {
                "conv_id":     new_conv_id,
                "msg_id":      msg_id,
                "sql":         sql_query,
                "result_rows": result_rows,
                "result_text": result_text,
                "error":       None,
            }

        time.sleep(3)

    return {"error": "Genie timed out", "conv_id": new_conv_id}


def _fetch_stmt_result(host: str, token: str, stmt_id: str) -> list:
    """Fetch up to 50 result rows from a Genie statement."""
    try:
        headers = {"Authorization": f"Bearer {token}"}
        r = _req.get(f"{host}/api/2.0/sql/statements/{stmt_id}", headers=headers, timeout=20)
        r.raise_for_status()
        d = r.json()
        if d.get("status", {}).get("state") != "SUCCEEDED":
            return []
        cols = [c["name"] for c in d.get("manifest", {}).get("schema", {}).get("columns", [])]
        rows = d.get("result", {}).get("data_array", []) or []
        return [dict(zip(cols, row)) for row in rows[:50]]
    except Exception:
        return []


def _format_result_table(rows: list, max_rows: int = 20) -> str:
    """Convert a list of dicts to a markdown table string for the LLM."""
    if not rows:
        return "(no rows)"
    cols = list(rows[0].keys())
    header = " | ".join(cols)
    sep    = " | ".join(["---"] * len(cols))
    lines  = [header, sep]
    for row in rows[:max_rows]:
        lines.append(" | ".join(str(row.get(c, "")) for c in cols))
    if len(rows) > max_rows:
        lines.append(f"... ({len(rows) - max_rows} more rows)")
    return "\n".join(lines)


def _llm_respond(host: str, token: str, question: str,
                 data_context: str, history: list) -> str:
    """Call Llama 3.3 to generate a natural language answer."""
    system = (
        "You are a quantitative risk analyst assistant for the Global Risk Cockpit. "
        "The user has asked a question about their portfolio. "
        "You have been given the following data retrieved directly from Delta Lake:\n\n"
        f"{data_context}\n\n"
        "STRICT RULES — never violate these:\n"
        "1. ONLY quote numbers that appear verbatim in the data above. NEVER estimate, "
        "approximate, or infer percentages. If a percentage isn't in the data, do not "
        "invent one. Do not say 'approximately', 'around', or 'roughly' next to a number.\n"
        "2. If the data is a table of rows, render it as a Markdown table with the "
        "columns the user asked for. Lead with a one-sentence summary, then the table.\n"
        "3. If the data does NOT contain what the user asked for (e.g. they asked for "
        "VaR by sector but you got top positions), say so explicitly: \"I have <what "
        "you got> but not <what was asked>. Try asking 'GROUP BY <dim>' or rephrasing\". "
        "Do not fill the gap with narrative estimates.\n"
        "4. Round currency to whole dollars. Use $ prefix and thousands separators "
        "($1,250,400 not $1250400).\n"
        "5. Be direct. No filler like 'I'd be happy to help' or 'Based on the data'."
    )

    messages = [{"role": "system", "content": system}]
    for h in history[-6:]:
        messages.append({"role": h.role, "content": h.content})
    messages.append({"role": "user", "content": question})

    try:
        r = _req.post(
            f"{host}/serving-endpoints/{MODEL}/invocations",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={"messages": messages, "max_tokens": MAX_TOKENS, "temperature": TEMPERATURE},
            timeout=60,
        )
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    except Exception as e:
        return f"(LLM unavailable: {e})"


def _llm_respond_stream(host: str, token: str, question: str,
                        data_context: str, history: list):
    """Streaming variant of _llm_respond — yields content chunks as the model
    emits them. The Databricks serving endpoint supports SSE streaming via the
    `stream=true` flag; chunks come back as `data: {...}` lines in the SSE
    format. Yields raw text chunks; falls back to a single chunk on error so
    callers don't need a separate non-streaming path."""
    system = (
        "You are a quantitative risk analyst assistant for the Global Risk Cockpit. "
        "The user has asked a question about their portfolio. "
        "You have been given the following data retrieved directly from Delta Lake:\n\n"
        f"{data_context}\n\n"
        "STRICT RULES — never violate these:\n"
        "1. ONLY quote numbers that appear verbatim in the data above. NEVER estimate, "
        "approximate, or infer percentages. If a percentage isn't in the data, do not "
        "invent one. Do not say 'approximately', 'around', or 'roughly' next to a number.\n"
        "2. If the data is a table of rows, render it as a Markdown table with the "
        "columns the user asked for. Lead with a one-sentence summary, then the table.\n"
        "3. If the data does NOT contain what the user asked for, say so explicitly.\n"
        "4. Round currency to whole dollars. Use $ prefix and thousands separators.\n"
        "5. Be direct. No filler like 'I'd be happy to help' or 'Based on the data'."
    )

    messages = [{"role": "system", "content": system}]
    for h in history[-6:]:
        messages.append({"role": h.role, "content": h.content})
    messages.append({"role": "user", "content": question})

    try:
        r = _req.post(
            f"{host}/serving-endpoints/{MODEL}/invocations",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={"messages": messages, "max_tokens": MAX_TOKENS,
                  "temperature": TEMPERATURE, "stream": True},
            timeout=60,
            stream=True,
        )
        r.raise_for_status()
        for raw_line in r.iter_lines(decode_unicode=True):
            if not raw_line:
                continue
            if raw_line.startswith("data:"):
                raw_line = raw_line[5:].strip()
            if raw_line == "[DONE]":
                break
            try:
                obj = json.loads(raw_line)
            except json.JSONDecodeError:
                continue
            for ch in obj.get("choices", []):
                delta = (ch.get("delta") or {}).get("content")
                if delta:
                    yield delta
    except Exception as e:
        yield f"(LLM unavailable: {e})"


def _mock_context(fund_id: str) -> str:
    """Build portfolio context from mock store as fallback."""
    s   = (mock_store.get_portfolio_summary(fund_id) or [{}])[0]
    var = mock_store.get_var(fund_id)
    lines = [
        f"Fund: {fund_id}  NAV: ${s.get('total_nav', 0):,.0f}",
        f"Daily P&L: ${s.get('daily_pnl', 0):,.0f}  VaR 95%: ${var.get('var_95_1d', 0):,.0f}",
        f"Sharpe: {s.get('sharpe_ratio', 0):.2f}  Max DD: {s.get('max_drawdown', 0):.2f}%",
    ]
    for p in mock_store.get_positions(fund_id, None, None, "market_value", "desc")[:5]:
        lines.append(f"  {p['ticker']}: ${p['market_value']:,.0f} ({p['weight_pct']:.1f}%)")
    return "\n".join(lines)


def _nd(event: dict) -> bytes:
    """Encode an NDJSON event."""
    return (json.dumps(event, default=str) + "\n").encode("utf-8")


@router.post("/api/chat")
async def chat(req: ChatRequest, request: Request):
    """Streaming NDJSON response.

    Stream protocol:
      line 1+:  {"type":"meta",  conv_id, sql, source, routing, cache_hit?}
      line 2+:  {"type":"delta", "content": "<chunk>"}   (one or many)
      last:     {"type":"done"}
      on err:   {"type":"error", "message": "..."}

    Non-LLM paths (cache hit, genie-direct) emit the entire reply in a single
    delta. The Llama-formatted path streams tokens as they arrive.
    """
    return StreamingResponse(
        _chat_stream(req, request),
        media_type="application/x-ndjson",
    )


async def _chat_stream(req: ChatRequest, request: Request) -> AsyncGenerator[bytes, None]:
    host, token = _get_host_and_token(request)
    user = _user_email(request)

    if not token:
        yield _nd({"type": "meta", "conv_id": "", "sql": "", "source": "no-token",
                   "routing": None, "error": True})
        yield _nd({"type": "delta", "content": "Chat unavailable — no workspace token found."})
        yield _nd({"type": "done"})
        return

    # Response cache check — same question + same fund + (eventually) same
    # routed space → return the prior reply instantly.
    # We don't know the routed space yet at this point, so the cache key is
    # built after routing below. The cache LOOKUP happens after routing.

    # ── Send straight to Genie ───────────────────────────────────────────────
    # All metric/dimension routing now lives in the Genie space's
    # `text_instructions` (canonical source: docs/genie-space-instructions.md).
    # The route just supplies a minimal default-fund hint so Genie knows
    # which fund to filter to when the question is single-fund and unambiguous.
    genie_question = (
        f"User is currently viewing fund_id='{req.fund_id}'. "
        f"Default to that fund unless the question explicitly compares funds "
        f"or names another fund.\n\n"
        f"Question: {req.message}"
    )

    # Genie API requires SP/M2M auth (user OAuth scope returns 403). Llama
    # serving stays on the user token via _get_host_and_token above.
    g_host, g_token = _genie_host_and_token()
    # Filter out synthetic conv_ids from earlier fallback turns (prefixed
    # 'llm-' or 'agg-'). Those aren't real Genie conversations, so passing
    # them back triggers a 403 on /conversations/{id}/messages.
    safe_conv_id = req.conv_id if not (req.conv_id.startswith("llm-") or req.conv_id.startswith("agg-")) else ""

    # Multi-Genie routing: route on EVERY turn. If the user switches topic
    # to a different domain, we drop the old conv_id and start a fresh Genie
    # conversation in the new space — preferring correct routing over the
    # marginal benefit of multi-turn continuity.
    #
    # Previous design pinned conversations permanently, which produced a
    # confident misroute: ask an IRRBB question (→ Liquidity) then a CS01
    # question in the same conversation, the pin kept it in Liquidity and
    # Genie correctly answered "no CS01 data".
    pinned = _gr.conversation_space(safe_conv_id)
    choice = _gr.pick_space(req.message, host, token)
    switched_space = bool(pinned and pinned != choice.name)
    if switched_space:
        # New topic → drop the old conv_id so Genie doesn't 403 on /messages
        # in a space that doesn't own this conversation.
        print(f"[chat] topic switch: {pinned} → {choice.name}; starting fresh conversation")
        safe_conv_id = ""
    print(f"[chat] router → {choice.name} (conf={choice.confidence:.2f}, "
          f"fallback={choice.fell_back}, reason='{choice.reason}', "
          f"switched={switched_space})")

    routing_dict = {
        "space":      choice.name,
        "label":      _gr.SPACE_LABELS.get(choice.name, choice.name),
        "confidence": choice.confidence,
        "reason":     choice.reason,
        "fell_back":  choice.fell_back,
        "switched":   switched_space,
        "prev_space": pinned if switched_space else None,
    }

    # ── Response cache (after routing — keyed on space + fund + message) ────
    ck = _cache_key(req.message, req.fund_id, choice.name)
    cached_payload = _cache_get(ck)
    if cached_payload is not None:
        print(f"[chat] response cache HIT for key {ck[:80]}")
        yield _nd({"type": "meta",
                   "conv_id":   cached_payload.get("conv_id", ""),
                   "sql":       cached_payload.get("sql", ""),
                   "source":    f"{cached_payload.get('source','?')}-cached",
                   "routing":   routing_dict,
                   "cache_hit": True,
                   "error":     False})
        yield _nd({"type": "delta", "content": cached_payload.get("reply", "")})
        yield _nd({"type": "done"})
        return

    genie = _genie_ask(g_host, g_token, genie_question, choice.space_id, safe_conv_id)
    new_conv_id = genie.get("conv_id", "")
    if new_conv_id:
        _gr.remember_conversation(new_conv_id, choice.name)

    # Diagnostic logging — surface what Genie returned so we can trace failures
    # without hitting the silent llm-fallback path.
    print(f"[chat] Genie response keys: {list(genie.keys())}")
    if genie.get("error"):
        print(f"[chat] Genie error: {genie.get('error')}")
    else:
        print(f"[chat] Genie OK: rows={len(genie.get('result_rows', []) or [])} "
              f"sql_len={len(genie.get('sql', '') or '')}")

    if not genie.get("error"):
        # Genie returned data — decide whether to skip Llama formatting.
        result_rows = genie.get("result_rows", [])
        result_text = genie.get("result_text", "")
        sql_used    = genie.get("sql", "")

        is_clean = _is_clean_table(result_rows)
        source   = "genie-direct" if is_clean else "genie+llm"

        # Emit meta first so the UI can show routing + SQL immediately.
        yield _nd({"type": "meta", "conv_id": new_conv_id, "sql": sql_used,
                   "source": source, "routing": routing_dict, "error": False})

        if is_clean:
            # Fast path — single delta with the rendered markdown table.
            reply = _format_clean_table_reply(req.message, result_rows, sql_used)
            yield _nd({"type": "delta", "content": reply})
        else:
            if result_rows:
                data_context = (
                    f"Question: {req.message}\n"
                    f"SQL executed: {sql_used}\n\n"
                    f"Results:\n{_format_result_table(result_rows)}"
                )
            elif result_text:
                data_context = f"Question: {req.message}\nGenie response: {result_text}"
            else:
                data_context = f"Question: {req.message}\nSQL executed: {sql_used}\n(returned no rows)"
            # Stream Llama's response token-by-token.
            buf = []
            for chunk in _llm_respond_stream(host, token, req.message, data_context, req.history):
                buf.append(chunk)
                yield _nd({"type": "delta", "content": chunk})
            reply = "".join(buf)

        # Persist + cache the assembled reply.
        _persist(new_conv_id, user, req.fund_id, "user", req.message)
        _persist(new_conv_id, user, req.fund_id, "assistant", reply,
                 sql_used=sql_used, source=source)
        _cache_put(ck, {
            "reply":   reply,
            "conv_id": new_conv_id,
            "sql":     sql_used,
            "source":  source,
        })
        yield _nd({"type": "done"})
        return

    # ── Fallback: Llama with portfolio context ───────────────────────────────
    # Diagnostic: surface why Genie errored so we can debug without log access.
    _genie_err = genie.get("error", "unknown")
    print(f"[chat] Genie errored → falling back to positions context. Error: {_genie_err}")
    # Detect comparison/multi-fund intent — if so, load context for ALL funds.
    msg_lc = req.message.lower()
    multi_fund = any(kw in msg_lc for kw in (
        "compare", " vs ", " versus ", "both ", "across", "all funds",
        "each fund", "every fund", "between", "which fund",
    ))

    if not _db.IS_MOCK:
        try:
            if multi_fund:
                # Load metrics + top positions for every fund
                all_funds = _db.sql("SELECT * FROM fund_metrics ORDER BY fund_id")
                fund_lines = []
                for fm in all_funds:
                    fid = fm["fund_id"]
                    pos = _db.sql(
                        "SELECT ticker, asset_class, market_value, daily_pnl, weight_pct "
                        "FROM positions WHERE fund_id = :f ORDER BY market_value DESC LIMIT 5",
                        {"f": fid}
                    )
                    fund_lines.append(
                        f"\nFUND: {fid} ({fm.get('fund_name','')})  "
                        f"NAV: ${float(fm.get('nav',0)):,.0f}  "
                        f"Daily P&L: ${float(fm.get('daily_pnl',0)):,.0f}  "
                        f"Sharpe: {fm.get('sharpe_ratio')}  VaR95: ${float(fm.get('var_95',0)):,.0f}\n"
                        + "  Top 5 positions:\n"
                        + "\n".join(
                            f"    {p['ticker']} ({p['asset_class']}): ${float(p['market_value']):,.0f}"
                            for p in pos
                        )
                    )
                ctx = "Multi-fund context (user is comparing/asking across funds):\n" + "\n".join(fund_lines)
                positions = []  # not used in this branch
            else:
                positions = _db.sql(
                    "SELECT ticker, asset_class, market_value, daily_pnl, weight_pct "
                    "FROM positions WHERE fund_id = :f ORDER BY market_value DESC LIMIT 10",
                    {"f": req.fund_id}
                )
                fund_m = _db.sql("SELECT * FROM fund_metrics WHERE fund_id = :f", {"f": req.fund_id})
                f = fund_m[0] if fund_m else {}
                ctx = (
                    f"Fund: {req.fund_id}  NAV: ${f.get('nav', 0):,.0f}  "
                    f"Daily P&L: ${f.get('daily_pnl', 0):,.0f}\n"
                    "Top 10 positions:\n" +
                    "\n".join(
                        f"  {p['ticker']} ({p['asset_class']}): ${float(p['market_value']):,.0f}"
                        for p in positions
                    )
                )
        except Exception:
            ctx = _mock_context(req.fund_id)
    else:
        ctx = _mock_context(req.fund_id)

    # LLM fallback path — stream and synthesize a conv_id for persistence.
    fallback_conv_id = req.conv_id or f"llm-{int(time.time()*1000)}-{user.split('@')[0]}"
    yield _nd({"type": "meta", "conv_id": fallback_conv_id, "sql": "",
               "source": "llm-fallback", "routing": routing_dict, "error": False,
               "genie_error": str(_genie_err)[:300]})
    buf = []
    for chunk in _llm_respond_stream(host, token, req.message, ctx, req.history):
        buf.append(chunk)
        yield _nd({"type": "delta", "content": chunk})
    reply = "".join(buf)
    _persist(fallback_conv_id, user, req.fund_id, "user", req.message)
    _persist(fallback_conv_id, user, req.fund_id, "assistant", reply, source="llm-fallback")
    yield _nd({"type": "done"})


# ── Chat history endpoints ───────────────────────────────────────────────────

@router.get("/api/chat/conversations")
async def list_conversations(request: Request):
    """Return the user's recent conversations (newest first)."""
    user = _user_email(request)
    try:
        return {"conversations": chat_store.list_conversations(user, limit=30)}
    except Exception as e:
        print(f"[chat] list_conversations failed: {e}")
        return {"conversations": [], "error": str(e)}


@router.get("/api/chat/history")
async def chat_history(request: Request, conv_id: str = ""):
    """Return all messages for a conversation. If conv_id is empty, returns the latest convo."""
    user = _user_email(request)
    try:
        if not conv_id:
            latest = chat_store.latest_conversation(user)
            if not latest:
                return {"conv_id": "", "messages": []}
            conv_id = latest["conv_id"]
        msgs = chat_store.load_history(user, conv_id, limit=200)
        # Convert TIMESTAMPTZ to iso for JSON
        for m in msgs:
            if m.get("ts"):
                m["ts"] = m["ts"].isoformat()
        return {"conv_id": conv_id, "messages": msgs}
    except Exception as e:
        print(f"[chat] history failed: {e}")
        return {"conv_id": conv_id, "messages": [], "error": str(e)}
