"""Resolve the active Databricks workspace host + user from the SDK config.

Keeps the train / deploy scripts free of any hardcoded workspace URL or
`/Users/<email>` path — everything derives from whatever profile / DATABRICKS_*
env the script is run with, e.g.:

    DATABRICKS_CONFIG_PROFILE=<your-profile> uv run python scripts/train_nco_model.py
"""

from __future__ import annotations

import os

from databricks.sdk import WorkspaceClient


def workspace_host(ws: WorkspaceClient | None = None) -> str:
    """Full https host of the active workspace (e.g. https://<ws>.cloud.databricks.com).

    Falls back to the DATABRICKS_HOST env var, then to an empty string so callers
    still render a (relative) path rather than a hardcoded workspace.
    """
    ws = ws or WorkspaceClient()
    host = (ws.config.host or os.environ.get("DATABRICKS_HOST") or "").rstrip("/")
    return host


def user_email(ws: WorkspaceClient | None = None) -> str:
    """Email / user_name of the caller — used to build the /Users/<email> home path."""
    ws = ws or WorkspaceClient()
    return ws.current_user.me().user_name


def experiment_root(ws: WorkspaceClient | None = None) -> str:
    """`/Users/<email>` workspace home folder for MLflow experiments."""
    return f"/Users/{user_email(ws)}"
