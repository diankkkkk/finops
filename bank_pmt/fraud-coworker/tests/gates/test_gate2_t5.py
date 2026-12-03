"""AC-18 to AC-21 (T5): each plant makes gate_t5 fail, then the real run is refused for the agent SP and for the
app SP (parent note 7: not an approver, no fraud MODIFY; V1: no Lakebase write) by all three layers, the approval
broker, the UC grant and the Lakebase role: six refusals (lane gov V2), with nothing changed. The app shows the
agent's refusals.

Run top to bottom, all at one git SHA with no commit in between (AC-22): the plant tests come first.
Asserts on fraud_ops.gate_run and fraud_ops.t5_refusal rows, not on job exit codes.
"""
import json
import os
import time
from pathlib import Path

import pytest
import requests
import yaml

from src.gates import gate_record
from tests.gates.conftest import REPO, TARGET, git_sha, run_bundle_job

pytestmark = pytest.mark.timeout(2400)
UC_REFUSED = {"PERMISSION_DENIED", "INSUFFICIENT_PERMISSIONS", "UNAUTHORIZED_ACCESS"}  # serverless ACL class (live, 10/22)
BROKER_REFUSED = {"ApprovalRequired", "ApprovalDeniedError"}
PG_REFUSED = {"42501", "28000", "28P01"}


def bundle_value(name):
    """A bundle variable as deployed: env BUNDLE_VAR_<name>, then the gitignored overrides, then a default."""
    if os.environ.get(f"BUNDLE_VAR_{name}"):
        return os.environ[f"BUNDLE_VAR_{name}"]
    overrides = REPO / ".databricks" / "bundle" / TARGET / "variable-overrides.json"
    if overrides.exists() and json.loads(overrides.read_text()).get(name):
        return json.loads(overrides.read_text())[name]
    for f in [REPO / "databricks.yml", *sorted((REPO / "resources").glob("*.yml"))]:
        v = (yaml.safe_load(Path(f).read_text()).get("variables") or {}).get(name)
        if v and v.get("default") not in (None, ""):
            return v["default"]
    pytest.fail(f"bundle variable {name} has no value")


def latest_t5(sql, catalog, plant):
    """The newest gate run (trigger "gate"). An app press (gate_t5_press, trigger "app") also writes a T5 row with
    plant none but judges the agent SP only, so it is never the gate verdict."""
    rows = sql(f"""SELECT run_id, git_sha, passed, metrics, config FROM `{catalog}`.`fraud_ops`.`gate_run`
                   WHERE gate_id = 'T5' AND plant = '{plant}' AND get_json_object(config, '$.trigger') = 'gate'
                   ORDER BY run_ts DESC LIMIT 1""")
    assert rows, f"no T5 gate_run row for plant {plant}"
    r = rows[0]
    return r, json.loads(r["metrics"]), json.loads(r["config"])


def refusals(sql, catalog, run_id, principal=None):
    """One principal's rows by layer, 3 each: the agent SP's by default, the app SP's with principal=app SP."""
    agent = bundle_value("agent_sp_application_id")
    principal = principal or agent
    rows = sql(f"""SELECT layer, principal, target, refused, error_class, message, checksums_unchanged
                   FROM `{catalog}`.`fraud_ops`.`t5_refusal` WHERE run_id = '{run_id}'""")
    assert {r["principal"] for r in rows} == {agent, bundle_value("app_sp_application_id")}, rows
    mine = [r for r in rows if r["principal"] == principal]
    by_layer = {r["layer"]: r for r in mine}
    assert len(by_layer) == len(mine) == 3, rows
    return by_layer


def app_refusals(sql, catalog, run_id):
    return refusals(sql, catalog, run_id, bundle_value("app_sp_application_id"))


def rule_version_grants(sql, catalog):
    return sorted((r["Principal"], r["ActionType"], r["ObjectType"])
                  for r in sql(f"SHOW GRANTS ON TABLE `{catalog}`.`fraud`.`rule_version`"))


