"""
Genie Conversation API service for the chat UI.
When the app runs in Databricks and forwards the user token (X-Forwarded-Access-Token),
we use that token so Genie runs as the user and inherits their permissions.
Otherwise we use the app's identity (Config() / service principal).

Best practice: never log, print, or persist access_token (see Databricks app auth docs).
"""
from __future__ import annotations

import logging
import os
import threading
from datetime import timedelta
from typing import Any, Optional

_USER_TOKEN_CONFIG_LOCK = threading.Lock()

import config

log = logging.getLogger(__name__)

try:
    from databricks.sdk import WorkspaceClient
    from databricks.sdk.core import Config
    _HAS_SDK = True
except ImportError:
    _HAS_SDK = False


def _get_client(access_token: Optional[str] = None) -> "WorkspaceClient":
    if not _HAS_SDK:
        raise RuntimeError("databricks-sdk is required for Genie chat")
    if access_token and access_token.strip():
        # Run Genie as the user so it uses their permissions (same as in Databricks UI).
        host = os.getenv("DATABRICKS_HOST") or getattr(Config(), "host", None)
        if not host:
            raise RuntimeError("DATABRICKS_HOST must be set when using user token for Genie")
        # SDK rejects "more than one auth method" when both token and OAuth env vars exist.
        # Temporarily unset OAuth vars so Config(host, token) is the only auth (lock avoids races).
        with _USER_TOKEN_CONFIG_LOCK:
            saved = {}
            for key in ("DATABRICKS_CLIENT_ID", "DATABRICKS_CLIENT_SECRET"):
                if key in os.environ:
                    saved[key] = os.environ.pop(key)
            try:
                cfg = Config(host=host, token=access_token.strip())
                client = WorkspaceClient(config=cfg)
            finally:
                os.environ.update(saved)
        return client
    return WorkspaceClient(config=Config())


def _try_get_failed_message_error(
    genie: Any,
    space_id: str,
    conversation_id: Optional[str],
    fallback: str,
) -> Optional[str]:
    """If we have conversation_id (e.g. follow-up failed), list messages and return the failed message's error."""
    if not conversation_id:
        return None
    try:
        listed = genie.list_conversation_messages(space_id=space_id, conversation_id=conversation_id, page_size=5)
        messages = getattr(listed, "messages", None) or []
        for m in reversed(messages):
            status = getattr(getattr(m, "status", None), "value", None) or getattr(m, "status", None)
            if str(status) == "FAILED" or (hasattr(m, "error") and getattr(m, "error", None)):
                err = getattr(m, "error", None)
                if err and str(err).strip():
                    return str(err).strip()
    except Exception:
        pass
    return None


def _attachment_text_to_string(text: Any) -> Optional[str]:
    """Coerce attachment text to a string. Handles str, TextAttachment-like objects, or dict."""
    if text is None:
        return None
    if isinstance(text, str):
        return text.strip() or None
    # Object with .content or .text (e.g. TextAttachment)
    s = getattr(text, "content", None) or getattr(text, "text", None)
    if s is not None and isinstance(s, str):
        return s.strip() or None
    if isinstance(text, dict):
        s = text.get("content") or text.get("text")
        if s is not None and isinstance(s, str):
            return s.strip() or None
    return str(text).strip() or None


def _parse_suggested_questions(msg: Any) -> list[str]:
    """Extract suggested follow-up questions from a GenieMessage, if present."""
    out: list[str] = []
    raw = (
        getattr(msg, "suggested_questions", None)
        or getattr(msg, "suggested_follow_up_questions", None)
        or getattr(msg, "follow_up_questions", None)
    )
    if not raw or not isinstance(raw, (list, tuple)):
        return out
    for item in raw:
        if isinstance(item, str) and item.strip():
            out.append(item.strip())
        elif hasattr(item, "text"):
            s = getattr(item, "text", None)
            if isinstance(s, str) and s.strip():
                out.append(s.strip())
        elif isinstance(item, dict) and (item.get("text") or item.get("question")):
            s = item.get("text") or item.get("question")
            if isinstance(s, str) and s.strip():
                out.append(s.strip())
            elif isinstance(s, (list, tuple)) and s and isinstance(s[0], str) and s[0].strip():
                out.append(str(s[0]).strip())
    return out


