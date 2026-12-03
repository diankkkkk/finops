"""Databricks Genie REST client — used by /api/fpa/ai/genie-chat.

Synchronous wrapper around the Genie Conversations API. Used by the in-app chat
docks in Live UC mode so the chat UI mirrors the demo experience but is served
by the configured Genie space (same UC permissions as the workspace).

Reference endpoints:
  POST /api/2.0/genie/spaces/{space_id}/start-conversation
  POST /api/2.0/genie/spaces/{space_id}/conversations/{conversation_id}/messages
  GET  /api/2.0/genie/spaces/{space_id}/conversations/{conversation_id}/messages/{message_id}

The Genie message lifecycle is async: start the conversation, poll the message
until status is COMPLETED or FAILED. This client polls inline with a bounded
budget so the route can answer in a single HTTP roundtrip from the browser.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from databricks.sdk import WorkspaceClient

logger = logging.getLogger(__name__)


class GenieClient:
    def __init__(self, ws: WorkspaceClient, space_id: str):
        self.ws = ws
        self.space_id = space_id

    # ---------- low-level REST helpers ---------- #

    def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        return self.ws.api_client.do("POST", path, body=body)  # type: ignore[no-any-return]

    def _get(self, path: str) -> dict[str, Any]:
        return self.ws.api_client.do("GET", path)  # type: ignore[no-any-return]

    # ---------- public API ---------- #

    def start_conversation(self, content: str) -> dict[str, Any]:
        """Open a new Genie conversation with the user's first question.
        Returns the API payload, which carries conversation_id + message_id."""
        return self._post(
            f"/api/2.0/genie/spaces/{self.space_id}/start-conversation",
            {"content": content},
        )

    def create_message(self, conversation_id: str, content: str) -> dict[str, Any]:
        """Send a follow-up message into an existing conversation."""
        return self._post(
            f"/api/2.0/genie/spaces/{self.space_id}/conversations/{conversation_id}/messages",
            {"content": content},
        )

    def get_message(self, conversation_id: str, message_id: str) -> dict[str, Any]:
        return self._get(
            f"/api/2.0/genie/spaces/{self.space_id}/conversations/{conversation_id}/messages/{message_id}"
        )

    # ---------- wait-for-completion ---------- #

    def wait_for_completion(
        self,
        conversation_id: str,
        message_id: str,
        timeout_seconds: float = 45.0,
        poll_interval: float = 1.5,
    ) -> dict[str, Any]:
        """Poll until the Genie message reaches a terminal state or we time out."""
        terminal = {"COMPLETED", "FAILED", "CANCELLED"}
        deadline = time.monotonic() + timeout_seconds
        last: dict[str, Any] = {}
        while time.monotonic() < deadline:
            last = self.get_message(conversation_id, message_id)
            status = str(last.get("status") or "").upper()
            if status in terminal:
                return last
            time.sleep(poll_interval)
        return last

    # ---------- one-shot helper used by the route ---------- #

    def ask(
        self,
        message: str,
        conversation_id: str | None = None,
        timeout_seconds: float = 45.0,
    ) -> dict[str, Any]:
        """Send a message (new or follow-up) and return the answer text + ids.

        Returns a dict shaped for the API response:
          { conversation_id, message_id, status, answer, error }
        `answer` is the natural-language text Genie produced. If the message includes
        a SQL/chart attachment, this falls back to the text part of the attachment.
        """
        t0 = time.monotonic()
        try:
            if conversation_id:
                resp = self.create_message(conversation_id, message)
            else:
                resp = self.start_conversation(message)
        except Exception as e:
            logger.exception("Genie start/create failed: %s", e)
            return {
                "conversation_id": conversation_id or "",
                "message_id": "",
                "status": "FAILED",
                "answer": "",
                "error": f"Genie request failed: {e}",
            }

        # `start-conversation` returns {"conversation_id": ..., "message": {...}}; create_message
        # returns the message object directly. Normalize.
        msg = resp.get("message") if "message" in resp else resp
        conv_id = resp.get("conversation_id") or conversation_id or msg.get("conversation_id") or ""
        msg_id = msg.get("id") or msg.get("message_id") or ""

        completed = self.wait_for_completion(conv_id, msg_id, timeout_seconds=timeout_seconds)
        status = str(completed.get("status") or "").upper()
        latency_ms = int((time.monotonic() - t0) * 1000)
        answer = _extract_text(completed)
        return {
            "conversation_id": conv_id,
            "message_id": msg_id,
            "status": status or "UNKNOWN",
            "answer": answer,
            "latency_ms": latency_ms,
            "error": "" if status == "COMPLETED" else (completed.get("error") or completed.get("status_message") or ""),
        }


def _extract_text(message: dict[str, Any]) -> str:
    """Pull the user-facing natural-language answer out of a completed Genie message.

    Genie messages carry an `attachments` list — text attachments hold the prose answer,
    query attachments hold the SQL + dataframe. We prefer text attachments; if none,
    fall back to the message's top-level `content` field.
    """
    attachments = message.get("attachments") or []
    text_parts: list[str] = []
    for att in attachments:
        if "text" in att and isinstance(att["text"], dict):
            content = att["text"].get("content")
            if content:
                text_parts.append(str(content))
        elif "query" in att and isinstance(att["query"], dict):
            # SQL-result attachments carry a `description` summarizing the table
            desc = att["query"].get("description")
            if desc:
                text_parts.append(str(desc))
    if text_parts:
        return "\n\n".join(text_parts).strip()
    return str(message.get("content") or "").strip()
