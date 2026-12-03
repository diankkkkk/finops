"""The T4P live replay parity check (src/gates/replay_parity_check.py) on its pure parts: it passes on
the fixture's scoring service answering replay requests, and fails on a non-champion version, a
1e-6 drift, online features, a missing response or an HTTP error."""
import copy

import pandas as pd
import pytest

from src.gates import plants
from src.gates import replay_parity_check as rp
from src.serving import contract
from tests.unit.test_replay_features import df, service  # noqa: F401 - fixture parity data (champion booster)


def rows(df):  # noqa: F811
    """The gate's SQL rows (statement API strings) for the fixture."""
    out = df[contract.REQUEST_FIELDS + ["inhouse_score", "inhouse_model_version"]].copy()
    out["is_card_present"], out["is_cross_border"] = out["is_card_present"].astype(str), out["is_cross_border"].astype(str)
    return out.astype(str).to_dict("records")


class FakeEndpoint:
    def __init__(self, svc, status=200):
        self.svc, self.status, self.calls = svc, status, 0

    def query(self, records, params=None):
        self.calls += 1
        if self.status != 200:
            return self.status, None
        return 200, self.svc.predict(None, pd.DataFrame(records))


def report(client, records, batch, served="4", champion="4"):
    c = rp.run_checks(client, records, batch)
    c["served_version"], c["champion_version"] = served, champion
    return c


@pytest.fixture(scope="module")
def live(df):  # noqa: F811
    records, batch = rp.replay_requests(rows(df))
    return records, batch, rp.run_checks(FakeEndpoint(service(df)), records, batch)


def test_replay_requests_carry_replay_ref(df):  # noqa: F811
    records, batch = rp.replay_requests(rows(df.head(3)))
    assert all(r[contract.REPLAY_REF] == str(r["authorization_id"]) for r in records)
    assert set(records[0]) == set(contract.REQUEST_FIELDS) | {contract.REPLAY_REF}
    assert sorted(batch) == sorted(int(a) for a in df.head(3)["authorization_id"])


def test_passes_when_the_endpoint_replays_the_champion(live):
    records, batch, c = live
    c = {**c, "served_version": "4", "champion_version": "4"}
    assert c["n_compared"] == rp.N_RECORDS and c["max_abs_diff"] <= rp.TOL and c["not_replay"] == 0, c
    assert rp.passed(c), c


def test_fails_on_a_non_champion_version(live, df):  # noqa: F811
    """The plant's shape: another version answers, so the served version is not the champion, and its
    responses carry a model version the batch scores were not computed with."""
    records, batch, c = live
    assert not rp.passed({**c, "served_version": "3", "champion_version": "4"})
    preds = [contract.decode(p) for p in service(df).predict(None, pd.DataFrame(records))]
    for p in preds:
        p["model_version"] = "issuer-old"
    m = {**rp.compare(batch, preds), "http_errors": 0, "served_version": "4", "champion_version": "4"}
    assert m["model_version_mismatch"] == rp.N_RECORDS and m["n_mismatch"] == 0 and not rp.passed(m)


def test_fails_on_drift_online_features_missing_rows_and_http_errors(live, df):  # noqa: F811
    records, batch, _ = live
    preds = [contract.decode(p) for p in service(df).predict(None, pd.DataFrame(records))]
    ok = {**rp.compare(batch, preds), "http_errors": 0, "served_version": "4", "champion_version": "4"}
    assert rp.passed(ok)

    drift = copy.deepcopy(preds)
    next(s for s in drift[7]["scores"] if s["source"] == "issuer_inhouse")["score"] += 2e-6
    assert not rp.passed({**ok, **rp.compare(batch, drift)})

    online = copy.deepcopy(preds)
    online[0]["feature_source"] = "batch_seed"
    assert not rp.passed({**ok, **rp.compare(batch, online)})

    assert not rp.passed({**ok, **rp.compare(batch, preds[:-1])})
    assert not rp.passed({**ok, "http_errors": 1})
    no_version = dict(ok)
    no_version.pop("served_version")
    assert not rp.passed(no_version)


def test_http_errors_are_counted(df):  # noqa: F811
    records, batch = rp.replay_requests(rows(df.head(rp.BATCH * 2)))
    c = rp.run_checks(FakeEndpoint(None, status=503), records, batch)
    assert c["http_errors"] == 2 and c["http_error_status"] == {"503": 2} and c["missing"] == len(batch)


def test_pick_non_champion_and_plant_registered():
    assert rp.pick_non_champion(["2", "3", "4"], "4") == "3"
    assert rp.pick_non_champion(["2", "3", "4", "5"], "4") == "5"
    assert rp.pick_non_champion(["4"], "4") is None
    assert plants.check(rp.GATE, "non_champion") == "non_champion"
