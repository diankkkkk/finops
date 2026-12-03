"""Foundation-model helper — calls a Databricks serving endpoint for the
Claude-generated email drafts. App service-principal identity in Databricks;
DATABRICKS_CONFIG_PROFILE locally.
"""
import logging
import os

log = logging.getLogger("werkzeug")

# databricks-claude-sonnet-5 is READY on this workspace; override via env.
CHAT_MODEL = os.getenv("CHAT_MODEL", "databricks-claude-sonnet-5")

_client = None


def _w():
    global _client
    if _client is None:
        from databricks.sdk import WorkspaceClient
        _client = WorkspaceClient()
    return _client


def call_claude(prompt: str, max_tokens: int = 700) -> str:
    """Single-prompt chat completion; returns the assistant text (or '').

    (Reasoning models like claude-sonnet-5 reject the temperature param, so we
    don't send one.)
    """
    try:
        from databricks.sdk.service.serving import ChatMessage, ChatMessageRole
        resp = _w().serving_endpoints.query(
            name=CHAT_MODEL,
            messages=[ChatMessage(role=ChatMessageRole.USER, content=prompt)],
            max_tokens=max_tokens,
        )
        choices = getattr(resp, "choices", None) or []
        if choices:
            msg = getattr(choices[0], "message", None)
            content = getattr(msg, "content", None) if msg else None
            return _coerce_content(content)
    except Exception as e:  # noqa: BLE001
        log.warning("call_claude failed: %s", e)
    return ""


def _coerce_content(content) -> str:
    """Reasoning models return content as a list of blocks; extract the text."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for blk in content:
            if isinstance(blk, dict) and blk.get("type") == "text" and blk.get("text"):
                parts.append(blk["text"])
            elif isinstance(blk, str):
                parts.append(blk)
        return "\n".join(parts).strip()
    return str(content).strip()
