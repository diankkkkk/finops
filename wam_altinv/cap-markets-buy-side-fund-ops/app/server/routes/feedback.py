"""User feedback capture: /feedback

Stores thumbs up/down + a text comment in the Lakebase `feedback` table so the
signal can be used to improve the app. Write path uses the app service
principal's Lakebase role (same pool as reads).
"""

import logging
from fastapi import APIRouter, Request
from pydantic import BaseModel
from typing import Optional

logger = logging.getLogger(__name__)

router = APIRouter()


class FeedbackRequest(BaseModel):
    rating: int              # 1 (thumbs up) or -1 (thumbs down)
    comment: Optional[str] = ""
    page_context: Optional[str] = ""


def _user_email(request: Request) -> str:
    return (
        request.headers.get("X-Forwarded-Email")
        or request.headers.get("X-Forwarded-Preferred-Username")
        or request.headers.get("X-Forwarded-User")
        or ""
    )


@router.post("/feedback")
async def submit_feedback(req: FeedbackRequest, request: Request):
    """Persist a feedback row to Lakebase."""
    from server.lakebase_client import execute_write, is_available

    rating = 1 if req.rating >= 0 else -1
    comment = (req.comment or "")[:2000]
    page = (req.page_context or "")[:120]
    email = _user_email(request)[:200]

    if not is_available():
        logger.warning("Feedback received but Lakebase pool unavailable")
        return {"status": "unavailable", "message": "Feedback store not available right now."}

    try:
        await execute_write(
            "INSERT INTO feedback (rating, comment, page_context, user_email) VALUES ($1, $2, $3, $4)",
            [rating, comment, page, email],
        )
        return {"status": "ok"}
    except Exception as e:
        logger.error(f"Feedback write failed: {e}")
        return {"status": "error", "message": str(e)}


@router.get("/feedback")
async def list_feedback(limit: int = 100):
    """Return recent feedback rows for analysis."""
    from server.lakebase_client import execute_query, is_available

    if not is_available():
        return {"feedback": []}
    try:
        rows = await execute_query(
            "SELECT feedback_id, CAST(created_at AS VARCHAR) AS created_at, rating, comment, page_context, user_email "
            f"FROM feedback ORDER BY created_at DESC LIMIT {int(limit)}"
        )
        return {"feedback": rows}
    except Exception as e:
        logger.error(f"Feedback read failed: {e}")
        return {"feedback": [], "error": str(e)}


@router.get("/feedback/summary")
async def feedback_summary():
    """Aggregate up/down counts (for a future analytics view)."""
    from server.lakebase_client import execute_query, is_available

    if not is_available():
        return {"up": 0, "down": 0, "total": 0}
    try:
        rows = await execute_query(
            "SELECT SUM(CASE WHEN rating > 0 THEN 1 ELSE 0 END) AS up, "
            "SUM(CASE WHEN rating < 0 THEN 1 ELSE 0 END) AS down, COUNT(*) AS total FROM feedback"
        )
        r = rows[0] if rows else {}
        return {"up": int(r.get("up") or 0), "down": int(r.get("down") or 0), "total": int(r.get("total") or 0)}
    except Exception as e:
        logger.error(f"Feedback summary failed: {e}")
        return {"up": 0, "down": 0, "total": 0}
