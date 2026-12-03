"""The AI Runtime trainer picks the workspace's serverless warehouse when no id is passed (no id in code, FINS Gateway)."""
import types

import pytest


def _wh(id_, name, serverless, state):
    return types.SimpleNamespace(id=id_, name=name, enable_serverless_compute=serverless, state=state)


def test_a_running_serverless_warehouse_is_picked_first(monkeypatch):
    import databricks.sdk as sdk
    from src.model import air_config as T

    whs = [_wh("classic", "a", False, "State.RUNNING"), _wh("idle", "b", True, "State.STOPPED"),
           _wh("live", "c", True, "State.RUNNING")]
    monkeypatch.setattr(sdk, "WorkspaceClient", lambda: types.SimpleNamespace(warehouses=types.SimpleNamespace(list=lambda: whs)))
    assert T.default_warehouse_id() == "live"


def test_no_serverless_warehouse_stops_with_the_flag_to_pass(monkeypatch):
    import databricks.sdk as sdk
    from src.model import air_config as T

    monkeypatch.setattr(sdk, "WorkspaceClient", lambda: types.SimpleNamespace(
        warehouses=types.SimpleNamespace(list=lambda: [_wh("classic", "a", False, "State.RUNNING")])))
    with pytest.raises(SystemExit, match="--warehouse-id"):
        T.default_warehouse_id()
