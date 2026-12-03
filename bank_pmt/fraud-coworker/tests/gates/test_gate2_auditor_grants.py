"""CS-10 (workspace half): after apply_grants_gate2, the auditors group reads the routing record and holds no write
privilege anywhere it is checked, read from SHOW GRANTS with the deployer's credentials. A planted MODIFY in the same
live grant set must fail the check (the check has teeth on the shape the workspace returns).

The live refusal itself (UC 42501 on the auditor's own OBO write) needs the auditor's token, so it is shown in the
app (POST /api/auditor/verify) and recorded from there, not run here. Skips while auditors_group is unset.
"""
import os

import pytest

from src.schema.grants import apply_grants as G
from tests.gates.conftest import run_bundle_job

pytestmark = pytest.mark.timeout(1800)


def _auditors():
    import json
    from tests.gates.conftest import REPO, TARGET

    if os.environ.get("BUNDLE_VAR_auditors_group"):
        return os.environ["BUNDLE_VAR_auditors_group"]
    overrides = REPO / ".databricks" / "bundle" / TARGET / "variable-overrides.json"
    return (json.loads(overrides.read_text()).get("auditors_group") if overrides.exists() else "") or ""


@pytest.fixture(scope="module")
def auditors():
    name = _auditors()
    if not name:
        pytest.skip("auditors_group is not set (CS-10 waits on the group)")
    return name


@pytest.fixture(scope="module")
def live_grants(sql, catalog, auditors):
    run_bundle_job("apply_grants_gate2")
    text = G.render(G.AUDITOR_FILE.read_text(), {"catalog": catalog, "auditors_group": auditors})
    declared = G.uc_grants(text)
    targets = set(G.uc_securables(declared)) | {("TABLE", f"{catalog}.fraud.{r['tableName']}")
                                                for r in sql(f"SHOW TABLES IN `{catalog}`.`fraud`")}
    actual = set()
    for kind, key in sorted(targets):
        actual |= G.show_grants_rows(sql(f"SHOW GRANTS ON {kind} " + ".".join(f"`{p}`" for p in key.split("."))))
    return declared, actual


def test_auditors_read_the_record_and_hold_no_write_privilege(live_grants, auditors):
    declared, actual = live_grants
    assert declared <= actual, declared - actual
    assert G.auditor_violations(actual, auditors) == []


def test_a_planted_auditor_modify_fails_the_check(live_grants, auditors, catalog):
    _, actual = live_grants
    planted = actual | {G.Grant("TABLE", f"{catalog}.fraud.rule_version", auditors, "MODIFY")}
    assert G.auditor_violations(planted, auditors) == [
        f"auditors group {auditors} holds MODIFY on TABLE {catalog}.fraud.rule_version"]
