"""AC-1 (gate 2, FR-1, D14): the app is in the root bundle, and the separate apx bundle
app/databricks.yml is gone (it shared the bundle name and root path, so deploying it
deleted gate 1's jobs and endpoint).

The app env must name every variable the live startup requires (app/.../live/startup.py
REQUIRED_ENV), or the deployed app fails fast at startup. No file names the catalog outside the
databricks.yml variables (test_bundle.py scans databricks.yml, resources/ and src/; this adds app/).

Targets: `disputes` is home from 2026-10-21 and `demo` is the frozen fallback (parent notes, Spencer),
so the bundle validates on both. The PRD's single `demo` target predates the move.
"""
import ast
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "app"
DEMO_CATALOG = "fraud_false_decline_demo_catalog"
STARTUP = APP / "src" / "fraud_false_decline_demo" / "backend" / "live" / "startup.py"
APP_SCANNED_SUFFIXES = {".py", ".sql", ".yml", ".yaml", ".json", ".toml", ".ts", ".tsx"}
SKIP_DIRS = {"node_modules", ".venv", ".build", "__dist__", "__pycache__", "dist"}

USER_API_SCOPES = ["sql", "catalog.catalogs:read", "catalog.schemas:read", "catalog.tables:read", "dashboards.genie",  # Genie Ask panel (G1, 2026-10-22)
                   "postgres"]  # the approver's OBO Lakebase credential (gov V1, 2026-10-22)
# (resource type, the bundle reference or value it points at, permission)
APP_RESOURCES = {
    ("sql_warehouse", "${var.sql_warehouse_id}", "CAN_USE"),
    ("serving_endpoint", "${resources.model_serving_endpoints.scoring.name}", "CAN_QUERY"),
    ("job", "${resources.jobs.feed_simulator.id}", "CAN_MANAGE_RUN"),
    ("job", "${resources.jobs.portfolio_agent.id}", "CAN_MANAGE_RUN"),
    ("job", "${resources.jobs.gate_t5_press.id}", "CAN_MANAGE_RUN"),  # AC-21 press; never the full gate_t5
    ("job", "${resources.jobs.demo_reset.id}", "CAN_VIEW"),  # Reset the demo: the app reads its runs, never starts one (10/24)
    ("postgres", "projects/${var.lakebase_project_id}/branches/production/databases/fraud-online", "CAN_CONNECT_AND_CREATE"),
}
GATE2_VARIABLES = {
    "sql_warehouse_id": None,
    "app_name": "fraud-false-decline-demo",
    "agent_sp_application_id": None,
    "approvers_group": "fraud-demo-approvers",
    "llm_heavy_endpoint": "databricks-claude-sonnet-5-5",
    "llm_fast_endpoint": "databricks-claude-haiku-5-5",
    "agent_schedule_pause_status": "UNPAUSED",
    "feed_tps": "1.0",
    "feed_hero_every": "15",
    "feed_decline_every": "5",
}


def load(path):
    return yaml.safe_load(path.read_text())


def the_app():
    apps = load(ROOT / "resources" / "app.yml")["resources"]["apps"]
    assert list(apps) == ["demo_app"], apps
    return apps["demo_app"]


def required_env():
    """REQUIRED_ENV names from the app's live startup, read without importing the app package."""
    for node in ast.walk(ast.parse(STARTUP.read_text())):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "REQUIRED_ENV" for t in node.targets):
            return {name for name, _ in ast.literal_eval(node.value)}
    raise AssertionError("REQUIRED_ENV not found in live/startup.py")


def resource_ref(res):
    kind = next(k for k in res if k not in ("name", "description"))
    body = res[kind]
    ref = body.get("id") or body.get("name") or body.get("database")
    return kind, ref, body["permission"]


# (target, CLI profile) pairs the bundle must validate on.
TARGETS = [("disputes", "disputes-demo"), ("demo", "fraud-demo")]


