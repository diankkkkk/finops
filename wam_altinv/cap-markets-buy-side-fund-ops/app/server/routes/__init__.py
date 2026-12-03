"""API routes package — aggregates all domain-specific routers."""

from fastapi import APIRouter
from ._shared import _query_engine  # re-export for app.py
from .config import router as config_router
from .fund_ops import router as fund_ops_router
from .breaks import router as breaks_router
from .attribution import router as attribution_router
from .nav_pack import router as nav_pack_router
from .analytics import router as analytics_router
from .feedback import router as feedback_router
from .catalog import router as catalog_router
from .lp import router as lp_router
from .ai import router as ai_router
from .genie import router as genie_router
from .admin import router as admin_router

router = APIRouter(prefix="/api")
for sub in [config_router, fund_ops_router, breaks_router, attribution_router,
            nav_pack_router, analytics_router, feedback_router, catalog_router,
            lp_router, ai_router, genie_router, admin_router]:
    router.include_router(sub)
