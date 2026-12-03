"""dbdemos-tracker usage reporting (demo id fins-fraud-coworker): on, off, and no-host paths. The library is replaced by a
fake that records calls, so nothing is posted and the shared venv does not need the package."""

import pytest
from fastapi import FastAPI

from fraud_false_decline_demo.backend.usage import DEMO_ID, SCREEN_PATTERNS, install_usage_tracker, tracking_enabled

HOST = {"DATABRICKS_HOST": "ws.example.test"}


class FakeTracker:
    def __init__(self, fail: bool = False):
        self.calls: list[tuple] = []
        self.fail = fail

    def add_tracker_fastapi(self, app, demo_name, patterns=None, **kwargs):
        if self.fail:
            raise RuntimeError("no default credentials")
        self.calls.append((demo_name, patterns))


def test_the_demo_id_is_the_gateway_id():
    assert DEMO_ID == "fins-fraud-coworker"


@pytest.mark.parametrize("env, on", [
    ({}, True),
    ({"FRAUD_DEMO_USAGE_TRACKING": "on"}, True),
    ({"FRAUD_DEMO_USAGE_TRACKING": " ON "}, True),
    ({"FRAUD_DEMO_USAGE_TRACKING": "off"}, False),
    ({"FRAUD_DEMO_USAGE_TRACKING": " Off "}, False),
])
def test_tracking_is_on_unless_the_variable_says_off(env, on):
    assert tracking_enabled(env) is on


def test_on_adds_the_tracker_once_with_the_demo_id_and_the_screen_patterns():
    fake = FakeTracker()
    app = FastAPI()
    assert install_usage_tracker(app, {**HOST, "FRAUD_DEMO_USAGE_TRACKING": "on"}, tracker_cls=fake) is True
    assert fake.calls == [(DEMO_ID, list(SCREEN_PATTERNS))]


def test_off_adds_no_middleware_and_sends_nothing():
    fake = FakeTracker()
    app = FastAPI()
    assert install_usage_tracker(app, {**HOST, "FRAUD_DEMO_USAGE_TRACKING": "off"}, tracker_cls=fake) is False
    assert fake.calls == []
    assert app.user_middleware == []


def test_no_workspace_host_starts_nothing():
    fake = FakeTracker()
    assert install_usage_tracker(FastAPI(), {}, tracker_cls=fake) is False
    assert install_usage_tracker(FastAPI(), {"DATABRICKS_HOST": "  "}, tracker_cls=fake) is False
    assert fake.calls == []


def test_a_failing_setup_is_logged_and_the_app_still_starts():
    app = FastAPI()
    assert install_usage_tracker(app, HOST, tracker_cls=FakeTracker(fail=True)) is False
    assert app.user_middleware == []


def test_the_screen_patterns_match_the_screens_and_not_the_api():
    import re

    paths_on = ["/", "/comparison", "/proposals", "/auth/abc123"]
    paths_off = ["/api/feed", "/api/me", "/assets/index.js", "/comparison/extra", "/mcp"]
    matches = lambda p: any(re.match(pattern, p) for pattern in SCREEN_PATTERNS)  # noqa: E731
    assert all(matches(p) for p in paths_on)
    assert not any(matches(p) for p in paths_off)


def test_the_live_app_module_imports_with_tracking_off_and_no_host(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_USAGE_TRACKING", "off")
    monkeypatch.delenv("DATABRICKS_HOST", raising=False)
    from fraud_false_decline_demo.backend.app import app

    assert not any("Tracker" in str(m) or "tracker" in str(m) for m in app.user_middleware)
