"""Resolve the app's dedicated SQL warehouse — fail-loud on misconfiguration.

The warehouse is load-bearing: the conversational agent binds its UC function tools through it
(UCFunctionToolkit) and the doc/reference reads run on it. A silent fallback would leave the agent
running without sanctions/PEP screening and the user seeing broken behaviour with no error — so a
missing/unresolvable warehouse raises.
"""
from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

_cached_warehouse_id: str | None = None


def get_configured_warehouse_id() -> str:
    """Return the configured SQL warehouse ID, or raise.

    Resolution order:
      1. ``DATABRICKS_WAREHOUSE_ID`` when explicitly injected.
      2. Resolve ``DATABRICKS_WAREHOUSE_NAME`` via the SQL Warehouses API.

    Raises ``RuntimeError`` if neither is set or the name cannot be resolved.
    """
    explicit_id = os.environ.get("DATABRICKS_WAREHOUSE_ID", "").strip()
    if explicit_id:
        return explicit_id

    global _cached_warehouse_id
    if _cached_warehouse_id:
        return _cached_warehouse_id

    warehouse_name = os.environ.get("DATABRICKS_WAREHOUSE_NAME", "").strip()
    if not warehouse_name:
        raise RuntimeError(
            "A dedicated SQL warehouse is required. "
            "Set DATABRICKS_WAREHOUSE_ID or DATABRICKS_WAREHOUSE_NAME."
        )

    from databricks.sdk import WorkspaceClient

    ws = WorkspaceClient()
    response: dict[str, Any] = ws.api_client.do("GET", "/api/2.0/sql/warehouses")
    # Match the configured name OR a DABs dev-mode-prefixed variant ("[dev <user>] <name>"): a bundle
    # names its warehouse <name> on production targets but prefixes it on `mode: development`, so an
    # exact match would fail on dev. Endswith(name) matches both without hardcoding the prefix, and is
    # target-agnostic — the deploy works on dev and afc unchanged. (Bundle ${resources...} refs do NOT
    # resolve in an app's config.env, and a bound sql_warehouse resource does not inject
    # DATABRICKS_WAREHOUSE_ID, so resolving by name is the reliable path.)
    candidates = []
    for warehouse in response.get("warehouses", []):
        nm = warehouse.get("name") or ""
        if nm == warehouse_name or nm.endswith(f"] {warehouse_name}"):
            wid = warehouse.get("id") or warehouse.get("warehouse_id") or warehouse.get("endpoint_id")
            if wid:
                candidates.append((nm, str(wid)))
    if len(candidates) == 1:
        _cached_warehouse_id = candidates[0][1]
        os.environ["DATABRICKS_WAREHOUSE_ID"] = _cached_warehouse_id
        logger.info("Resolved SQL warehouse %r -> %s", candidates[0][0], _cached_warehouse_id)
        return _cached_warehouse_id

    if len(candidates) > 1:
        raise RuntimeError(
            f"Ambiguous SQL warehouse name {warehouse_name!r} — matched {[c[0] for c in candidates]}. "
            "Set DATABRICKS_WAREHOUSE_ID explicitly.")
    raise RuntimeError(
        f"Could not resolve SQL warehouse named {warehouse_name!r} (or a '[dev …] {warehouse_name}' "
        "variant). Ensure the dedicated app warehouse exists and is attached to the app.")
