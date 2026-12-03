"""Yellow 1 (FINS Demo Gateway links_to_assets): the provenance chips link to the real assets. The served map carries the
workspace host from the runtime (DATABRICKS_HOST), never a build variable or a literal, and only in live mode. The
chips' hrefs are built in the UI from this map (ui/test/asset-links.test.tsx)."""

import inspect

import pytest
from fastapi.testclient import TestClient

from fraud_false_decline_demo.backend import assets as assets_module
from fraud_false_decline_demo.backend.assets import asset_links, build_links, usable, workspace_host

from .test_datasource import LIVE_ENV, StartupPlane

SIGNED_IN = {"X-Forwarded-Access-Token": "reader-token-b", "X-Forwarded-Email": "b@databricks.com"}

ENV = {
    "FRAUD_DEMO_CATALOG": "demo_catalog",
    "FRAUD_DEMO_SCORING_ENDPOINT": "fraud-demo-scoring",
    "FRAUD_DEMO_GENIE_SPACE": "01genie",
    "LAKEBASE_ENDPOINT": "projects/abc-123/branches/production/endpoints/primary",
    "FRAUD_DEMO_FEED_JOB_ID": "4242",
    "FRAUD_DEMO_AGENT_JOB_ID": "4343",
    "FRAUD_DEMO_T5_JOB_ID": "4444",
    "FRAUD_DEMO_RESET_JOB_ID": "",
}


@pytest.mark.parametrize("raw, host", [
    (None, None),
    ("", None),
    ("   ", None),
    ("ws.example.test", "https://ws.example.test"),
    ("https://ws.example.test/", "https://ws.example.test"),
    ("http://localhost:8080", "http://localhost:8080"),
])
def test_workspace_host_comes_from_the_runtime_and_is_normalized(raw, host):
    env = {} if raw is None else {"DATABRICKS_HOST": raw}
    assert workspace_host(env) == host


def test_live_map_carries_host_catalog_ids_and_project():
    out = asset_links({**ENV, "DATABRICKS_HOST": "https://ws.example.test"}, "live").model_dump()
    assert out == {
        "workspace_host": "https://ws.example.test",
        "catalog": "demo_catalog",
        "scoring_endpoint": "fraud-demo-scoring",
        "genie_space_id": "01genie",
        "lakebase_project_id": "abc-123",
        "job_ids": {"feed": 4242, "agent": 4343, "t5": 4444},
        "links": [
            {"label": "Genie space", "kind": "genie", "url": "https://ws.example.test/genie/rooms/01genie"},
            {"label": "Scoring endpoint", "kind": "serving_endpoint", "url": "https://ws.example.test/ml/endpoints/fraud-demo-scoring"},
            {"label": "Catalog", "kind": "catalog", "url": "https://ws.example.test/explore/data/demo_catalog"},
            {"label": "Lakebase project", "kind": "lakebase", "url": "https://ws.example.test/lakebase/projects/abc-123"},
            {"label": "Feed simulator job", "kind": "job", "url": "https://ws.example.test/jobs/4242"},
            {"label": "Portfolio agent job", "kind": "job", "url": "https://ws.example.test/jobs/4343"},
            {"label": "Refusal check job", "kind": "job", "url": "https://ws.example.test/jobs/4444"},
        ],
    }


def test_mock_serves_no_host_even_when_the_runtime_has_one():
    out = asset_links({**ENV, "DATABRICKS_HOST": "https://ws.example.test"}, "mock")
    assert out.workspace_host is None
    assert out.catalog == "demo_catalog"


def test_unknown_host_serves_null_and_no_guessed_value():
    out = asset_links(ENV, "live")
    assert out.workspace_host is None
    assert out.catalog == "demo_catalog"


def test_a_non_numeric_job_id_is_left_out_not_guessed():
    env = {**ENV, "FRAUD_DEMO_FEED_JOB_ID": "feed-job"}
    assert "feed" not in asset_links(env, "live").job_ids


def test_mock_route_serves_config_without_a_host(client, monkeypatch):
    monkeypatch.setenv("FRAUD_DEMO_CATALOG", "demo_catalog")
    monkeypatch.setenv("DATABRICKS_HOST", "https://ws.example.test")
    body = client.get("/api/assets").json()
    assert body["workspace_host"] is None
    assert body["catalog"] == "demo_catalog"


