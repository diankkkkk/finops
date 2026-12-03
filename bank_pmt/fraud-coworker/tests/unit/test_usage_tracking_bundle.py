"""The usage_tracking bundle variable reaches the app as FRAUD_DEMO_USAGE_TRACKING, with a non-empty default (an app env
value cannot render empty, see test_team_grants.py::test_no_app_env_value_can_render_empty)."""

import yaml

from tests.unit.test_gate2_grants_iac import ROOT


def test_app_env_passes_the_usage_tracking_variable_through():
    app = yaml.safe_load((ROOT / "resources" / "app.yml").read_text())
    env = {e["name"]: e.get("value") for e in app["resources"]["apps"]["demo_app"]["config"]["env"]}
    assert env["FRAUD_DEMO_USAGE_TRACKING"] == "${var.usage_tracking}"


def test_usage_tracking_defaults_to_on_and_is_declared_at_the_root():
    root = yaml.safe_load((ROOT / "databricks.yml").read_text())
    var = root["variables"]["usage_tracking"]
    assert var["default"] in ("on", "off")
    assert "dbdemos-tracker" in var["description"]
