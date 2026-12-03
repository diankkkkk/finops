"""Where the app's real Databricks assets are, for the provenance chips' links and the account menu's list.

The workspace host comes from the runtime, never from code or a build variable: Databricks Apps sets DATABRICKS_HOST
for the app, and the host changes when the demo migrates. Mock data reads no real asset, so mock serves no host, no
chip links and an empty link list. Ids and names come from the same environment the live startup reads (FRAUD_DEMO_*,
DATABRICKS_WAREHOUSE_ID, LAKEBASE_ENDPOINT). A value that is unset, empty or a placeholder (`pending-*`, `off`) is left
out, never guessed.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from urllib.parse import quote

from .models import AssetKind, AssetLink, AssetsOut

_PROJECT = re.compile(r"^projects/([^/]+)/")
_NOT_SET = ("", "off", "none", "null")
JOB_LABELS = (
    ("feed", "Feed simulator job"),
    ("agent", "Portfolio agent job"),
    ("t5", "Refusal check job"),
    ("reset", "Demo reset job"),
)


def workspace_host(env: Mapping[str, str]) -> str | None:
    """The workspace URL the runtime was given, with a scheme and no trailing slash. None when it is not set."""
    raw = (env.get("DATABRICKS_HOST") or "").strip().rstrip("/")
    if not raw:
        return None
    return raw if raw.startswith(("https://", "http://")) else f"https://{raw}"


def usable(raw: str | None) -> str | None:
    """The configured value, or None when it is unset, empty, or a placeholder (`pending-*`, `off`)."""
    value = (raw or "").strip()
    if value.lower() in _NOT_SET or value.lower().startswith("pending"):
        return None
    return value


def build_links(
    host: str | None,
    *,
    catalog: str | None,
    scoring_endpoint: str | None,
    genie_space_id: str | None,
    warehouse_id: str | None,
    lakebase_project_id: str | None,
    job_ids: Mapping[str, int],
) -> list[AssetLink]:
    """The Databricks pages for what the demo runs on, on the workspace host. Empty when there is no host."""
    if not host:
        return []
    links: list[AssetLink] = []

    def add(label: str, kind: AssetKind, path: str) -> None:
        links.append(AssetLink(label=label, kind=kind, url=f"{host}{path}"))

    def part(value: str) -> str:
        return quote(value, safe="")

    if genie_space_id:
        add("Genie space", "genie", f"/genie/rooms/{part(genie_space_id)}")
    if scoring_endpoint:
        add("Scoring endpoint", "serving_endpoint", f"/ml/endpoints/{part(scoring_endpoint)}")
    if catalog:
        add("Catalog", "catalog", f"/explore/data/{part(catalog)}")
    if warehouse_id:
        add("SQL warehouse", "warehouse", f"/sql/warehouses/{part(warehouse_id)}")
    if lakebase_project_id:
        add("Lakebase project", "lakebase", f"/lakebase/projects/{part(lakebase_project_id)}")
    for key, label in JOB_LABELS:
        if key in job_ids:
            add(label, "job", f"/jobs/{int(job_ids[key])}")
    return links


def asset_links(env: Mapping[str, str], data_mode: str) -> AssetsOut:
    """The served asset map. The host is set only in live mode; catalog and ids are config, present in either mode."""
    host = workspace_host(env) if data_mode == "live" else None
    match = _PROJECT.match(env.get("LAKEBASE_ENDPOINT") or "")
    jobs = {name: int(env[var]) for name, var in (
        ("feed", "FRAUD_DEMO_FEED_JOB_ID"), ("agent", "FRAUD_DEMO_AGENT_JOB_ID"),
        ("t5", "FRAUD_DEMO_T5_JOB_ID"), ("reset", "FRAUD_DEMO_RESET_JOB_ID"),
    ) if (usable(env.get(var)) or "").isdigit()}
    catalog = usable(env.get("FRAUD_DEMO_CATALOG"))
    scoring_endpoint = usable(env.get("FRAUD_DEMO_SCORING_ENDPOINT"))
    genie_space_id = usable(env.get("FRAUD_DEMO_GENIE_SPACE"))
    warehouse_id = usable(env.get("DATABRICKS_WAREHOUSE_ID"))
    lakebase_project_id = match.group(1) if match else None
    return AssetsOut(
        workspace_host=host,
        catalog=catalog,
        scoring_endpoint=scoring_endpoint,
        genie_space_id=genie_space_id,
        lakebase_project_id=lakebase_project_id,
        job_ids=jobs,
        links=build_links(
            host, catalog=catalog, scoring_endpoint=scoring_endpoint, genie_space_id=genie_space_id,
            warehouse_id=warehouse_id, lakebase_project_id=lakebase_project_id, job_ids=jobs,
        ),
    )
