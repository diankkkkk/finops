"""Jobs API — trigger batch scoring and quant analytics on demand."""

import logging
import os

import httpx
from fastapi import APIRouter
from pydantic import BaseModel, Field
from services.data_service import _host as _raw_host, _token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/jobs", tags=["jobs"])

# Injected via app.yaml `valueFrom` job resources declared in databricks.yml;
# 0 means not configured (endpoints return a clear error instead of crashing).
BATCH_SCORING_JOB_ID = int(os.getenv("BATCH_SCORING_JOB_ID", "0"))
QUANT_ANALYTICS_JOB_ID = int(os.getenv("QUANT_ANALYTICS_JOB_ID", "0"))


class RunJobRequest(BaseModel):
    quarter: str = Field(default="Q1 2026")


def _host() -> str:
    h = _raw_host()
    return f"https://{h}" if h else ""


async def _trigger_job(job_id: int, quarter: str) -> dict:
    if not job_id:
        return {"error": "Job not configured — deploy via the bundle so app.yaml receives the job resource."}
    payload = {
        "job_id": job_id,
        "job_parameters": {"quarter": quarter},
    }
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{_host()}/api/2.2/jobs/run-now",
                headers={
                    "Authorization": f"Bearer {_token()}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
            return {"run_id": data.get("run_id")}
    except Exception as e:
        logger.error(f"Failed to trigger job {job_id}: {e}")
        return {"error": str(e)}


@router.post("/batch-scoring")
async def run_batch_scoring(request: RunJobRequest):
    return await _trigger_job(BATCH_SCORING_JOB_ID, request.quarter)


@router.post("/quant-analytics")
async def run_quant_analytics(request: RunJobRequest):
    return await _trigger_job(QUANT_ANALYTICS_JOB_ID, request.quarter)


@router.get("/run-status/{run_id}")
async def run_status(run_id: int):
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{_host()}/api/2.1/jobs/runs/get",
                params={"run_id": run_id},
                headers={"Authorization": f"Bearer {_token()}"},
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("state", {})
    except Exception as e:
        logger.error(f"Failed to get run status: {e}")
        return {"error": str(e)}
