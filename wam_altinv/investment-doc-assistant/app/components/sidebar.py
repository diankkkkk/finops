"""
Sidebar component for document upload and metadata input.

Allows analysts to upload loan documents with associated metadata.
"""

import os
import streamlit as st
from typing import Optional
import time


def _render_document_list() -> None:
    """
    Display a list of all documents currently ingested in the system.

    Queries the Delta table for distinct source_file/doc_type pairs
    and renders them in a collapsible expander in the sidebar.
    """
    from utils.documents import get_ingested_documents

    docs = get_ingested_documents()
    if not docs:
        return

    with st.sidebar.expander(f"Documents in System ({len(docs)})"):
        for doc in docs:
            name = doc["source_file"]
            dtype = doc["doc_type"]
            st.info(f"**{name}**\n\n{dtype}")


def _render_assets_pane() -> None:
    """Display links to underlying Databricks resources."""
    host = os.environ.get("DATABRICKS_HOST", "").rstrip("/")
    catalog = os.environ.get("CATALOG", "")
    schema = os.environ.get("SCHEMA", "")
    job_id = os.environ.get("DATABRICKS_JOB_ID", "")
    ka_endpoint = os.environ.get("KNOWLEDGE_ASSISTANT_ENDPOINT", "")
    index_name = os.environ.get("UC_INDEX_NAME", "")

    # Extract KA endpoint name from URL
    # e.g. https://host/serving-endpoints/ka-xxx-endpoint/invocations -> ka-xxx-endpoint
    ka_name = ""
    if ka_endpoint and "/serving-endpoints/" in ka_endpoint:
        ka_name = ka_endpoint.split("/serving-endpoints/")[1].split("/")[0]

    with st.sidebar.expander("Assets"):
        st.markdown(
            f"- [Delta Table]({host}/explore/data/{catalog}/{schema}/loan_chunks)\n"
            f"- [UC Volume]({host}/explore/data/volumes/{catalog}/{schema}/loan_documents)\n"
            f"- [Vector Search Index]({host}/explore/data/{catalog}/{schema}/loan_chunks_index)\n"
            f"- [Knowledge Assistant]({host}/ml/endpoints/{ka_name})\n"
            f"- [Ingestion Job]({host}/#job/{job_id})"
        )


