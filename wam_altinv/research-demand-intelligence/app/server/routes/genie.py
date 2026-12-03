"""Genie Conversation API proxy.

Starts/continues a conversation in the ACME Market Research Genie space and
returns the text answer plus any generated SQL and a small result preview.
Uses the WorkspaceClient's authenticated http session so it works with both
the local CLI profile and the app's injected service principal.
"""
import time

from fastapi import APIRouter
from pydantic import BaseModel

from ..config import GENIE_SPACE_ID, get_workspace_client

router = APIRouter()

# Terminal Genie message states.
_TERMINAL = {"COMPLETED", "FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED"}
_POLL_INTERVAL_S = 2.0
_POLL_TIMEOUT_S = 120.0


def _api_client():
    # The SDK's ApiClient handles auth headers + host for both modes.
    return get_workspace_client().api_client


class StartRequest(BaseModel):
    content: str


class AskRequest(BaseModel):
    conversation_id: str
    content: str


def _extract(space_id: str, conversation_id: str, message_id: str) -> dict:
    """Poll a Genie message to completion and shape the response for the UI."""
    api = _api_client()
    deadline = time.monotonic() + _POLL_TIMEOUT_S
    msg = {}
    status = None
    while time.monotonic() < deadline:
        msg = api.do(
            "GET",
            f"/api/2.0/genie/spaces/{space_id}/conversations/{conversation_id}/messages/{message_id}",
        )
        status = msg.get("status")
        if status in _TERMINAL:
            break
        time.sleep(_POLL_INTERVAL_S)

    text_parts: list[str] = []
    generated_sql = None
    rows = None
    columns = None

    for att in msg.get("attachments", []) or []:
        if "text" in att and att["text"]:
            content = att["text"].get("content")
            if content:
                text_parts.append(content)
        if "query" in att and att["query"]:
            query = att["query"]
            generated_sql = query.get("query")
            desc = query.get("description")
            if desc:
                text_parts.append(desc)
            attachment_id = att.get("attachment_id")
            if attachment_id:
                try:
                    res = api.do(
                        "GET",
                        f"/api/2.0/genie/spaces/{space_id}/conversations/"
                        f"{conversation_id}/messages/{message_id}/attachments/"
                        f"{attachment_id}/query-result",
                    )
                    sr = (res.get("statement_response") or {})
                    manifest = sr.get("manifest", {})
                    result = sr.get("result", {})
                    cols = manifest.get("schema", {}).get("columns", [])
                    columns = [c.get("name") for c in cols]
                    rows = (result.get("data_array") or [])[:25]
                except Exception:
                    pass

    return {
        "conversation_id": conversation_id,
        "message_id": message_id,
        "status": status,
        "answer": "\n\n".join(text_parts).strip(),
        "generated_sql": generated_sql,
        "columns": columns,
        "rows": rows,
    }


@router.post("/genie/start")
def genie_start(req: StartRequest):
    api = _api_client()
    resp = api.do(
        "POST",
        f"/api/2.0/genie/spaces/{GENIE_SPACE_ID}/start-conversation",
        body={"content": req.content},
    )
    conversation_id = resp["conversation_id"]
    message_id = resp["message_id"]
    return _extract(GENIE_SPACE_ID, conversation_id, message_id)


@router.post("/genie/ask")
def genie_ask(req: AskRequest):
    api = _api_client()
    resp = api.do(
        "POST",
        f"/api/2.0/genie/spaces/{GENIE_SPACE_ID}/conversations/"
        f"{req.conversation_id}/messages",
        body={"content": req.content},
    )
    message_id = resp["message_id"]
    return _extract(GENIE_SPACE_ID, req.conversation_id, message_id)
