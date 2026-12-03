"""Deep links from the app UI into the Databricks assets that power the demo.

All URLs are built from the workspace host resolved at runtime
(`DATABRICKS_HOST`, injected by the Databricks Apps runtime; the CLI profile
host in local dev) plus the asset names already configured in `app.yaml`
(`SERVING_ENDPOINT`, `LAKEBASE_INSTANCE`). Nothing is hardcoded per-workspace,
so the links repoint automatically wherever the demo is deployed.
"""
from __future__ import annotations

import os

from fastapi import APIRouter

from ..config import SERVING_ENDPOINT, get_workspace_host

router = APIRouter()


@router.get("/databricks-links")
def databricks_links():
    """Underlying Databricks assets, as clickable deep links.

    Returns an empty list when the workspace host can't be resolved (so the
    UI simply hides the affordance rather than rendering broken links).
    """
    host = (get_workspace_host() or "").rstrip("/")
    instance = os.environ.get("LAKEBASE_INSTANCE", "credit-trader-lb")

    links: list[dict] = []
    if host:
        links.append(
            {
                "label": "Model serving endpoint",
                "detail": SERVING_ENDPOINT,
                "url": f"{host}/ml/endpoints/{SERVING_ENDPOINT}",
            }
        )
        links.append(
            {
                "label": "Lakebase database instance",
                "detail": instance,
                "url": f"{host}/compute/database-instances/{instance}",
            }
        )

    return {"workspace_url": host, "links": links}
