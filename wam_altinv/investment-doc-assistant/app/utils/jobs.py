"""
Client for triggering and monitoring Databricks Jobs.

Handles ingestion job execution and status polling.
"""

import os
import time
from typing import Dict, Any
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.jobs import RunLifeCycleState, RunResultState


def trigger_ingestion_job(
    job_id: str,
    file_path: str,
    issuer: str,
    doc_type: str
) -> str:
    """
    Trigger the Databricks ingestion job with document parameters.
    
    Args:
        job_id: The Databricks job ID (as string)
        file_path: Full path to file in Unity Catalog volume
        issuer: Borrower/company name
        doc_type: Document type (e.g., "Credit Agreement")
        
    Returns:
        Run ID as a string for status polling
        
    Raises:
        RuntimeError: If authentication fails or job trigger fails
        ValueError: If parameters are invalid
    """
    # Validate parameters
    if not job_id or not job_id.strip():
        raise ValueError("Job ID is required")
    if not file_path or not file_path.strip():
        raise ValueError("File path is required")
    if not issuer or not issuer.strip():
        raise ValueError("Issuer is required")
    if not doc_type or not doc_type.strip():
        raise ValueError("Document type is required")
    
    # Initialize Databricks client
    try:
        workspace_client = WorkspaceClient()
    except Exception as e:
        raise RuntimeError(
            f"Failed to authenticate with Databricks. "
            f"Please run 'databricks auth login'. Error: {str(e)}"
        )
    
    try:
        # Trigger the job with notebook parameters
        run = workspace_client.jobs.run_now(
            job_id=int(job_id),
            notebook_params={
                "file_path": file_path.strip(),
                "issuer": issuer.strip(),
                "doc_type": doc_type.strip(),
                "catalog": os.environ["CATALOG"],
                "schema": os.environ["SCHEMA"],
            }
        )
        
        return str(run.run_id)
        
    except Exception as e:
        error_msg = str(e)
        if "404" in error_msg or "not found" in error_msg.lower():
            raise RuntimeError(
                f"Job not found: {job_id}. Please verify the job ID is correct."
            )
        elif "403" in error_msg or "permission" in error_msg.lower():
            raise RuntimeError(
                f"Permission denied to run job {job_id}. "
                f"Please check your access permissions."
            )
        else:
            raise RuntimeError(f"Failed to trigger job: {error_msg}")


def poll_job_status(
    run_id: str,
    max_wait_seconds: int = 300,
    poll_interval: int = 10
) -> Dict[str, Any]:
    """
    Poll job status until complete or timeout.
    
    Args:
        run_id: The job run ID (as string)
        max_wait_seconds: Maximum time to wait (default: 300 seconds = 5 minutes)
        poll_interval: Seconds between status checks (default: 10)
        
    Returns:
        Dictionary with:
        - status: "SUCCESS" | "FAILED" | "TIMEOUT"
        - message: Human-readable status message
        - state_message: Detailed error message if failed
        
    Raises:
        RuntimeError: If authentication fails
        ValueError: If run_id is invalid
    """
    if not run_id or not run_id.strip():
        raise ValueError("Run ID is required")
    
    # Initialize Databricks client
    try:
        workspace_client = WorkspaceClient()
    except Exception as e:
        raise RuntimeError(
            f"Failed to authenticate with Databricks. "
            f"Please run 'databricks auth login'. Error: {str(e)}"
        )
    
    start_time = time.time()
    
    try:
        while time.time() - start_time < max_wait_seconds:
            # Get job run status
            run = workspace_client.jobs.get_run(run_id=int(run_id))
            
            # Check lifecycle state
            if run.state.life_cycle_state == RunLifeCycleState.TERMINATED:
                # Job has finished - check result
                if run.state.result_state == RunResultState.SUCCESS:
                    return {
                        "status": "SUCCESS",
                        "message": "Document processed successfully! You can now query it.",
                        "state_message": None
                    }
                else:
                    # Job failed
                    error_msg = run.state.state_message or "Unknown error occurred"
                    return {
                        "status": "FAILED",
                        "message": f"Processing failed: {error_msg}",
                        "state_message": error_msg
                    }
            
            elif run.state.life_cycle_state in [
                RunLifeCycleState.PENDING,
                RunLifeCycleState.RUNNING
            ]:
                # Job is still running - continue polling
                time.sleep(poll_interval)
                continue
            
            elif run.state.life_cycle_state in [
                RunLifeCycleState.SKIPPED,
                RunLifeCycleState.INTERNAL_ERROR
            ]:
                # Job was skipped or had internal error
                error_msg = run.state.state_message or "Job was skipped or encountered internal error"
                return {
                    "status": "FAILED",
                    "message": f"Processing failed: {error_msg}",
                    "state_message": error_msg
                }
        
        # Timeout reached
        return {
            "status": "TIMEOUT",
            "message": (
                "Processing is taking longer than expected. "
                "The job is still running. Check status in Databricks."
            ),
            "state_message": None
        }
        
    except Exception as e:
        error_msg = str(e)
        if "404" in error_msg or "not found" in error_msg.lower():
            raise RuntimeError(f"Job run not found: {run_id}")
        else:
            raise RuntimeError(f"Failed to poll job status: {error_msg}")
