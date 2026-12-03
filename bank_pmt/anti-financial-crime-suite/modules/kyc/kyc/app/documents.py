"""Document upload endpoint — the API surface for a customer's identity/address/SoW document.

The conversation runs over SSE (`/api/kyc/onboarding-step`), which cannot carry a file. So a document
is a SEPARATE request: the customer (or an API client) POSTs the file here, correlated to the
conversation by ``session_id``. The bytes are stored in the ``documents`` UC volume (the AMLR Art. 77
retained copy), parsed by ``ai_parse_document`` on the warehouse (the app has no Spark), and one
``gold.documents`` row is written with the parse + a derived extraction quality. The response returns
the ``document_id`` + quality synchronously, so the client learns immediately if the scan is too poor
and must be re-uploaded. The returned ``document_id`` is then passed to the next onboarding-step so the
agent's parse tool inspects THIS document.

Production: real customer uploads. Test/seed: the synthetic generator produces sample files POSTed
here — same code path, different byte source.
"""
from __future__ import annotations

from agent_framework.schema import fq, physical_schema, physical_table

import logging
import os
import uuid

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

logger = logging.getLogger(__name__)

router = APIRouter()

# doc_type → the gold.documents enum + whether it is an identity document (drives which parse tool /
# verification path applies). The client sends a coarse kind; we validate against the contract enum.
_DOC_TYPES = {"passport", "national_id", "residence_permit", "utility_bill", "source_of_wealth",
              "registry_extract", "corporate_registry", "edd_evidence"}
_MAX_BYTES = 15 * 1024 * 1024   # 15 MB cap — a scan/PDF, not a video; base64 inline stays bounded


@router.post("/api/kyc/documents", tags=["Onboarding"],
             summary="Attach a document to a conversation and parse it")
async def upload_document(
    session_id: str = Form(..., description="The conversation this document belongs to, from "
                                            "`session_created`."),
    doc_type: str = Form(..., description="What the file is: passport | national_id | residence_permit | "
                                          "utility_bill | source_of_wealth | registry_extract | "
                                          "corporate_registry | edd_evidence. Refused if unrecognised — "
                                          "which verification path applies depends on it."),
    file: UploadFile = File(..., description="The scan or PDF, up to 15 MB."),
):
    """Store an uploaded document, read it with Document AI, and record the governed `gold.documents` row.

    Multipart, because a Server-Sent Events stream cannot carry a file. Returns
    `{document_id, extraction_quality, parsed_summary, customer_id}`.

    **This does not enter the conversation on its own.** Send the next `POST /api/kyc/onboarding-step` with
    `uploaded_doc_type` set to the same `doc_type` so the agent reads what was uploaded — otherwise the
    document is stored and the agent goes on waiting for it.
    """
    import asyncio

    from agent_framework.chat_service import get_customer_id_for_session
    from agent_framework.document_parsing import parse_document_bytes, summarise_fields
    from agent_framework.warehouses import get_configured_warehouse_id
    from kyc.persist_live import write_document_live

    if doc_type not in _DOC_TYPES:
        raise HTTPException(status_code=422, detail=f"unsupported doc_type {doc_type!r}")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=422, detail="empty file")
    if len(content) > _MAX_BYTES:
        raise HTTPException(status_code=413, detail=f"file exceeds {_MAX_BYTES} bytes")

    catalog = os.environ["CATALOG"]
    kyc_schema = os.environ.get("KYC_SCHEMA", "gold")
    warehouse_id = get_configured_warehouse_id()

    # correlate to the conversation → the customer_id minted for this session (fail-closed if unknown)
    customer_id = await get_customer_id_for_session(session_id)
    if not customer_id:
        raise HTTPException(status_code=404, detail="unknown session_id")

    # 1. store the raw bytes in the documents volume (AMLR Art. 77 retained copy) — the document_path
    ext = (os.path.splitext(file.filename or "")[1] or ".bin").lower()
    volume_path = (f"/Volumes/{catalog}/{physical_schema(kyc_schema)}/{physical_table(kyc_schema, 'documents')}/"
                   f"{customer_id}/{doc_type}_{uuid.uuid4().hex}{ext}")

    def _store_and_parse():
        from databricks.sdk import WorkspaceClient
        ws = WorkspaceClient()
        # write the binary to the UC volume (auto-creates the customer subdir)
        import io
        ws.files.upload(volume_path, io.BytesIO(content), overwrite=True)
        # Parse via the warehouse (no Spark in the app). A FAILED parse is retried once. The parser has been
        # seen to fail on bytes it read cleanly minutes earlier, and a failure is recorded as 'unreadable' —
        # which the agent reads as a bad photo. Without the retry a transient failure sends somebody away to
        # re-photograph a document that was fine, and if they cannot, they are refused for it.
        pr = parse_document_bytes(content, warehouse_id=warehouse_id, workspace_client=ws)
        if pr.get("parse_failed"):
            logger.error("document parse failed for session %s — retrying once before this is treated as an "
                         "unreadable document: %s", session_id, pr.get("error"))
            pr = parse_document_bytes(content, warehouse_id=warehouse_id, workspace_client=ws)
            if pr.get("parse_failed"):
                logger.error("document parse failed AGAIN for session %s — the customer will be asked for a "
                             "clearer photo, but the scan was never assessed: %s",
                             session_id, pr.get("error"))
        # write the gold.documents row (parsed_fields NULL when unreadable)
        document_id = write_document_live(
            catalog=catalog, warehouse_id=warehouse_id, customer_id=customer_id,
            document_type=doc_type, document_path=volume_path,
            parsed_fields=pr.get("parsed"), extraction_quality=pr["extraction_quality"],
            workspace_client=ws)
        return document_id, pr

    try:
        document_id, pr = await asyncio.to_thread(_store_and_parse)
    except Exception as exc:  # fail-loud — surface, don't fabricate a parsed doc
        logger.exception("document upload/parse failed for session %s", session_id)
        raise HTTPException(status_code=502, detail=f"document processing failed: {exc}") from exc

    summary = summarise_fields(pr.get("elements") or [])
    logger.info("document %s (%s) for customer %s: quality=%s", document_id, doc_type, customer_id,
                pr["extraction_quality"])
    return {"document_id": document_id, "extraction_quality": pr["extraction_quality"],
            "parsed_summary": summary, "customer_id": customer_id}
