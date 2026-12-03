from pathlib import Path

import pytest
from fastapi.testclient import TestClient

APP_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = APP_DIR.parent


@pytest.fixture
def client(monkeypatch):
    """A fresh app lifespan per test, so every test starts from routing version 1 and the initial cursor."""
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        yield c
