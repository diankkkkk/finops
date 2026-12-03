"""Usage reporting with dbdemos-tracker, under the demo id `fins-fraud-coworker`.

What is sent, when it is on: for a signed-in page view (a request with X-Forwarded-Email on one of the three screens or
an auth link), the library posts the workspace id, the demo id, the page path, and a SHA-256 hash of the viewer's email
when the viewer is @databricks.com (no email, nothing for other viewers). It posts fire-and-forget to the library's
analytics endpoint and never blocks a request.

How to turn it off: the bundle variable `usage_tracking` set to `off` (env FRAUD_DEMO_USAGE_TRACKING). Then nothing is
sent and the tracker is not started. A missing workspace host (mock, local runs) also starts nothing.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

logger = logging.getLogger(__name__)

DEMO_ID = "fins-fraud-coworker"
# The screens and the auth link only, not the /api calls: the library records every matching request.
SCREEN_PATTERNS = (r"^/$", r"^/comparison$", r"^/proposals$", r"^/auth/")
OFF = "off"


def tracking_enabled(env: Mapping[str, str]) -> bool:
    """On unless the variable is set to `off`. An unset value is on, matching the bundle default."""
    return (env.get("FRAUD_DEMO_USAGE_TRACKING") or "on").strip().lower() != OFF


def install_usage_tracker(app: Any, env: Mapping[str, str], tracker_cls: Any = None) -> bool:
    """Add the dbdemos-tracker middleware when tracking is on and the runtime has a workspace host. Returns whether it
    was added. A setup failure is logged and the app starts without it: telemetry never stops the demo."""
    if not tracking_enabled(env):
        logger.info("usage tracking is off (FRAUD_DEMO_USAGE_TRACKING=off): nothing is sent")
        return False
    if not (env.get("DATABRICKS_HOST") or "").strip():
        logger.info("usage tracking not started: no workspace host in this runtime")
        return False
    try:
        if tracker_cls is None:
            from dbdemos_tracker import Tracker as tracker_cls  # imported only when it is on, so off never loads it
        tracker_cls.add_tracker_fastapi(app, DEMO_ID, patterns=list(SCREEN_PATTERNS))
    except Exception as exc:  # the tracker must never stop the app
        logger.warning("usage tracking not started: %s", exc)
        return False
    return True