def render_sidebar() -> None:
    """
    Render the sidebar with document upload functionality.

    Provides a form for uploading PDF documents with metadata (issuer and document type).
    Uploads files to Unity Catalog volume and triggers Databricks job for processing.
    """
    st.sidebar.title("Upload Document")
    st.sidebar.markdown("Upload deal documents for analysis")

    # Add some spacing
    st.sidebar.markdown("---")

    # File uploader
    uploaded_file = st.sidebar.file_uploader(
        "Select PDF file",
        type=["pdf"],
        help="Upload a deal doc - e.g. credit agreement, amendment, or articles of incorporation"
    )

    # Issuer input
    issuer = st.sidebar.text_input(
        "Issuer / Borrower",
        placeholder="e.g., Acme Corporation",
        help="Name of the company or borrower"
    )

    # Document type input
    doc_type = st.sidebar.text_input(
        "Document Type",
        placeholder="e.g. Articles of Incorporation, Credit Agreement, Amendment etc.",
        help="Type of document (Articles of Incorporation, Credit Agreement, Amendment etc.)"
    )

    # Validation - check all required fields are filled
    has_file = uploaded_file is not None
    has_issuer = issuer.strip() != ""
    has_doc_type = doc_type.strip() != ""
    can_upload = has_file and has_issuer and has_doc_type

    # Show validation hints
    if not can_upload:
        missing_fields = []
        if not has_file:
            missing_fields.append("PDF file")
        if not has_issuer:
            missing_fields.append("issuer name")
        if not has_doc_type:
            missing_fields.append("document type")

        if missing_fields:
            st.sidebar.caption(f"Required: {', '.join(missing_fields)}")

    # Upload button
    if st.sidebar.button("Upload Document", disabled=not can_upload, type="primary"):
        # Validate file type
        if uploaded_file and not uploaded_file.name.lower().endswith('.pdf'):
            st.sidebar.error("Error: File must be a PDF document")
            return

        # Validate issuer
        if not issuer.strip():
            st.sidebar.error("Error: Issuer name is required")
            return

        # Validate document type
        if not doc_type.strip():
            st.sidebar.error("Error: Document type is required")
            return

        # Import utilities here to avoid circular imports
        from utils.config import get_databricks_job_id, get_uc_volume_path
        from utils.file_upload import upload_file_to_volume
        from utils.jobs import trigger_ingestion_job, poll_job_status

        # Create status container for dynamic updates
        status_container = st.sidebar.empty()

        try:
            # Step 1: Get configuration
            status_container.info("Loading configuration...")
            try:
                job_id = get_databricks_job_id()
                volume_path = get_uc_volume_path()
            except ValueError as e:
                status_container.error(str(e))
                return

            # Step 2: Upload file to Unity Catalog volume
            status_container.info("Uploading file to Unity Catalog...")
            try:
                file_path = upload_file_to_volume(uploaded_file, volume_path)
                status_container.success(f"File uploaded: {uploaded_file.name}")
                time.sleep(1)  # Brief pause so user can see the message
            except RuntimeError as e:
                status_container.error(f"Upload failed: {str(e)}")
                return
            except Exception as e:
                status_container.error(f"Unexpected error during upload: {str(e)}")
                return

            # Step 3: Trigger Databricks job
            status_container.info("Triggering document processing job...")
            try:
                run_id = trigger_ingestion_job(
                    job_id=job_id,
                    file_path=file_path,
                    issuer=issuer.strip(),
                    doc_type=doc_type.strip()
                )
                status_container.success(f"Job started (Run ID: {run_id})")
                time.sleep(1)
            except RuntimeError as e:
                status_container.error(f"Failed to start job: {str(e)}")
                return
            except ValueError as e:
                status_container.error(f"Invalid parameters: {str(e)}")
                return
            except Exception as e:
                status_container.error(f"Unexpected error starting job: {str(e)}")
                return

            # Step 4: Poll job status
            status_container.info("Processing document... This may take a few minutes.")
            try:
                result = poll_job_status(run_id, max_wait_seconds=300, poll_interval=10)

                if result["status"] == "SUCCESS":
                    status_container.success(result["message"])
                    # Clear the cached document list so the new doc shows up
                    from utils.documents import get_ingested_documents
                    get_ingested_documents.clear()

                elif result["status"] == "FAILED":
                    status_container.error(result["message"])
                    if result.get("state_message"):
                        st.sidebar.error(f"Details: {result['state_message']}")
                elif result["status"] == "TIMEOUT":
                    status_container.warning(result["message"])
                    st.sidebar.info(f"Run ID: {run_id}")

            except RuntimeError as e:
                status_container.error(f"Failed to check job status: {str(e)}")
                return
            except Exception as e:
                status_container.error(f"Unexpected error polling status: {str(e)}")
                return

        except Exception as e:
            # Catch-all for any unexpected errors
            status_container.error(f"An unexpected error occurred: {str(e)}")
            return

    # Divider between upload section and document list
    st.sidebar.markdown("---")

    # Show all ingested documents
    _render_document_list()

    # Divider between document list and assets
    st.sidebar.markdown("---")

    # Assets pane
    _render_assets_pane()

    # Add divider before help
    st.sidebar.markdown("---")

    # Help section
    with st.sidebar.expander("Need Help?"):
        st.markdown("""
        **How to upload documents:**

        1. Select a PDF file
        2. Enter the issuer/borrower name
        3. Enter the document type
        4. Click 'Upload Document'

        **Supported documents:**
        - Credit Agreements
        - Amendments
        - Articles of Incorporation
        - etc...

        **Processing time:**
        - Small documents (< 10 pages): 1-2 minutes
        - Large documents (> 50 pages): 3-5 minutes

        **Note:** After processing completes, wait 1-2 minutes
        for the document to be indexed before querying.
        """)