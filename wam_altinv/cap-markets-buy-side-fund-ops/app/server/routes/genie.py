"""Genie chat endpoints: /genie/start-conversation, /genie/message."""

import logging
from fastapi import APIRouter
from server.routes._shared import GenieStartRequest, GenieMessageRequest
from server.genie_client import start_conversation, send_message

logger = logging.getLogger(__name__)

router = APIRouter()


# ---------------------------------------------------------------------------
# Genie Chat Endpoints
# ---------------------------------------------------------------------------

@router.post("/genie/start-conversation")
async def genie_start_conversation(req: GenieStartRequest):
    """Start a new Genie conversation with a question."""
    logger.info(f"Genie start-conversation: {req.content[:80]}")
    result = await start_conversation(req.content)
    return result


@router.post("/genie/message")
async def genie_message(req: GenieMessageRequest):
    """Send a follow-up message in an existing Genie conversation."""
    logger.info(f"Genie message in conv={req.conversation_id}: {req.content[:80]}")
    result = await send_message(req.conversation_id, req.content)
    return result
