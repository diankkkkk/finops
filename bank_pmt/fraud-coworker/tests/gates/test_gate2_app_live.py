"""Gate 2, the deployed app on live data (F6, FR-1 to FR-3).

AC-4: the UC reads behind /api/feed, /api/auth/{id}, /api/comparison and /api/proposals execute on
the SQL warehouse as the calling user (OBO), never as the app SP. The app tags every statement
`app=fraud-false-decline-demo, route=<read>` (backend/live/warehouse.py), so the warehouse query
history is read for those tags after the calls. A request without a user identity reaches no data.

AC-23: the app deployed from the root bundle (resources/app.yml) is RUNNING in live mode, with the
declared resources and scopes, and no other bundle owns gate 1's jobs or endpoint.

Run after the parent deploys the root bundle from branch gate-2 (never from a lane branch: the lanes
share one bundle state). Target and profile come from FRAUD_DEMO_TARGET / FRAUD_DEMO_PROFILE
(disputes / disputes-demo from 2026-10-21).
"""
import json
import re
import subprocess
import time

import pytest
import requests
import yaml

from tests.gates.conftest import PROFILE, REPO, TARGET, bundle_var

APP_TAG = "fraud-false-decline-demo"
# Route tags of the OBO reads per endpoint (backend/datasource.py LiveDataSource).
READ_ROUTES = {
    "/api/feed": {"feed"},
    "/api/auth/{id}": {"authorization", "rescore"},
    "/api/comparison": {"comparison"},
    "/api/proposals": {"proposals"},
}
HISTORY_WAIT_S = 240  # query history lags the statement by up to a few minutes
DISCLAIMER = "All vendor scores simulated. Score and recommendation only; the issuer authorization host decides."


def bundle_summary():
    return json.loads(subprocess.run(["databricks", "bundle", "summary", "-t", TARGET, "-p", PROFILE, "-o", "json"],
                                     cwd=REPO, capture_output=True, text=True, check=True).stdout)


def deployed_app_name():
    """The app's name as the target resolved it (a target may override var.app_name)."""
    return bundle_summary()["resources"]["apps"]["demo_app"]["name"]


@pytest.fixture(scope="module")
def app(ws):
    return ws.apps.get(deployed_app_name())


@pytest.fixture(scope="module")
def user_headers(ws):
    """Spencer's own OAuth token from profile fraud-demo (U2M), as a browser session would send it."""
    headers = ws.config.authenticate()
    assert headers.get("Authorization", "").startswith("Bearer "), "profile fraud-demo gives no bearer token"
    return headers


def get(app, path, headers, **kw):
    return requests.get(app.url.rstrip("/") + path, headers=headers, timeout=60, allow_redirects=False, **kw)


def app_warehouse_id(app):
    (wh,) = [r.sql_warehouse.id for r in app.resources or [] if r.sql_warehouse]
    return wh


def tagged_statements(ws, warehouse_id, since_ms):
    """Statements the app tagged on its warehouse since `since_ms`: [(route, executed_as, user_name)]."""
    from databricks.sdk.service.sql import QueryFilter, TimeRange

    out, token = [], None
    flt = QueryFilter(warehouse_ids=[warehouse_id],
                      query_start_time_range=TimeRange(start_time_ms=since_ms, end_time_ms=int(time.time() * 1000) + 60_000))
    while True:
        page = ws.query_history.list(filter_by=flt, max_results=1000, page_token=token)
        for q in page.res or []:
            tags = {t.key: t.value for t in q.query_tags or []}
            if tags.get("app") == APP_TAG and "route" in tags:
                out.append((tags["route"], q.executed_as_user_name, q.user_name))
        token = page.next_page_token
        if not page.has_next_page or not token:
            return out


