"""API routes, one module per scene. Scenes are numbered by the PRD, but BUILT in
value order 2 -> 3 -> 4 -> 1 (master plan cycle-2 finding: if time runs out, the
least differentiated scene should be what's missing, not the payoff)."""
from fastapi import APIRouter

from server.routes import scene2_monitor, scene3_assembly, scene4_approval, scene1_onboarding, glassbox

router = APIRouter(prefix="/api")
router.include_router(scene2_monitor.router)
router.include_router(scene3_assembly.router)
router.include_router(scene4_approval.router)
router.include_router(scene1_onboarding.router)
router.include_router(glassbox.router)
