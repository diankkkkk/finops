"""Supervisor agent chat — SSE streaming proxy to Model Serving endpoint."""

import json
import logging
import os

import httpx
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from services.data_service import _host as _raw_host, _token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/agent", tags=["agent"])

SUPERVISOR_ENDPOINT = os.getenv("SUPERVISOR_SERVING_ENDPOINT", "ironshore-portfolio-supervisor")


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]


def _host() -> str:
    h = _raw_host()
    return f"https://{h}" if h else ""


async def _stream_chunks(request: ChatRequest):
    """Stream SSE events from the Model Serving endpoint to the client."""
    payload = {
        "messages": [m.model_dump() for m in request.messages],
        "stream": True,
    }
    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            async with client.stream(
                "POST",
                f"{_host()}/serving-endpoints/{SUPERVISOR_ENDPOINT}/invocations",
                headers={
                    "Authorization": f"Bearer {_token()}",
                    "Content-Type": "application/json",
                    "Accept": "text/event-stream",
                },
                json=payload,
            ) as resp:
                if resp.is_error:
                    error_body = await resp.aread()
                    error_text = error_body.decode("utf-8", errors="replace").strip()
                    raise httpx.HTTPStatusError(
                        f"{resp.status_code} {resp.reason_phrase}: {error_text or 'Empty response body'}",
                        request=resp.request,
                        response=resp,
                    )
                buffer = ""
                async for raw_chunk in resp.aiter_text():
                    buffer += raw_chunk
                    # SSE lines are separated by double newlines
                    while "\n\n" in buffer:
                        event_block, buffer = buffer.split("\n\n", 1)
                        for line in event_block.split("\n"):
                            if line.startswith("data: "):
                                data_str = line[6:]
                                if data_str.strip() == "[DONE]":
                                    yield f"data: [DONE]\n\n"
                                    return
                                try:
                                    chunk_obj = json.loads(data_str)
                                    # Check for databricks_output errors first
                                    db_output = chunk_obj.get("databricks_output", {})
                                    db_error = db_output.get("error", {})
                                    if db_error.get("message"):
                                        yield f"data: {json.dumps({'__event__': 'error', 'message': db_error['message']})}\n\n"
                                        continue
                                    # Extract content — handle both formats:
                                    # Format A (ChatAgent): {"choices": [{"delta": {"content": ...}}]}
                                    # Format B (direct):    {"delta": {"content": ...}}
                                    content = None
                                    choices = chunk_obj.get("choices", [])
                                    if choices:
                                        delta = choices[0].get("delta", {})
                                        content = delta.get("content", "")
                                    elif "delta" in chunk_obj:
                                        content = chunk_obj["delta"].get("content", "")
                                    if content:
                                        # Check if it's a structured tool event
                                        try:
                                            event_data = json.loads(content)
                                            if "__event__" in event_data:
                                                yield f"data: {json.dumps(event_data)}\n\n"
                                                continue
                                        except (json.JSONDecodeError, TypeError):
                                            pass
                                        # Plain text content (final answer)
                                        yield f"data: {json.dumps({'__event__': 'text', 'content': content})}\n\n"
                                except json.JSONDecodeError:
                                    pass
                yield f"data: [DONE]\n\n"
    except Exception as e:
        logger.error(f"Agent stream error: {e}")
        yield f"data: {json.dumps({'__event__': 'error', 'message': str(e)})}\n\n"
        yield f"data: [DONE]\n\n"


@router.post("/chat")
async def chat(request: ChatRequest):
    return StreamingResponse(
        _stream_chunks(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
