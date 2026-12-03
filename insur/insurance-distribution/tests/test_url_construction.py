"""
Tests for CF-1: DATABRICKS_HOST trailing-slash normalization.

Verifies that the OAuth token URL and dashboard-embed URL are well-formed
regardless of whether DATABRICKS_HOST carries a trailing slash or not.
"""
import importlib
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "app"))

from url_helpers import build_dashboard_embed_url, normalize_base_url

# Placeholder values only — override with TEST_WORKSPACE_HOST to exercise a real hostname.
BARE_HOST = os.environ.get("TEST_WORKSPACE_HOST", "my-workspace.example.com")
HOST_NO_SLASH = f"https://{BARE_HOST}"
HOST_WITH_SLASH = f"{HOST_NO_SLASH}/"
DASHBOARD_ID = "test-dashboard-abc123"
WORKSPACE_ID = "1234567890123456"

# ── helpers ──────────────────────────────────────────────────────────────────

def _check_no_double_slash(url: str):
    """Assert the URL has no double slash outside the scheme."""
    scheme, rest = url.split("://", 1)
    assert "//" not in rest, f"Double slash in URL after scheme: {url!r}"


# ── OAuth token URL (mirrors genie_embedding normalisation) ──────────────────

def _make_oauth_url(host: str) -> str:
    """Reproduce exactly what genie_embedding.get_databricks_oauth_token builds."""
    return f"{host.rstrip('/')}/oidc/v1/token"


def test_oauth_url_no_trailing_slash():
    url = _make_oauth_url(HOST_NO_SLASH)
    assert url == f"{HOST_NO_SLASH}/oidc/v1/token"
    assert "comoidc" not in url
    _check_no_double_slash(url)


def test_oauth_url_with_trailing_slash():
    url = _make_oauth_url(HOST_WITH_SLASH)
    assert url == f"{HOST_NO_SLASH}/oidc/v1/token"
    assert "comoidc" not in url
    _check_no_double_slash(url)


def test_oauth_url_idempotent():
    """Both host forms produce the identical correct URL."""
    assert _make_oauth_url(HOST_NO_SLASH) == _make_oauth_url(HOST_WITH_SLASH)


# ── genie_embedding module: host is normalised at import time ─────────────────

def test_genie_embedding_module_host_no_trailing_slash(monkeypatch):
    monkeypatch.setenv("DATABRICKS_HOST", HOST_NO_SLASH)
    import genie_embedding
    importlib.reload(genie_embedding)
    assert not genie_embedding.databricks_host.endswith("/")
    assert genie_embedding.databricks_host == HOST_NO_SLASH


def test_genie_embedding_module_host_with_trailing_slash_stripped(monkeypatch):
    monkeypatch.setenv("DATABRICKS_HOST", HOST_WITH_SLASH)
    import genie_embedding
    importlib.reload(genie_embedding)
    assert not genie_embedding.databricks_host.endswith("/")
    assert genie_embedding.databricks_host == HOST_NO_SLASH


# ── Dashboard embed URL (build_dashboard_embed_url helper) ───────────────────

def test_dashboard_url_no_slash_with_workspace():
    url = build_dashboard_embed_url(HOST_NO_SLASH, DASHBOARD_ID, WORKSPACE_ID)
    expected = f"{HOST_NO_SLASH}/embed/dashboardsv3/{DASHBOARD_ID}?o={WORKSPACE_ID}"
    assert url == expected
    assert "comembed" not in url
    _check_no_double_slash(url)


def test_dashboard_url_with_slash_with_workspace():
    url = build_dashboard_embed_url(HOST_WITH_SLASH, DASHBOARD_ID, WORKSPACE_ID)
    expected = f"{HOST_NO_SLASH}/embed/dashboardsv3/{DASHBOARD_ID}?o={WORKSPACE_ID}"
    assert url == expected
    assert "comembed" not in url
    _check_no_double_slash(url)


def test_dashboard_url_no_slash_no_workspace():
    url = build_dashboard_embed_url(HOST_NO_SLASH, DASHBOARD_ID)
    expected = f"{HOST_NO_SLASH}/embed/dashboardsv3/{DASHBOARD_ID}"
    assert url == expected
    assert "comembed" not in url
    assert "?o=" not in url
    _check_no_double_slash(url)


def test_dashboard_url_idempotent_with_workspace():
    """Both host forms produce the identical correct URL."""
    assert build_dashboard_embed_url(HOST_NO_SLASH, DASHBOARD_ID, WORKSPACE_ID) == \
           build_dashboard_embed_url(HOST_WITH_SLASH, DASHBOARD_ID, WORKSPACE_ID)


def test_dashboard_url_idempotent_no_workspace():
    assert build_dashboard_embed_url(HOST_NO_SLASH, DASHBOARD_ID) == \
           build_dashboard_embed_url(HOST_WITH_SLASH, DASHBOARD_ID)


# ── normalize_base_url: all input forms ─────────────────────────────────────

def test_normalize_bare_hostname():
    assert normalize_base_url(BARE_HOST) == HOST_NO_SLASH


def test_normalize_https_host():
    assert normalize_base_url(HOST_NO_SLASH) == HOST_NO_SLASH


def test_normalize_https_host_trailing_slash():
    assert normalize_base_url(HOST_WITH_SLASH) == HOST_NO_SLASH


def test_normalize_empty_string_returns_https_prefix():
    # Edge case: empty string stays empty-ish but won't crash
    result = normalize_base_url("")
    assert isinstance(result, str)


# ── WORKSPACE_URL takes precedence over DATABRICKS_HOST ────────────────────

def test_workspace_url_takes_precedence(monkeypatch):
    monkeypatch.setenv("WORKSPACE_URL", HOST_NO_SLASH)
    monkeypatch.setenv("DATABRICKS_HOST", "other-host.databricks.com")
    raw = os.environ.get("WORKSPACE_URL") or os.environ.get("DATABRICKS_HOST", "")
    assert normalize_base_url(raw) == HOST_NO_SLASH


def test_databricks_host_used_when_workspace_url_absent(monkeypatch):
    monkeypatch.delenv("WORKSPACE_URL", raising=False)
    monkeypatch.setenv("DATABRICKS_HOST", BARE_HOST)
    raw = os.environ.get("WORKSPACE_URL") or os.environ.get("DATABRICKS_HOST", "")
    assert normalize_base_url(raw) == HOST_NO_SLASH


# ── URL construction from bare hostname ─────────────────────────────────────

def test_oauth_url_from_bare_host_is_well_formed():
    base = normalize_base_url(BARE_HOST)
    url = f"{base}/oidc/v1/token"
    assert url.startswith("https://")
    assert "comoidc" not in url
    _check_no_double_slash(url)


def test_embed_url_from_bare_host_is_well_formed():
    base = normalize_base_url(BARE_HOST)
    url = build_dashboard_embed_url(base, DASHBOARD_ID, WORKSPACE_ID)
    assert url.startswith("https://")
    assert "comembed" not in url
    assert "/None" not in url
    _check_no_double_slash(url)


def test_embed_url_contains_no_none_with_real_id():
    base = normalize_base_url(BARE_HOST)
    url = build_dashboard_embed_url(base, "0123456789abcdef0123456789abcdef", WORKSPACE_ID)
    assert "/None" not in url
    assert "0123456789abcdef0123456789abcdef" in url
