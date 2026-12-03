"""Portfolio companies endpoints — gold table queries."""

import logging
import mimetypes
from fastapi import APIRouter, Query
from fastapi.responses import JSONResponse, Response
from services import data_service
from databricks.sdk import WorkspaceClient

logger = logging.getLogger(__name__)


def _workspace_client() -> WorkspaceClient:
    """Build a WorkspaceClient using unified auth.

    This works for deployed apps with service principal auth and local dev with CLI/OAuth.
    """
    return WorkspaceClient()

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


@router.get("/scorecard")
def scorecard(quarter: str | None = None):
    return data_service.get_scorecard(quarter)


@router.get("/kpis")
def kpis(quarter: str | None = None):
    return data_service.get_kpis(quarter)


@router.get("/kpi-trends")
def kpi_trends(company_id: str | None = None):
    return data_service.get_kpi_trends(company_id)


@router.get("/covenants")
def covenants(quarter: str | None = None):
    return data_service.get_covenants(quarter)


@router.get("/covenant-history")
def covenant_history(company_id: str = Query(...)):
    return data_service.get_covenant_history(company_id)


@router.get("/fund-performance")
def fund_performance():
    return data_service.get_fund_performance()


@router.get("/commentary")
def commentary(quarter: str | None = None):
    return data_service.get_commentary(quarter)


@router.get("/documents")
def documents(quarter: str | None = None):
    try:
        return data_service.get_documents(quarter)
    except Exception as e:
        logger.error(f"Documents error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/documents/extractions")
def document_extractions(doc_id: str | None = None):
    try:
        return data_service.get_document_extractions(doc_id)
    except Exception as e:
        logger.error(f"Document extractions error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/documents/file")
def document_file(doc_id: str = Query(...), quarter: str = Query(...)):
    paths = []
    try:
        paths = data_service.get_document_volume_paths(doc_id, quarter)
        if not paths:
            return JSONResponse(status_code=404, content={"error": f"No volume path found for {doc_id}"})

        workspace = _workspace_client()
        last_error: Exception | None = None
        for volume_path in paths:
            try:
                response = workspace.files.download(volume_path)
                content = response.contents.read()
                mime_type, _ = mimetypes.guess_type(doc_id)
                headers = {
                    "Content-Disposition": f'inline; filename="{doc_id}"',
                    "X-Document-Path": volume_path,
                    "Content-Length": str(len(content)),
                }
                return Response(
                    content=content,
                    media_type=mime_type or "application/pdf",
                    headers=headers,
                )
            except Exception as e:
                last_error = e
                logger.warning("Document download attempt failed for %s: %s", volume_path, e)

        return JSONResponse(
            status_code=404,
            content={
                "error": f"Unable to download document for {doc_id}",
                "attempted_paths": paths,
                "details": str(last_error) if last_error else None,
            },
        )
    except Exception as e:
        logger.error(f"Document file error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e), "attempted_paths": paths})


@router.get("/position-intelligence")
def position_intelligence():
    try:
        return data_service.get_position_intelligence()
    except Exception as e:
        logger.error(f"Position intelligence error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/position-intelligence/summary")
def position_intelligence_summary():
    try:
        return data_service.get_position_intelligence_summary()
    except Exception as e:
        logger.error(f"Position intelligence summary error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/predictions")
def predictions(quarter: str | None = None):
    return data_service.get_predictions(quarter)


@router.get("/quant-summary")
def quant_summary(quarter: str | None = None):
    try:
        return data_service.get_quant_summary(quarter)
    except Exception as e:
        logger.error(f"Quant summary error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/quant-executive-summary")
def quant_executive_summary(quarter: str | None = None):
    try:
        return data_service.get_quant_executive_summary(quarter)
    except Exception as e:
        logger.error(f"Quant executive summary error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/data-freshness")
def data_freshness():
    try:
        return data_service.get_data_freshness()
    except Exception as e:
        logger.error(f"Data freshness error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/legacy/fund-performance")
def legacy_fund_performance():
    try:
        return data_service.get_legacy_fund_performance()
    except Exception as e:
        logger.error(f"Legacy fund perf error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/legacy/client-accounts")
def legacy_client_accounts():
    try:
        return data_service.get_legacy_client_accounts()
    except Exception as e:
        logger.error(f"Legacy client accounts error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/column-masking/{action}")
def toggle_column_masking(action: str):
    """Toggle declarative column masks on gold.client_accounts. action: 'set' or 'unset'."""
    if action not in ("set", "unset"):
        return JSONResponse(status_code=400, content={"error": "action must be 'set' or 'unset'"})
    try:
        result = data_service.toggle_column_masking(action)
        return result
    except Exception as e:
        logger.error(f"Column masking toggle error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.get("/federation/cross-join")
def federation_cross_join():
    try:
        return data_service.get_federation_cross_join()
    except Exception as e:
        logger.error(f"Federation cross-join error: {e}")
        return JSONResponse(status_code=500, content={"error": str(e)})