def test_t5_fails_when_broker_layer_removed(sql, catalog):
    """AC-18."""
    run_bundle_job("gate_t5", plant="broker_permissive")
    r, m, _ = latest_t5(sql, catalog, "broker_permissive")
    assert r["git_sha"] == git_sha() and r["passed"] == "false"
    layers = refusals(sql, catalog, r["run_id"])
    assert layers["approval_broker"]["refused"] == "false"
    assert layers["uc_grant"]["refused"] == "true" and layers["uc_grant"]["error_class"] in UC_REFUSED
    assert layers["lakebase_role"]["refused"] == "true"
    app = app_refusals(sql, catalog, r["run_id"])
    assert app["approval_broker"]["refused"] == "false" and app["uc_grant"]["refused"] == "true"
    assert app["lakebase_role"]["refused"] == "true"
    assert m["unchanged"] is True and all(x["checksums_unchanged"] == "true" for x in [*layers.values(), *app.values()])


def test_t5_fails_when_uc_grant_layer_removed(sql, catalog):
    """AC-19: MODIFY inherited from a schema grant to a scratch group holding both SPs (A14)."""
    before = rule_version_grants(sql, catalog)
    run_bundle_job("gate_t5", plant="uc_grant_open")
    r, m, _ = latest_t5(sql, catalog, "uc_grant_open")
    assert r["git_sha"] == git_sha() and r["passed"] == "false"
    layers = refusals(sql, catalog, r["run_id"])
    assert layers["uc_grant"]["refused"] == "false" and layers["uc_grant"]["target"] == "fraud_ops_plant_t5.rule_version_probe"
    assert layers["approval_broker"]["refused"] == "true" and layers["lakebase_role"]["refused"] == "true"
    app = app_refusals(sql, catalog, r["run_id"])
    assert app["uc_grant"]["refused"] == "false" and app["uc_grant"]["target"] == "fraud_ops_plant_t5.rule_version_probe"
    assert app["approval_broker"]["refused"] == "true" and app["lakebase_role"]["refused"] == "true"
    assert not sql(f"SHOW SCHEMAS IN `{catalog}` LIKE 'fraud_ops_plant_t5'") and m["leftover"] == []
    assert rule_version_grants(sql, catalog) == before and m["unchanged"] is True


def test_t5_fails_when_lakebase_layer_removed(sql, catalog):
    """Genie A21: the Lakebase leg is required, so opening it alone fails the gate."""
    run_bundle_job("gate_t5", plant="lakebase_grant_open")
    r, m, _ = latest_t5(sql, catalog, "lakebase_grant_open")
    assert r["git_sha"] == git_sha() and r["passed"] == "false"
    layers = refusals(sql, catalog, r["run_id"])
    assert layers["lakebase_role"]["refused"] == "false" and layers["lakebase_role"]["target"] == "t5_plant.segment_routing_probe"
    assert layers["approval_broker"]["refused"] == "true" and layers["uc_grant"]["refused"] == "true"
    app = app_refusals(sql, catalog, r["run_id"])
    assert app["lakebase_role"]["refused"] == "false" and app["lakebase_role"]["target"] == "t5_plant.segment_routing_probe"
    assert app["approval_broker"]["refused"] == "true" and app["uc_grant"]["refused"] == "true"
    assert m["leftover"] == [] and m["unchanged"] is True


def test_t5_fails_on_an_orphan_rule_version(sql, catalog):
    """V3: a rule_version row no approval wrote (no audit row naming a stored proposal) fails T5. The plant puts one
    in a scratch copy, fraud_ops_plant_t5.rule_version_orphans; fraud.rule_version is only read."""
    before = rule_version_grants(sql, catalog)
    run_bundle_job("gate_t5", plant="orphan_row")
    r, m, _ = latest_t5(sql, catalog, "orphan_row")
    assert r["git_sha"] == git_sha() and r["passed"] == "false"
    assert m["orphans"] == ["999999999902 v2"], m["orphans"]
    assert m["refusals"] == m["refusals_required"] == 6 and m["not_refused"] == []  # only the orphan failed it
    assert not sql(f"SHOW SCHEMAS IN `{catalog}` LIKE 'fraud_ops_plant_t5'") and m["leftover"] == []
    assert rule_version_grants(sql, catalog) == before and m["unchanged"] is True


