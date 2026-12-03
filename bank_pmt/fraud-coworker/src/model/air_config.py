"""AI Runtime trainer settings that need no workspace-specific value in the repo (FINS Demo Gateway, 10/27)."""


def default_warehouse_id() -> str:
    """The workspace's serverless SQL warehouse (a running one first), so no workspace-specific id lives in the repo."""
    from databricks.sdk import WorkspaceClient

    whs = [w for w in WorkspaceClient().warehouses.list() if w.enable_serverless_compute]
    if not whs:
        raise SystemExit("no serverless SQL warehouse visible to this identity; pass --warehouse-id")
    whs.sort(key=lambda w: (str(w.state) != "State.RUNNING", w.name or ""))
    return whs[0].id
