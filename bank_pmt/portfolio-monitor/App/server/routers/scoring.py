"""Credit risk scoring — proxy to Model Serving endpoint."""

import logging
import os

import httpx
from fastapi import APIRouter
from pydantic import BaseModel
from services.data_service import _host as _raw_host, _token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/scoring", tags=["scoring"])

SERVING_ENDPOINT = os.getenv("CREDIT_RISK_SERVING_ENDPOINT", "ironshore-credit-risk-scorer")


class ScoreRequest(BaseModel):
    company_id: str
    quarter: str = "Q1 2026"


def _host() -> str:
    h = _raw_host()
    return f"https://{h}" if h else ""


@router.post("/credit-risk")
async def score_credit_risk(request: ScoreRequest):
    payload = {"dataframe_records": [request.model_dump()]}
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                f"{_host()}/serving-endpoints/{SERVING_ENDPOINT}/invocations",
                headers={
                    "Authorization": f"Bearer {_token()}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            predictions = data.get("predictions", [])
            return predictions[0] if predictions else {}
    except Exception as e:
        logger.error(f"Credit risk scoring error: {e}")
        return {"error": str(e)}
