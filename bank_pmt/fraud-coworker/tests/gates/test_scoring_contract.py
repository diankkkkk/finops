"""AC-15: one test-window authorization posted to the deployed fraud-demo-scoring returns every
Interface field, 4 scores (simulated for exactly the 3 vendor sources), feature_source batch_seed,
routing_version equal to the Lakebase active row, an advisory recommendation and the disclaimer;
the endpoint is route-optimized and has no FRAUD_DEMO_PLANT env var."""
import pytest

from src.gates import plants
from src.gates.endpoint_client import EndpointClient
from src.serving import contract, sample_requests
from tests.gates.test_online_store_seed import pg  # noqa: F401 - Lakebase connection fixture (AC-16)

pytestmark = pytest.mark.timeout(600)
ENDPOINT = "fraud-demo-scoring"


def test_live_response_contract_and_clean_config(ws, sql, catalog, pg):  # noqa: F811
    ep = ws.serving_endpoints.get(ENDPOINT)
    assert ep.route_optimized is True
    for e in ep.config.served_entities:
        assert plants.ENV_VAR not in (e.environment_vars or {}), e.name
        assert e.entity_name == f"{catalog}.fraud_ml.fraud_scoring_service"

    rec = sample_requests.to_records(sql(sample_requests.request_sql(catalog, limit=1, salt=3)))
    status, preds = EndpointClient(ws, ENDPOINT).query(rec)
    assert status == 200 and len(preds) == 1
    p = preds[0]
    assert list(p) == contract.RESPONSE_FIELDS
    assert p["authorization_id"] == rec[0]["authorization_id"]
    assert [s["source"] for s in p["scores"]] == list(contract.SOURCES)
    assert {s["source"] for s in p["scores"] if s["simulated"]} == set(contract.SIMULATED_SOURCES)
    assert all(0 <= s["score"] <= 999 for s in p["scores"])
    assert p["feature_source"] == "batch_seed"
    assert p["recommendation"] in contract.RECOMMENDATIONS
    assert p["disclaimer"] == contract.DISCLAIMER
    assert len(p["inhouse_reasons"]) == 5

    active = pg.execute("SELECT version_number, rule_version_id FROM routing.segment_routing_active WHERE segment_code = %s",
                        (p["segment_code"],)).fetchone()
    assert active, p["segment_code"]
    assert p["routing_version"] == str(active[0]) and p["rule_version_id"] == int(active[1])