def test_reads_run_as_calling_user(ws, app, user_headers, sql, catalog):
    me = ws.current_user.me().user_name
    app_sp = app.service_principal_client_id
    assert app_sp and app_sp != me

    since = int(time.time() * 1000) - 5_000
    feed = get(app, "/api/feed", user_headers)
    assert feed.status_code == 200, feed.text[:300]
    assert feed.json()["data_mode"] == "live"
    items = feed.json()["items"]
    if items:
        auth_id = items[0]["request"]["authorization_id"]
    else:  # no simulator run yet: the detail route rescores a history row (the `rescore` read)
        (row,) = sql(f"SELECT authorization_id FROM {catalog}.idm_ext.v_authorization_enriched LIMIT 1")
        auth_id = row["authorization_id"]
    for path in (f"/api/auth/{auth_id}", "/api/comparison", "/api/proposals"):
        r = get(app, path, user_headers)
        assert r.status_code == 200, f"{path}: {r.status_code} {r.text[:300]}"

    # Every tagged read ran as the user. Wait until each endpoint's read shows up in the history.
    wh = app_warehouse_id(app)
    deadline = time.time() + HISTORY_WAIT_S
    while True:
        seen = tagged_statements(ws, wh, since)
        reads = [(route, who, user) for route, who, user in seen if any(route in v for v in READ_ROUTES.values())]
        missing = [path for path, routes in READ_ROUTES.items() if not routes & {r for r, _, _ in reads}]
        if not missing or time.time() > deadline:
            break
        time.sleep(10)
    assert not missing, f"no tagged warehouse statement for {missing} within {HISTORY_WAIT_S}s"
    not_user = [(route, who, user) for route, who, user in reads if (who or user) != me]
    assert not not_user, f"reads not executed as {me}: {not_user}"
    assert all(app_sp not in (who, user) for _, who, user in reads)

    # Without a user identity nothing is read. The Apps proxy refuses an unauthenticated request before
    # the app; behind the proxy the app answers 401 user_identity_required (app/tests/test_live_obo.py).
    anon = get(app, "/api/feed", {})
    assert anon.status_code in (302, 401, 403), anon.status_code
    assert '"items"' not in anon.text
    proc = subprocess.run(["uv", "run", "--project", "app", "pytest", "app/tests/test_live_obo.py", "-q", "--timeout=60"],
                          cwd=REPO, capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]


def test_app_deployed_from_root_bundle_live(ws, app, user_headers):
    from databricks.sdk.service.apps import ApplicationState, ComputeState

    declared = yaml.safe_load((REPO / "resources" / "app.yml").read_text())["resources"]["apps"]["demo_app"]
    assert app.app_status.state == ApplicationState.RUNNING, app.app_status
    assert app.compute_status.state == ComputeState.ACTIVE, app.compute_status
    assert sorted(app.effective_user_api_scopes or app.user_api_scopes or []) == sorted(declared["user_api_scopes"])

    # Resources: same names, kinds and permissions as resources/app.yml (ids are resolved at deploy).
    def kinds(res):
        return {(r["name"], k, (r[k] or {}).get("permission"))
                for r in res for k in r if k not in ("name", "description") and r[k]}
    live = kinds([r.as_dict() for r in app.resources or []])
    assert live == kinds(declared["resources"]), live ^ kinds(declared["resources"])

    # The bundle config (command and env) is what runs: FRAUD_DEMO_DATA=live and no plant (NFR-4).
    dep = app.active_deployment
    assert dep is not None and dep.source_code_path, "no active deployment"
    assert dep.source_code_path.startswith(f"/Workspace/Users/{ws.current_user.me().user_name}/.bundle/fraud-false-decline-demo/demo/")
    env = {e.name: e.value for e in dep.env_vars or []}
    if env:
        assert env.get("FRAUD_DEMO_DATA") == "live" and "FRAUD_DEMO_PLANT" not in env, sorted(env)
    feed = get(app, "/api/feed", user_headers)
    assert feed.status_code == 200 and feed.json()["data_mode"] == "live"

    # The footer ships in the served UI bundle.
    index = get(app, "/", user_headers)
    assert index.status_code == 200
    scripts = re.findall(r'src="(/[^"]+\.js)"', index.text)
    assert any(DISCLAIMER in get(app, s, user_headers).text for s in scripts), "footer disclaimer not in the served bundle"

    # Gate 1's jobs and endpoint belong to this root bundle only (the R11 collision is gone).
    summary = bundle_summary()
    root = summary["workspace"]["root_path"]
    for key, job in summary["resources"]["jobs"].items():
        meta = ws.jobs.get(int(job["id"])).settings.deployment
        assert meta is not None and meta.metadata_file_path.startswith(root), f"job {key} owned by {meta}"
    assert not (REPO / "app" / "databricks.yml").exists()
    assert summary["resources"]["model_serving_endpoints"]["scoring"]["name"] == bundle_var("scoring_endpoint_name")
