"""NFR-1, AC-2 schema half: the API contract for the existing routes is the committed mock snapshot
`tests/snapshots/api_schema.json`. Mock and live (the real live lifespan, on fakes) both match it with 0
differences. New routes may appear only as additions.

Regenerate from mock, deliberately, with `UPDATE_API_SNAPSHOT=1 uv run pytest tests/test_api_schema_snapshot.py`.
"""

import json
import os
from typing import Any

import pytest
from fastapi.testclient import TestClient

from .conftest import APP_DIR
from .test_datasource import StartupPlane

SNAPSHOT = APP_DIR / "tests" / "snapshots" / "api_schema.json"


def contract(schema: dict[str, Any]) -> dict[str, Any]:
    """The parts of the OpenAPI document that are the contract (`info.version` moves with every build)."""
    return {"openapi": schema["openapi"], "paths": schema["paths"], "components": schema.get("components", {})}


def schema_differences(snapshot: dict[str, Any], current: dict[str, Any]) -> list[str]:
    """Every way `current` differs from `snapshot` on what the snapshot holds. Additions are not differences."""
    diffs = [] if snapshot["openapi"] == current["openapi"] else [f"openapi {current['openapi']} != {snapshot['openapi']}"]
    for path, ops in snapshot["paths"].items():
        for method, op in ops.items():
            now = current["paths"].get(path, {}).get(method)
            if now is None:
                diffs.append(f"{method.upper()} {path} missing")
            elif now != op:
                diffs.append(f"{method.upper()} {path} changed")
    have = current["components"].get("schemas", {})
    for name, body in snapshot["components"].get("schemas", {}).items():
        if name not in have:
            diffs.append(f"schema {name} missing")
        elif have[name] != body:
            diffs.append(f"schema {name} changed")
    return diffs


def mock_contract(monkeypatch) -> dict[str, Any]:
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        assert app.state.datasource.mode == "mock"
        return contract(c.get("/openapi.json").json())


def live_contract(monkeypatch) -> dict[str, Any]:
    StartupPlane().install(monkeypatch)
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        assert app.state.datasource.mode == "live"
        return contract(c.get("/openapi.json").json())


def load_snapshot() -> dict[str, Any]:
    return json.loads(SNAPSHOT.read_text())


@pytest.fixture(scope="module", autouse=True)
def _maybe_update():
    if os.environ.get("UPDATE_API_SNAPSHOT") == "1":
        mp = pytest.MonkeyPatch()
        try:
            SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
            SNAPSHOT.write_text(json.dumps(mock_contract(mp), indent=2, sort_keys=True) + "\n")
        finally:
            mp.undo()
    yield


def test_snapshot_is_the_existing_routes():
    snap = load_snapshot()
    assert set(snap["paths"]) == {
        "/api/version", "/api/me", "/api/feed", "/api/feed/start", "/api/feed/stop", "/api/auth/{authorization_id}",
        "/api/comparison", "/api/proposals", "/api/proposals/{proposal_id}/approve", "/api/routing",
    }
    assert set(snap["paths"]["/api/routing"]) == {"get", "post"}


def test_mock_schema_matches_snapshot(monkeypatch):
    assert schema_differences(load_snapshot(), mock_contract(monkeypatch)) == []


def test_live_schema_matches_snapshot(monkeypatch):
    assert schema_differences(load_snapshot(), live_contract(monkeypatch)) == []


def test_differences_are_reported():
    """The comparison is not vacuous: a renamed field, a dropped route and a changed type each show up."""
    snap = load_snapshot()
    changed = json.loads(json.dumps(snap))
    feed = changed["components"]["schemas"]["FeedOut"]["properties"]
    feed["cursor_renamed"] = feed.pop("cursor")
    del changed["paths"]["/api/comparison"]
    changed["components"]["schemas"]["RoutingRow"]["properties"]["decline_threshold"]["type"] = "string"
    changed["paths"]["/api/agent/run"] = {"post": {}}  # an addition is fine
    assert schema_differences(snap, changed) == ["GET /api/comparison missing", "schema FeedOut changed", "schema RoutingRow changed"]