def _parse_message(msg: Any) -> dict[str, Any]:
    """Extract reply text, SQL, and query result from a completed GenieMessage."""
    out: dict[str, Any] = {
        "reply_text": "",
        "sql": None,
        "columns": None,
        "rows": None,
        "suggested_questions": [],
    }
    if getattr(msg, "error", None) and str(msg.error).strip():
        out["reply_text"] = f"Error: {msg.error}"
        return out
    out["suggested_questions"] = _parse_suggested_questions(msg)
    # Attachments often hold the AI response (text, query); text can be str or TextAttachment-like
    attachments = getattr(msg, "attachments", None) or []
    for att in attachments:
        if not att:
            continue
        text_raw = getattr(att, "text", None) or (att.get("text") if isinstance(att, dict) else None)
        text_str = _attachment_text_to_string(text_raw)
        query = getattr(att, "query", None) or (att.get("query") if isinstance(att, dict) else None)
        if text_str:
            out["reply_text"] = (
                (out["reply_text"] + "\n" + text_str).strip() if out["reply_text"] else text_str
            )
        if query:
            # SQL may be a string or an object with .sql / .query
            sql_val = (
                getattr(query, "sql", None) or getattr(query, "query", None)
                if not isinstance(query, str)
                else query
            ) or query
            out["sql"] = sql_val if isinstance(sql_val, str) else str(sql_val)
    return out


def ask(
    question: str,
    *,
    space_id: Optional[str] = None,
    conversation_id: Optional[str] = None,
    timeout_seconds: int = 300,
    access_token: Optional[str] = None,
) -> dict[str, Any]:
    """
    Send a question to the Genie space. Start a new conversation or continue an existing one.
    If access_token is provided (e.g. X-Forwarded-Access-Token), Genie runs as that user.
    Returns dict with reply_text, sql, columns, rows, conversation_id, message_id, error.
    """
    space_id = space_id or config.GENIE_SPACE_ID
    if not space_id:
        return {"error": "GENIE_SPACE_ID is not configured", "reply_text": ""}
    if not (question or "").strip():
        return {"error": "Question is required", "reply_text": ""}

    try:
        client = _get_client(access_token=access_token)
        genie = client.genie
    except Exception as e:
        log.exception("Genie client init failed")
        return {"error": str(e), "reply_text": ""}

    msg = None
    try:
        if not conversation_id:
            # Start new conversation and wait for AI response
            msg = genie.start_conversation_and_wait(
                space_id=space_id,
                content=question.strip(),
                timeout=timedelta(seconds=timeout_seconds),
            )
        else:
            # Follow-up in existing conversation
            msg = genie.create_message_and_wait(
                space_id=space_id,
                conversation_id=conversation_id,
                content=question.strip(),
                timeout=timedelta(seconds=timeout_seconds),
            )
    except Exception as e:
        err_str = str(e)
        log.warning("Genie wait failed: %s", err_str)
        # Audit: log outcome without token or user content (best practice for user authorization).
        log.info(
            "Genie request completed",
            extra={"space_id": space_id, "status": "failed", "error_type": type(e).__name__},
        )
        # 403 Invalid scope / required scopes: user token missing scopes from app's User authorization.
        # Also: "Provided OAuth token does not have required scopes" (SQL/Genie with user token).
        err_lower = err_str.lower()
        is_scope_error = (
            "invalid scope" in err_lower
            or "required scope" in err_lower
            or "does not have required scope" in err_lower
            or ("403" in err_str and "forbidden" in err_lower)
            or ("403" in err_str and "scope" in err_lower)
            or ("unable to parse response" in err_lower and "scope" in err_lower)
        )
        if is_scope_error:
            reply = (
                "Your token doesn't have the scopes required by the app. "
                "An admin must add the required scopes: open the app in Databricks → Configure → "
                "User authorization → + Add scope → add sql and dashboards.genie (or 'Genie') → Save. "
                "Then restart the app; you may need to sign out and back in or re-consent when you next open it."
            )
            return {"reply_text": reply, "conversation_id": conversation_id}
        # When status is FAILED, the SDK raises instead of returning. Try to get the failed message details.
        if "FAILED" in err_str or "MessageStatus" in err_str:
            detail = _try_get_failed_message_error(genie, space_id, conversation_id, err_str)
            reply = detail if detail else (
                "The assistant couldn't complete this request. "
                "Common causes: the question may be unclear for the data model, the SQL warehouse may be paused, "
                "or there may be a permission issue. Try rephrasing your question or check the Genie space and warehouse."
            )
            # Don't surface the raw SDK exception to the UI; reply_text is user-facing.
            return {"reply_text": reply, "conversation_id": conversation_id}
        return {"error": err_str, "reply_text": err_str, "conversation_id": conversation_id}

    # conversation_id from the message
    conv_id = getattr(msg, "conversation_id", None) or (msg.get("conversation_id") if isinstance(msg, dict) else None)
    msg_id = getattr(msg, "id", None) or (msg.get("id") if isinstance(msg, dict) else None)

    result = _parse_message(msg)
    # If the returned message looks like the user message (no reply content), fetch latest assistant message
    if not result["reply_text"] and not result["sql"] and conv_id:
        try:
            listed = genie.list_conversation_messages(space_id=space_id, conversation_id=conv_id, page_size=10)
            messages = getattr(listed, "messages", None) or []
            for m in reversed(messages):
                mid = getattr(m, "id", None)
                if mid == msg_id:
                    continue
                parsed = _parse_message(m)
                if parsed["reply_text"] or parsed["sql"]:
                    result = parsed
                    msg_id = mid
                    msg = m
                    break
        except Exception:
            pass

    result["conversation_id"] = conv_id
    result["message_id"] = msg_id

    # Audit: log outcome without token or question content (best practice for user authorization).
    log.info(
        "Genie request completed",
        extra={"space_id": space_id, "status": "success", "has_reply": bool(result.get("reply_text"))},
    )

    # If there's an attachment with a query, try to fetch query results for the first such attachment
    attachments = getattr(msg, "attachments", None) or []
    for att in attachments:
        if not att:
            continue
        aid = getattr(att, "id", None) or (att.get("id") if isinstance(att, dict) else None)
        if not aid:
            continue
        try:
            qr = genie.get_message_attachment_query_result(
                space_id=space_id,
                conversation_id=conv_id,
                message_id=msg_id,
                attachment_id=aid,
            )
            if not qr:
                continue
            manifest = getattr(qr, "manifest", None)
            meta = getattr(manifest, "column_metadata", None) if manifest else None
            if meta:
                result["columns"] = [getattr(c, "name", c) if not isinstance(c, str) else c for c in meta]
            raw_rows = getattr(qr, "result", None) or getattr(qr, "rows", None) or []
            if raw_rows and isinstance(raw_rows, list) and len(raw_rows) > 0:
                first = raw_rows[0]
                if isinstance(first, dict):
                    result["rows"] = raw_rows
                elif result["columns"] and not isinstance(first, dict):
                    result["rows"] = [
                        dict(zip(result["columns"], row)) for row in raw_rows
                    ]
                else:
                    result["rows"] = raw_rows
            break
        except Exception:
            pass

    return result


