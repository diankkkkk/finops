"""warehouse_permissions.yml: the SQL warehouse ACL entries the demo relies on are declared, PATCHed (never PUT,
so no other principal is removed) and verified, including the auditors group set by hand on 10/23."""
import pytest

from src.schema.grants import apply_grants as G


class FakeApi:
    def __init__(self, acl):
        self.acl, self.calls = acl, []

    def do(self, method, path, body=None):
        self.calls.append((method, path, body))
        if method == "GET":
            return {"access_control_list": self.acl}
        return {}


class FakeW:
    def __init__(self, acl):
        self.api_client = FakeApi(acl)


def acl_entry(kind, name, level, inherited=False):
    return {kind: name, "all_permissions": [{"permission_level": level, "inherited": inherited}]}


def entries(values):
    return G.warehouse_entries(G.WAREHOUSE_FILE.read_text(), values)


def test_the_file_declares_the_auditors_group_can_use_and_skips_it_when_unset():
    assert entries({"auditors_group": "fraud-demo-auditors"}) == [
        G.WarehouseEntry("group_name", "fraud-demo-auditors", "CAN_USE")]
    assert entries({"auditors_group": ""}) == []


def test_a_missing_entry_is_patched_and_others_are_left_alone():
    w = FakeW([acl_entry("group_name", "users", "CAN_USE"), acl_entry("user_name", "marc@x", "CAN_USE")])
    e = entries({"auditors_group": "fraud-demo-auditors"})
    missing = G.warehouse_missing(e, G.warehouse_acl(w, "wh"))
    assert missing == e
    G.apply_warehouse(w, "wh", missing)
    method, path, body = w.api_client.calls[-1]
    assert method == "PATCH" and path == "/api/2.0/permissions/sql/warehouses/wh"
    assert body == {"access_control_list": [{"group_name": "fraud-demo-auditors", "permission_level": "CAN_USE"}]}
    assert not any(m == "PUT" for m, _, _ in w.api_client.calls)


def test_held_or_higher_or_inherited_is_satisfied_and_lower_is_not():
    e = entries({"auditors_group": "fraud-demo-auditors"})
    for level, inherited in (("CAN_USE", False), ("CAN_MANAGE", False), ("CAN_USE", True)):
        w = FakeW([acl_entry("group_name", "fraud-demo-auditors", level, inherited)])
        assert G.warehouse_missing(e, G.warehouse_acl(w, "wh")) == []
    w = FakeW([acl_entry("group_name", "fraud-demo-auditors", "CAN_VIEW")])
    assert G.warehouse_missing(e, G.warehouse_acl(w, "wh")) == e


def test_nothing_is_patched_when_every_entry_is_held():
    w = FakeW([acl_entry("group_name", "fraud-demo-auditors", "CAN_USE")])
    G.apply_warehouse(w, "wh", G.warehouse_missing(entries({"auditors_group": "fraud-demo-auditors"}),
                                                   G.warehouse_acl(w, "wh")))
    assert [m for m, _, _ in w.api_client.calls] == ["GET"]


def test_an_unsafe_principal_or_level_is_refused():
    with pytest.raises(ValueError):
        G.warehouse_entries("entries:\n  - group_name: \"a b\"\n    level: CAN_USE\n", {})
    with pytest.raises(ValueError):
        G.warehouse_entries("entries:\n  - group_name: g\n    level: OWN_IT\n", {})


def test_both_grant_jobs_pass_the_warehouse_id():
    for f in ("jobs_gates2.yml", "jobs_demo.yml"):
        assert '--warehouse-id, "${var.sql_warehouse_id}"' in (G.ROOT / "resources" / f).read_text(), f
