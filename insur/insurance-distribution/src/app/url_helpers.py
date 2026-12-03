"""Slash-agnostic URL construction helpers for the Databricks app."""


def normalize_base_url(raw: str) -> str:
    """Return a properly-schemed, slash-stripped base URL.

    Handles all three runtime forms:
    - bare hostname: <workspace-host>
    - https://host/ (trailing slash stripped)
    - https://host  (returned unchanged)
    """
    url = (raw or '').rstrip('/')
    if not (url.startswith('http://') or url.startswith('https://')):
        url = f'https://{url}'
    return url


def build_dashboard_embed_url(host: str, dashboard_id: str, workspace_id: str = '') -> str:
    """Return the embed URL for a Databricks dashboard.

    Normalises *host* so it works correctly whether the env var carries
    a trailing slash or not:
        https://<workspace-host>/   ─► .../embed/...
        https://<workspace-host>    ─► .../embed/...
    """
    host = host.rstrip('/')
    base = f"{host}/embed/dashboardsv3/{dashboard_id}"
    return f"{base}?o={workspace_id}" if workspace_id else base
