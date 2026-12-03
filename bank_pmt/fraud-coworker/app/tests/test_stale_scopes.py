"""A signed-in token older than this app's OAuth scopes (live 10/22: /api/feed 500 "Invalid scope, required scopes:
sql") is a 401 `stale_scopes`, which the UI answers with one "Refresh my sign-in" banner. Only the user's own token
can be stale: the same words on the app service principal's session stay an ordinary error."""

import pytest
from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend.live.warehouse import StaleScopes, raise_if_stale_scopes

from . import fakes
from .fakes import live_plane

USER_TOKEN = "user-obo-token-for-tests"
USER = {"X-Forwarded-Access-Token": USER_TOKEN, "X-Forwarded-Email": "spencer.cook@databricks.com"}
SCOPE_ERROR = "Invalid scope, required scopes: sql"


@pytest.fixture
def stale_live(monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_DATA", "mock")
    original = fakes.FakeStatementExecution.execute_statement

    def execute_statement(self, **kw):
        if self._token == USER_TOKEN:
            raise PermissionError(SCOPE_ERROR)  # what the SDK raises for a token without the sql scope
        return original(self, **kw)

    monkeypatch.setattr(fakes.FakeStatementExecution, "execute_statement", execute_statement)
    from fraud_false_decline_demo.backend.app import app

    plane = live_plane()
    with TestClient(app) as c:
        app.state.datasource = plane.source
        yield c


@pytest.mark.parametrize("path", ["/api/feed", "/api/comparison", "/api/proposals"])
def test_a_stale_user_token_is_a_401_stale_scopes(stale_live, path):
    r = stale_live.get(path, headers=USER)
    assert r.status_code == 401, r.text
    assert r.json() == {"error": "stale_scopes"}
    assert USER_TOKEN not in r.text


def test_the_markers_map_and_other_errors_do_not():
    with pytest.raises(StaleScopes):
        raise_if_stale_scopes(PermissionError(SCOPE_ERROR))
    with pytest.raises(StaleScopes):
        raise_if_stale_scopes(RuntimeError("Provided OAuth token does not have required scopes: dashboards.genie"))
    raise_if_stale_scopes(PermissionError("User does not have SELECT on Table fraud_ops.feed_event"))  # not a scope error


def test_the_same_words_on_the_app_session_stay_an_ordinary_error():
    class Api:
        def execute_statement(self, **_):
            raise PermissionError(SCOPE_ERROR)

    class Client:
        statement_execution = Api()

    plane = live_plane()
    wh = plane.source._warehouse
    with pytest.raises(PermissionError):
        wh._run(fakes_session(Client(), "app", wh), "feed", "SELECT 1", {})
    with pytest.raises(StaleScopes):
        wh._run(fakes_session(Client(), "user", wh), "feed", "SELECT 1", {})


def fakes_session(client, principal, wh):
    from fraud_false_decline_demo.backend.live.warehouse import Session

    return Session(client, principal, wh)
