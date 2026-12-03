"""AC-9 and AC-10: champion aliases and Ray training tags; one issuer_inhouse score event per
authorization with the champion version. Run after build_features_and_train.
"""
import datetime as dt

import pytest
import yaml

from tests.gates.conftest import PROFILE, REPO

CFG = yaml.safe_load((REPO / "src" / "data" / "config" / "generator.yml").read_text())
pytestmark = pytest.mark.timeout(900)


@pytest.fixture(scope="module")
def mlflow_client():
    import mlflow
    mlflow.set_tracking_uri(f"databricks://{PROFILE}")
    mlflow.set_registry_uri(f"databricks-uc://{PROFILE}")
    return mlflow.MlflowClient()


def expected_bounds():
    start = dt.date.fromisoformat(CFG["start_date"])
    day = lambda n: (start + dt.timedelta(days=n - 1)).isoformat()  # noqa: E731
    return {f"{k}_{edge}": day(v[i]) for k, v in CFG["splits"].items() for i, edge in ((0, "start"), (1, "end"))}


def test_champion_aliases_and_ray_training_tags(mlflow_client, catalog):
    mv = mlflow_client.get_model_version_by_alias(f"{catalog}.fraud_ml.issuer_inhouse_xgb", "champion")
    run = mlflow_client.get_run(mv.run_id)
    tags = run.data.tags
    assert tags.get("trainer") == "ray"
    assert tags.get("ray_version", "").count(".") >= 1
    assert "-ml-" in tags.get("dbr_ml_version", ""), tags.get("dbr_ml_version")
    assert tags.get("dbr_version", "unknown") != "unknown"
    for k, v in expected_bounds().items():
        if k.split("_")[0] in ("train", "validation", "test"):
            assert tags.get(k) == v, f"{k}: {tags.get(k)} != {v}"
    svc = mlflow_client.get_model_version_by_alias(f"{catalog}.fraud_ml.fraud_scoring_service", "champion")
    assert svc.version


def test_batch_inhouse_scores_complete(mlflow_client, sql, catalog):
    version = mlflow_client.get_model_version_by_alias(f"{catalog}.fraud_ml.issuer_inhouse_xgb", "champion").version
    r = sql(f"""WITH s AS (
          SELECT s.authorization_id, count(*) AS n, max(s.reason_code) AS reason, min(s.model_version) AS v_min,
                 max(s.model_version) AS v_max
          FROM `{catalog}`.`fraud`.`score_event` s
          JOIN `{catalog}`.`idm_ext`.`score_event_ext` x ON x.score_event_id = s.score_event_id AND x.score_source = 'issuer_inhouse'
          GROUP BY s.authorization_id)
        SELECT count(*) AS auths,
          sum(CASE WHEN s.n = 1 AND s.reason IS NOT NULL AND s.v_min = '{version}' AND s.v_max = '{version}' THEN 0 ELSE 1 END) AS bad
        FROM `{catalog}`.`transaction`.`authorization` a LEFT JOIN s USING (authorization_id)""")[0]
    print(r)
    assert int(r["auths"]) > 0 and int(r["bad"]) == 0
