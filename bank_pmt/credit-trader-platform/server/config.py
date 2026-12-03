"""Dual-mode auth + workspace config.

Local dev: uses Databricks CLI profile (DATABRICKS_PROFILE env var, default 'fe-vm-rbc').
Databricks Apps runtime: auto-injected service principal credentials.
"""
from __future__ import annotations

import os
from databricks.sdk import WorkspaceClient

IS_DATABRICKS_APP = bool(os.environ.get("DATABRICKS_APP_NAME"))

SERVING_ENDPOINT = os.environ.get("SERVING_ENDPOINT", "databricks-claude-sonnet-4-5")


def get_workspace_client() -> WorkspaceClient:
    if IS_DATABRICKS_APP:
        return WorkspaceClient()
    profile = os.environ.get("DATABRICKS_PROFILE", "fe-vm-rbc")
    return WorkspaceClient(profile=profile)


def get_oauth_token() -> str:
    w = get_workspace_client()
    headers = w.config.authenticate()
    return headers["Authorization"].replace("Bearer ", "")


def get_workspace_host() -> str:
    if IS_DATABRICKS_APP:
        host = os.environ.get("DATABRICKS_HOST", "")
        if host and not host.startswith("http"):
            host = f"https://{host}"
        return host
    return get_workspace_client().config.host


def fq(table: str) -> str:
    """No-op qualifier — Postgres tables live unqualified in the configured DB."""
    return table


# Each non-head persona is scoped to a single trader's book for the demo.
TRADER_BY_PERSONA: dict[str, str | None] = {
    "head_of_credit": None,
    "credit_trader": "Sarah M.",
    "credit_sales": "Marcus T.",
}


def trader_filter(persona: str | None, table_alias: str = "") -> tuple[str, dict]:
    """Return ('AND <alias>trader_name = %(persona_trader)s', {...}) for personas
    that map to a single trader; ('', {}) for head_of_credit / unknown.
    """
    trader = TRADER_BY_PERSONA.get((persona or "").lower())
    if not trader:
        return ("", {})
    prefix = f"{table_alias}." if table_alias else ""
    return (
        f"AND {prefix}trader_name = %(persona_trader)s",
        {"persona_trader": trader},
    )
