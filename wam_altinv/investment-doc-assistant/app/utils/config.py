"""
Configuration management for Databricks connection and app settings.

Handles environment variables and configuration values.
Authentication is handled by Databricks SDK using default credentials.
"""

import os
from dotenv import load_dotenv

# Load environment variables at module import
load_dotenv()


def get_knowledge_assistant_endpoint() -> str:
    """
    Get Knowledge Assistant endpoint URL from environment.

    Returns:
        The endpoint URL for the Knowledge Assistant API

    Raises:
        ValueError: If KNOWLEDGE_ASSISTANT_ENDPOINT is not configured
    """
    endpoint = os.getenv("KNOWLEDGE_ASSISTANT_ENDPOINT")
    if not endpoint:
        raise ValueError(
            "KNOWLEDGE_ASSISTANT_ENDPOINT not found in .env file. "
            "Please add the endpoint URL to your .env file:\n"
            "KNOWLEDGE_ASSISTANT_ENDPOINT=https://your-workspace.cloud.databricks.com/..."
        )
    return endpoint


def get_databricks_job_id() -> str:
    """
    Get Databricks Job ID for document ingestion.

    Returns:
        The job ID as a string

    Raises:
        ValueError: If DATABRICKS_JOB_ID is not configured
    """
    job_id = os.getenv("DATABRICKS_JOB_ID")
    if not job_id:
        raise ValueError(
            "DATABRICKS_JOB_ID not found in .env file. "
            "Please add the job ID to your .env file:\n"
            "DATABRICKS_JOB_ID=your-job-id"
        )
    return job_id


def get_uc_volume_path() -> str:
    """
    Get Unity Catalog volume path for document uploads.

    Returns:
        The volume path (e.g., /Volumes/catalog/schema/volume)

    Raises:
        ValueError: If UC_VOLUME_PATH is not configured
    """
    volume_path = os.getenv("UC_VOLUME_PATH")
    if not volume_path:
        raise ValueError(
            "UC_VOLUME_PATH not found in .env file. "
            "Please add the volume path to your .env file:\n"
            "UC_VOLUME_PATH=/Volumes/catalog/schema/volume"
        )
    return volume_path.rstrip("/")


def get_sql_warehouse_id() -> str:
    """
    Get Databricks SQL warehouse ID for running queries.

    Returns:
        The SQL warehouse ID

    Raises:
        ValueError: If DATABRICKS_SQL_WAREHOUSE_ID is not configured
    """
    warehouse_id = os.getenv("DATABRICKS_SQL_WAREHOUSE_ID")
    if not warehouse_id:
        raise ValueError(
            "DATABRICKS_SQL_WAREHOUSE_ID not found. "
            "Please add the warehouse ID to your app.yaml:\n"
            "DATABRICKS_SQL_WAREHOUSE_ID=your-warehouse-id"
        )
    return warehouse_id