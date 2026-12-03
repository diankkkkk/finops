import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "app"))
import importlib

def test_genie_space_id_from_env(monkeypatch):
    monkeypatch.setenv("DATABRICKS_GENIE_SPACE_ID_CAP", "space-cap-123")
    import genie_embedding
    importlib.reload(genie_embedding)
    assert genie_embedding.get_genie_space_id("cap") == "space-cap-123"

def test_genie_space_id_no_hardcoded_fallback(monkeypatch):
    monkeypatch.delenv("DATABRICKS_GENIE_SPACE_ID_NCAP", raising=False)
    import genie_embedding
    importlib.reload(genie_embedding)
    assert genie_embedding.get_genie_space_id("ncap") in (None, "")

def test_no_hardcoded_workspace_values_in_source():
    """Hosts, warehouse IDs and resource IDs must come from the bundle (env vars), not app code."""
    import re
    src = os.path.join(os.path.dirname(__file__), "..", "src", "app")
    patterns = {
        "workspace host": re.compile(r"[a-z0-9-]+\.(cloud\.databricks\.com|azuredatabricks\.net|gcp\.databricks\.com)"),
        "app URL": re.compile(r"databricksapps\.com"),
        "warehouse/workspace ID": re.compile(r"['\"][0-9a-f]{16}['\"]"),
        "dashboard/Genie ID": re.compile(r"\b01[ef][0-9a-f]{29}\b"),
        "user path": re.compile(r"/Users/[^/\s'\"]+@"),
    }
    for f in ("app.py", "genie_embedding.py", "dashboard_embedding.py", "url_helpers.py", "config/queries.py", "queries.yaml"):
        text = open(os.path.join(src, f)).read()
        for name, rx in patterns.items():
            assert not rx.search(text), f"{f}: hardcoded {name}: {rx.search(text).group(0)}"