# One `bundle validate` per target, each allowed 120 s: validate takes 25 s at host load 25,
# so the global 60 s pytest timeout killed the test with no assertion failed.
@pytest.mark.timeout(120 * len(TARGETS) + 30)
def test_single_demo_target_with_app_and_no_app_bundle():
    root = load(ROOT / "databricks.yml")
    assert sorted(root["targets"]) == sorted(["dev", "governed", *(t for t, _ in TARGETS)])
    # The app is declared once, at the top level, never per target. governed sets only the
    # permissions on it (governed creates its own app, fraud-desk-governed, with the three demo groups).
    assert all("apps" not in (root["targets"][t].get("resources") or {}) for t, _ in TARGETS)
    for t in ("governed",):
        apps = (root["targets"][t].get("resources") or {}).get("apps") or {}
        assert all(set(a) == {"permissions"} for a in apps.values()), (t, apps)
    assert "resources/*.yml" in root["include"]
    for name, default in GATE2_VARIABLES.items():
        assert name in root["variables"], name
        assert root["variables"][name].get("default") == default, name

    # The apx bundle is gone, and no other bundle root exists anywhere in the repo.
    assert not (APP / "databricks.yml").exists()
    bundles = [p.relative_to(ROOT).as_posix() for p in ROOT.rglob("databricks.y*ml")
               if not SKIP_DIRS & set(p.relative_to(ROOT).parts)]
    assert bundles == ["databricks.yml"], bundles

    # The app deploys the apx build output, built (with the kit wheel staged) by the root bundle.
    assert root["artifacts"]["app"]["path"] == "./app"
    assert root["artifacts"]["app"]["build"] == "apx build && uv run python scripts/stage_vendor.py"
    assert "app/.build/**" in root["sync"]["include"]

    app = the_app()
    assert app["name"] == "${var.app_name}"
    assert app["source_code_path"] == "../app/.build"
    assert app["user_api_scopes"] == USER_API_SCOPES
    assert {resource_ref(r) for r in app["resources"]} == APP_RESOURCES
    assert len(app["resources"]) == len(APP_RESOURCES)

    env = {e["name"]: e for e in app["config"]["env"]}
    # Data mode is a variable (a target may override it to mock); its default is live.
    assert env["FRAUD_DEMO_DATA"]["value"] == "${var.app_data_mode}"
    assert load(ROOT / "databricks.yml")["variables"]["app_data_mode"]["default"] == "live"
    assert env["FRAUD_DEMO_CATALOG"]["value"] == "${var.catalog}"
    missing = required_env() - set(env)
    assert not missing, f"the app env does not set what live startup requires: {sorted(missing)}"
    assert "FRAUD_DEMO_PLANT" not in env  # NFR-4
    resource_names = {r["name"] for r in app["resources"]}
    assert {e["value_from"] for e in env.values() if "value_from" in e} <= resource_names
    assert app["config"]["command"][:2] == ["uvicorn", "fraud_false_decline_demo.backend.app:app"]
    # Approvers and readers (C16, Marc) open the app; nobody else is granted on it.
    # CS-10 (Spencer 2026-10-23): the auditors account group can open the app; its grants are SELECT only.
    assert app["permissions"] == [{"group_name": "${var.approvers_group}", "level": "CAN_USE"},
                                  {"group_name": "${var.readers_group}", "level": "CAN_USE"},
                                  {"group_name": "fraud-demo-auditors", "level": "CAN_USE"}]

    if shutil.which("databricks") is None:
        pytest.skip("databricks CLI not installed; YAML checks passed")
    # validate checks that source_code_path exists but does not run the artifact build (deploy does).
    (APP / ".build").mkdir(exist_ok=True)
    from tests.unit._bundle_validate import validate

    for target, profile in TARGETS:
        ok, out, skipped = validate(ROOT, target, profile)
        if skipped:
            print("SKIPPED " + skipped)
        assert ok, f"{target}: {out}"


def test_the_app_sp_cannot_start_demo_reset_it_only_reads_its_runs():
    """Reset the demo (10/24): the app SP cannot start demo_reset. An approver's press writes fraud_ops.demo_reset_request, and the
    job's table-update trigger starts the run (https://docs.databricks.com/aws/en/jobs/trigger-table-update). The app holds
    CAN_VIEW on the job, in the app resources and on the job, and no other level."""
    reset = load(ROOT / "resources" / "jobs_demo.yml")["resources"]["jobs"]["demo_reset"]
    job_grants = [(p["service_principal_name"], p["level"]) for p in reset.get("permissions", [])]
    assert job_grants == [("${var.app_sp_application_id}", "CAN_VIEW")]
    app_levels = [r["job"]["permission"] for r in the_app()["resources"]
                  if r.get("job", {}).get("id") == "${resources.jobs.demo_reset.id}"]
    assert app_levels == ["CAN_VIEW"] and "CAN_MANAGE_RUN" not in app_levels
    trigger = reset["trigger"]
    assert trigger["pause_status"] == "UNPAUSED"
    assert trigger["table_update"]["table_names"] == ["${var.catalog}.fraud_ops.demo_reset_request"]
    assert trigger["table_update"]["condition"] == "ANY_UPDATED"
    assert trigger["table_update"]["min_time_between_triggers_seconds"] >= 60  # the API minimum
    assert "wait_after_last_change_seconds" not in trigger["table_update"]


def test_app_has_no_catalog_literal():
    hits = []
    for path in sorted(APP.rglob("*")):
        rel = path.relative_to(ROOT)
        if not path.is_file() or path.suffix not in APP_SCANNED_SUFFIXES or SKIP_DIRS & set(rel.parts):
            continue
        if DEMO_CATALOG in path.read_text(errors="ignore"):
            hits.append(rel.as_posix())
    assert hits == []

