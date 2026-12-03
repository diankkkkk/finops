"""
Main entry point for the Investment Document Knowledge Assistant Streamlit app.

This app allows analysts to upload deal documents and query them using
a RAG-based Knowledge Assistant powered by Databricks.
"""

import logging
import os
import streamlit as st
from components.chat import render_chat
from components.sidebar import render_sidebar
from utils.config import get_knowledge_assistant_endpoint, get_sql_warehouse_id
from utils.knowledge_assistant import KnowledgeAssistantClient
from databricks.sdk import WorkspaceClient


def main():
    """
    Main application entry point.
    
    Creates and caches the Knowledge Assistant client using dependency injection.
    The client is created once and passed to components as needed.
    """
    st.set_page_config(
        page_title="Inv Doc Assistant",
        page_icon="📊",
        layout="wide"
    )

    # Usage tracking (dbdemos-tracker): fire-and-forget, never affects a page. Skipped when DBDEMOS_TRACKER_DISABLED=1.
    try:
        if os.getenv("DBDEMOS_TRACKER_DISABLED") != "1":
            from dbdemos_tracker import Tracker

            Tracker.setup_streamlit_tracker("fins-investment-doc-assistant")
            # One view per session (not one per rerun, which every widget click causes).
            if "dbdemos_tracker" in st.session_state and not st.session_state.get("tracked_page_home"):
                Tracker.track_streamlit_event("/")
                st.session_state.tracked_page_home = True
    except Exception as e:
        logging.warning("dbdemos tracker not enabled: %s", e)
    
    st.title("Investment Document Knowledge Assistant")

    # Clear documents from previous sessions on first load
    if "table_cleared" not in st.session_state:
        try:
            catalog = os.environ["CATALOG"]
            schema = os.environ["SCHEMA"]
            table = f"{catalog}.{schema}.loan_chunks"
            client = WorkspaceClient()
            warehouse_id = get_sql_warehouse_id()
            client.statement_execution.execute_statement(
                warehouse_id=warehouse_id,
                statement=f"DELETE FROM {table}",
                wait_timeout="30s",
            )
            index_name = f"{catalog}.{schema}.loan_chunks_index"
            client.vector_search_indexes.sync_index(index_name)
            st.session_state.table_cleared = True
        except Exception:
            st.session_state.table_cleared = True

    # Render sidebar with document upload interface
    render_sidebar()
    
    # Create and cache Knowledge Assistant client (dependency injection pattern)
    if "ka_client" not in st.session_state:
        try:
            endpoint = get_knowledge_assistant_endpoint()
            st.session_state.ka_client = KnowledgeAssistantClient(endpoint)
        except ValueError as e:
            # Configuration error - show clear message to user
            st.error(str(e))
            st.info(
                "💡 **Setup Instructions:**\n\n"
                "1. Create a `.env` file in the project root\n"
                "2. Add your Knowledge Assistant endpoint:\n"
                "   ```\n"
                "   KNOWLEDGE_ASSISTANT_ENDPOINT=https://your-workspace.cloud.databricks.com/...\n"
                "   ```\n"
                "3. Refresh this page"
            )
            st.stop()
        except RuntimeError as e:
            # Authentication error - show clear message
            st.error(str(e))
            st.info(
                "💡 **Authentication Instructions:**\n\n"
                "Run this command in your terminal:\n"
                "```bash\n"
                "databricks auth login\n"
                "```\n"
                "Then refresh this page."
            )
            st.stop()
    
    # Pass client to chat component (dependency injection)
    render_chat(st.session_state.ka_client)


if __name__ == "__main__":
    main()
