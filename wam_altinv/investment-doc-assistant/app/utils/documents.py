"""
Document listing utilities.

Queries the Delta table to retrieve ingested documents for display in the sidebar.
"""

import streamlit as st
from databricks.sdk import WorkspaceClient
from typing import List, Dict


import os

CATALOG = os.environ["CATALOG"]
SCHEMA = os.environ["SCHEMA"]
TABLE_NAME = f"{CATALOG}.{SCHEMA}.loan_chunks"


@st.cache_data(ttl=60, show_spinner=False)
def get_ingested_documents() -> List[Dict[str, str]]:
    """
    Query the Delta table for distinct ingested documents.

    Returns a list of dicts with 'source_file' and 'doc_type' keys,
    sorted alphabetically by source_file. Results are cached for 120 seconds.
    """
    from utils.config import get_sql_warehouse_id

    try:
        warehouse_id = get_sql_warehouse_id()
        client = WorkspaceClient()

        response = client.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=f"""
                SELECT DISTINCT source_file, doc_type
                FROM {TABLE_NAME}
                ORDER BY source_file
            """,
            wait_timeout="30s",
        )

        if response.result is None or response.result.data_array is None:
            return []

        return [
            {"source_file": row[0], "doc_type": row[1]}
            for row in response.result.data_array
            if row[0]
        ]

    except Exception:
        return []