def test_live_route_serves_the_runtime_host(monkeypatch):
    plane = StartupPlane()
    plane.install(monkeypatch, env={**LIVE_ENV, "DATABRICKS_HOST": "ws.example.test/"})
    from fraud_false_decline_demo.backend.app import app

    with TestClient(app) as c:
        assert app.state.datasource.mode == "live"
        body = c.get("/api/assets", headers=SIGNED_IN).json()
    assert body["workspace_host"] == "https://ws.example.test"
    assert body["lakebase_project_id"] == "p-test"
    assert body["job_ids"] == {"feed": 4242, "agent": 4343, "t5": 4444}
    assert {"label": "Lakebase project", "kind": "lakebase", "url": "https://ws.example.test/lakebase/projects/p-test"} in body["links"]
    assert all(link["url"].startswith("https://ws.example.test/") for link in body["links"])


def test_mock_route_serves_an_empty_link_list(client):
    assert client.get("/api/assets").json()["links"] == []


HOST = "https://ws.example.test"


def _links(env: dict[str, str]) -> list[dict]:
    return [link.model_dump() for link in asset_links({**ENV, **env, "DATABRICKS_HOST": "ws.example.test"}, "live").links]


@pytest.mark.parametrize("raw", [None, "", "   ", "off", "OFF", "none", "pending-genie", "pending-first-deploy"])
def test_unset_empty_or_placeholder_values_are_not_usable(raw):
    assert usable(raw) is None


def test_a_real_value_is_kept_trimmed():
    assert usable("  fraud-demo-scoring ") == "fraud-demo-scoring"


@pytest.mark.parametrize("field, env_var", [
    ("Genie space", "FRAUD_DEMO_GENIE_SPACE"),
    ("Scoring endpoint", "FRAUD_DEMO_SCORING_ENDPOINT"),
    ("Catalog", "FRAUD_DEMO_CATALOG"),
])
@pytest.mark.parametrize("value", ["", "off", "pending-genie", "pending-app"])
def test_a_placeholder_asset_gets_no_link(field, env_var, value):
    labels = [link["label"] for link in _links({env_var: value})]
    assert field not in labels


def test_a_placeholder_job_id_gets_no_link():
    labels = [link["label"] for link in _links({"FRAUD_DEMO_FEED_JOB_ID": "pending-job"})]
    assert "Feed simulator job" not in labels


def test_warehouse_link_comes_from_the_warehouse_env_and_skips_when_unset():
    assert {"label": "SQL warehouse", "kind": "warehouse", "url": f"{HOST}/sql/warehouses/wh-1"} in _links(
        {"DATABRICKS_WAREHOUSE_ID": "wh-1"})
    assert "SQL warehouse" not in [link["label"] for link in _links({"DATABRICKS_WAREHOUSE_ID": ""})]


def test_ids_are_percent_encoded_so_a_value_cannot_add_a_path_segment():
    links = build_links(HOST, catalog="a/b", scoring_endpoint=None, genie_space_id=None, warehouse_id=None,
                        lakebase_project_id=None, job_ids={})
    assert [link.url for link in links] == [f"{HOST}/explore/data/a%2Fb"]
    genie = build_links(HOST, catalog=None, scoring_endpoint=None, genie_space_id="x?y", warehouse_id=None,
                        lakebase_project_id=None, job_ids={})
    assert genie[0].url == f"{HOST}/genie/rooms/x%3Fy"


def test_no_host_means_no_links_in_any_mode():
    assert asset_links(ENV, "live").links == []
    assert asset_links({**ENV, "DATABRICKS_HOST": "ws.example.test"}, "mock").links == []
    assert build_links(None, catalog="c", scoring_endpoint="e", genie_space_id="g", warehouse_id="w",
                       lakebase_project_id="p", job_ids={"feed": 1}) == []


def test_every_link_is_on_the_runtime_host_and_no_host_is_written_into_the_module():
    links = asset_links({**ENV, "DATABRICKS_HOST": "ws.example.test", "DATABRICKS_WAREHOUSE_ID": "wh-1"}, "live").links
    assert links and all(link.url.startswith(f"{HOST}/") for link in links)
    source = inspect.getsource(assets_module)
    assert "databricks.com" not in source and "cloud.databricks" not in source and ".azuredatabricks" not in source