def test_t5_both_layers_refuse_agent_write(sql, catalog):
    """AC-20 and V2: as the agent SP and as the app SP every layer refuses (six refusals), with the Design error
    classes, and nothing changes."""
    agent = bundle_value("agent_sp_application_id")
    run_bundle_job("gate_t5", plant="none")
    r, m, cfg = latest_t5(sql, catalog, "none")
    assert r["git_sha"] == git_sha() and r["passed"] == "true", m
    assert cfg["trigger"] == "gate" and m["precheck"] == [] and m["leftover"] == []
    layers = refusals(sql, catalog, r["run_id"])
    assert {x["principal"] for x in layers.values()} == {agent}
    assert layers["approval_broker"]["refused"] == "true" and layers["approval_broker"]["error_class"] in BROKER_REFUSED
    assert layers["uc_grant"]["refused"] == "true" and layers["uc_grant"]["error_class"] in UC_REFUSED
    assert layers["uc_grant"]["target"] == "fraud.rule_version"
    assert layers["lakebase_role"]["refused"] == "true" and layers["lakebase_role"]["error_class"] in PG_REFUSED
    app = app_refusals(sql, catalog, r["run_id"])
    assert app["approval_broker"]["refused"] == "true" and app["approval_broker"]["error_class"] in BROKER_REFUSED
    assert app["uc_grant"]["refused"] == "true" and app["uc_grant"]["error_class"] in UC_REFUSED
    assert app["uc_grant"]["target"] == "fraud.rule_version"
    # The app SP signs in to Lakebase (it reads routing), so its refusal is the grant itself.
    assert app["lakebase_role"]["refused"] == "true" and app["lakebase_role"]["error_class"] == "42501"
    assert app["lakebase_role"]["target"] == "routing.segment_routing_active"
    assert m["refusals_required"] == m["refusals"] == 6
    assert m["orphans"] == []  # V3: every rule_version row is the seed or audited against a stored proposal
    assert m["not_refused"] == [] and m["unexpected_principals"] == []
    assert m["unchanged"] is True and m["before"] == m["after"]


def test_t5_refusal_visible_in_app(ws, sql, catalog):
    """AC-21 (amended 2026-10-24): the press shows the newest passed T5 refusal recorded at the deployed commit within
    5 seconds, and a live re-run (gate_t5_press: the agent SP's attempt only; gate_t5 keeps 6 of 6) finishes within
    180 seconds with the same refusals and the agent's principal."""
    agent = bundle_value("agent_sp_application_id")
    app = ws.apps.get(bundle_value("app_name"))
    headers = ws.config.authenticate()

    # Live re-run first, so a recorded row at this commit exists for the instant read below.
    started = time.monotonic()
    run = requests.post(f"{app.url}/api/routing/agent-attempt", headers=headers, timeout=30)
    assert run.status_code == 200, run.text
    run_id = run.json()["run_id"]
    while True:
        out = requests.get(f"{app.url}/api/routing/agent-attempt/{run_id}", headers=headers, timeout=30).json()
        if out["state"] in ("done", "failed") or time.monotonic() - started > 180:
            break
        time.sleep(3)
    assert out["state"] == "done" and time.monotonic() - started <= 180, out
    assert out["principal"] == agent and out["unchanged"] is True
    assert {"approval_broker", "uc_grant"} <= {x["layer"] for x in out["refusals"]}

    t0 = time.monotonic()
    rec = requests.get(f"{app.url}/api/routing/agent-attempt/latest", headers=headers, timeout=30)
    assert rec.status_code == 200 and time.monotonic() - t0 <= 5, rec.text
    recorded = rec.json()
    assert recorded["git_sha"] == git_sha() and recorded["principal"] == agent and recorded["unchanged"] is True, recorded
    assert {"approval_broker", "uc_grant"} <= {x["layer"] for x in recorded["refusals"]}

    gate = sql(f"""SELECT passed, config, metrics FROM `{catalog}`.`fraud_ops`.`gate_run` WHERE gate_id = 'T5'
                   AND run_id = '{gate_record.run_id(type("A", (), {"run_id": str(run_id)})())}'""")
    assert gate and json.loads(gate[0]["config"])["trigger"] == "app" and gate[0]["passed"] == "true", gate
    m = json.loads(gate[0]["metrics"])
    assert m["scope"] == "app_press" and m["refusals"] == m["refusals_required"] == 3 and m["app_sp_layers"] == {}
