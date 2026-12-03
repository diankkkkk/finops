"""AC-2: the bundle validates, has the targets `demo` and `disputes`, and no catalog is hard-coded.

`disputes` (fevm-disputes-demo) is the home from 2026-10-21 (Spencer); `demo` is the old workspace.
Only `disputes` owns the UC schemas and the volume (moved from `demo` 2026-10-21), so one bundle state owns each UC object.

The catalog literal may appear only as the default of the `catalog` and `catalog_guard`
variables in databricks.yml. The upstream DDL catalog `payments_fintech_ecm` may appear
only in src/schema/vendor_ddl.py, as the source side of the rewrite to ${catalog}.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
DEMO_CATALOG = "fraud_false_decline_demo_catalog"
UPSTREAM_CATALOG = "payments_fintech_ecm"
SCANNED_SUFFIXES = {".py", ".sql", ".yml", ".yaml", ".json", ".toml"}

# A catalog named in SQL by a literal instead of ${catalog} / {catalog} / a parameter.
# `GRANT USE CATALOG ON CATALOG ${catalog}` names the privilege, not a catalog: `ON` is not a catalog literal.
LITERAL_CATALOG_SQL = re.compile(r"\b(?:USE\s+CATALOG|CREATE\s+CATALOG(?:\s+IF\s+NOT\s+EXISTS)?)\s+`?(?![${])(?!ON\b)[A-Za-z_]\w*", re.I)
OTHER_KNOWN_CATALOGS = re.compile(r"\b(?:hive_metastore|samples)\.\w+")


def scanned_files():
    files = [ROOT / "databricks.yml", *sorted((ROOT / "resources").glob("*.yml"))]
    files += [p for p in sorted((ROOT / "src").rglob("*")) if p.is_file() and p.suffix in SCANNED_SUFFIXES]
    return files


def bundle_without_variable_defaults(text):
    doc = yaml.safe_load(text)
    for name in ("catalog", "catalog_guard"):
        assert doc["variables"][name]["default"] == DEMO_CATALOG
        doc["variables"][name]["default"] = "<checked>"
    return yaml.safe_dump(doc)


@pytest.mark.timeout(150)  # covers the 120 s validate below; the global 60 s killed it at host load 25
def test_bundle_targets_no_hardcoded_catalog():
    doc = yaml.safe_load((ROOT / "databricks.yml").read_text())
    # dev: the fresh-workspace target (no UC objects). governed: the owner's catalog fins_governed_bank, where the
    # bundle creates the seven schemas and the scratch volume (the FINS Demo Gateway's approved exception).
    assert list(doc["targets"]) == ["dev", "demo", "disputes", "governed"]
    res = {k: (doc["targets"][k].get("resources") or {}) for k in ("demo", "disputes", "governed")}
    assert sorted(res["governed"]["schemas"]) == ["cardholder", "dispute", "fraud", "fraud_ml", "fraud_ops", "idm_ext",
                                                  "transaction"]
    assert res["governed"]["volumes"]["scratch"]["schema_name"] == "${resources.schemas.fraud_ops.name}"
    assert doc["targets"]["governed"]["variables"]["catalog"] == "fins_governed_bank"
    assert doc["targets"]["governed"]["variables"]["app_name"] == "fraud-desk-governed"
    assert doc["targets"]["governed"]["variables"]["chat_gateway_model"] == "${var.catalog}.fraud_ops.fraud-chat"
    assert doc["targets"]["governed"]["variables"]["llm_gateway_model"] == "${var.catalog}.fraud_ops.fraud-agent"
    perms = doc["targets"]["governed"]["resources"]["apps"]["demo_app"]["permissions"]
    assert [(p.get("group_name"), p["level"]) for p in perms] == [
        ("${var.approvers_group}", "CAN_USE"), ("${var.readers_group}", "CAN_USE"), ("fraud-demo-auditors", "CAN_USE")]
    assert sorted(res["disputes"].get("schemas") or {}) == ["cardholder", "dispute", "fraud", "idm_ext", "ml", "ops", "transaction"]
    assert list(res["disputes"].get("volumes") or {}) == ["scratch"]
    assert not res["demo"].get("schemas") and not res["demo"].get("volumes"), "the demo state must own no UC object"
    for name in ("catalog", "dbr_spark_version", "dbr_ml_version", "node_type_id", "lakebase_project_id",
                 "scoring_endpoint_name", "scoring_scale_to_zero", "lakebase_no_suspension", "confluent_secret_scope"):
        assert name in doc["variables"], name

    hits = []
    for path in scanned_files():
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_text()
        if rel == "databricks.yml":
            text = bundle_without_variable_defaults(text)
        if DEMO_CATALOG in text:
            hits.append(f"{rel}: {DEMO_CATALOG}")
        if UPSTREAM_CATALOG in text and rel != "src/schema/vendor_ddl.py":
            hits.append(f"{rel}: {UPSTREAM_CATALOG}")
        for pattern in (LITERAL_CATALOG_SQL, OTHER_KNOWN_CATALOGS):
            hits += [f"{rel}: {m.group(0)}" for m in pattern.finditer(text)]
    assert hits == []

    if shutil.which("databricks") is None:
        pytest.skip("databricks CLI not installed; YAML checks passed")
    from tests.unit._bundle_validate import validate

    for target, profile in (("disputes", "disputes-demo"), ("demo", "fraud-demo")):
        ok, out, skipped = validate(ROOT, target, profile)
        if skipped:
            print("SKIPPED " + skipped)
        assert ok, f"{target}: {out}"


def test_serverless_lakebase_jobs_pin_driver_and_sdk():
    """Serverless (fevm-disputes-demo, 2026-10-21): psycopg-binary's bundled OpenSSL fails the image's FIPS
    self-test, and the image's databricks-sdk has no postgres API. Jobs that open Lakebase pin both."""
    for f in ("jobs_setup.yml", "jobs_gates.yml"):
        for job in yaml.safe_load((ROOT / "resources" / f).read_text())["resources"]["jobs"].values():
            for env in job.get("environments", []):
                deps = env["spec"].get("dependencies", [])
                assert not any(d.startswith("psycopg[binary]") for d in deps), (job["name"], deps)
                if any(d.startswith("psycopg") for d in deps):
                    assert any(d.startswith("databricks-sdk==") for d in deps), (job["name"], deps)


def test_gate_tasks_never_retry():
    """A planted gate run fails on purpose. Serverless auto-optimization retries failed tasks, and each retry wrote
    a second fraud_ops.gate_run row under the same job run (10/21: every plant twice). Gate tasks turn both off."""
    for job in yaml.safe_load((ROOT / "resources" / "jobs_gates.yml").read_text())["resources"]["jobs"].values():
        for task in job["tasks"]:
            assert task.get("max_retries") == 0 and task.get("disable_auto_optimization") is True, (job["name"], task)