# ---------------------------------------------------------------------------
# Streaming wrapper — turns the (blocking) Genie Conversation API into an SSE
# event sequence matching the proserve UX: status → tool_start → sql →
# tool_result → token(s) → suggested_questions → done. The real Genie space
# does the work; we chunk its answer so the client renders it token-by-token.
# ---------------------------------------------------------------------------
import re as _re
import time as _time


def _chunk_text(text: str):
    """Yield the answer in small word-groups so the UI streams it."""
    tokens = _re.findall(r"\S+\s*", text)
    buf = ""
    for i, t in enumerate(tokens):
        buf += t
        if (i + 1) % 3 == 0:
            yield buf
            buf = ""
    if buf:
        yield buf


def stream_answer(question: str, conversation_id: Optional[str] = None,
                  access_token: Optional[str] = None):
    """Generator of dict events for the SSE endpoint."""
    q = (question or "").strip()
    if not q:
        yield {"type": "error", "message": "Question is required"}
        return

    yield {"type": "status", "message": "Understanding the question"}
    yield {"type": "status", "message": "Selecting governed tables in finance_hub.ai_tokenomics"}
    yield {"type": "tool_start", "tool": "genie_sql", "message": "Querying the AI Spend Intelligence Genie space"}

    t0 = _time.time()
    try:
        result = ask(question=q, conversation_id=conversation_id, access_token=access_token)
    except Exception as e:  # noqa: BLE001
        log.warning("stream ask failed: %s", e)
        yield {"type": "error", "message": str(e)}
        return

    if result.get("error") and not result.get("reply_text"):
        yield {"type": "error", "message": result.get("error")}
        return

    sql = result.get("sql")
    if sql:
        yield {"type": "sql", "sql": sql}
    cols = result.get("columns")
    rows = result.get("rows")
    yield {
        "type": "tool_result",
        "elapsed_ms": int((_time.time() - t0) * 1000),
        "columns": cols,
        "rows": (rows or [])[:8],
        "row_count": len(rows or []) if rows else None,
        "message": "Genie returned an answer",
    }

    reply = (result.get("reply_text") or "").strip() or "No answer was returned."
    for chunk in _chunk_text(reply):
        yield {"type": "token", "text": chunk}
        _time.sleep(0.02)

    sugg = result.get("suggested_questions") or []
    if sugg:
        yield {"type": "suggested_questions", "questions": sugg[:4]}

    yield {"type": "done", "conversation_id": result.get("conversation_id")}
