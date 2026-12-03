"""The feed simulator (src/sim/feed_simulator.py, FR-4) on its pure parts: the send order puts a hero-cohort
good authorization in every n-th slot, the pacing holds the rate over a minute (AC-5: 54 to 66 rows at 1 tps),
the host follows the endpoint's recommendation, every feed row validates against the app's AuthorizationOut,
and the micro-batches land within 2 seconds. The DDL carries every column the app reads or writes."""
import copy
import json
import re
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from src.sim import feed_simulator as fs
from src.sim import live_tables as lt

ROOT = Path(__file__).resolve().parents[2]
APP_SRC = ROOT / "app" / "src"
FIXTURE = APP_SRC / "fraud_false_decline_demo" / "backend" / "fixtures" / "authorizations.json"
DATASOURCE = APP_SRC / "fraud_false_decline_demo" / "backend" / "datasource.py"


@pytest.fixture(scope="module")
def recorded():
    """App fixture authorizations as (SQL row, endpoint response) pairs: the request columns plus context columns."""
    out = []
    for a in json.loads(FIXTURE.read_text())[:200]:
        row = {**a["request"], **{k: a["context"][k] for k in lt.CONTEXT_COLUMNS}, "mcc_group": "RET"}
        out.append((row, a["response"]))
    return out


def rows_of(recorded):
    return [r for r, _ in recorded]


def test_plan_puts_a_hero_good_in_every_nth_slot_and_never_twice(recorded):
    rows = rows_of(recorded)
    heroes = [r for r in rows if r["is_hero_cohort"] and not r["is_fraud"]][:3]
    assert heroes, "fixture has hero-cohort good authorizations"
    sent = list(fs.plan(rows, heroes, 15))
    hero_ids = [int(h["authorization_id"]) for h in heroes]
    assert [int(r["authorization_id"]) for r in sent[14::15]] == hero_ids[:len(sent[14::15])]
    ids = [int(r["authorization_id"]) for r in sent]
    assert len(ids) == len(set(ids))
    # Time order within the stream is kept.
    stream_ids = [i for i in ids if i not in hero_ids]
    assert stream_ids == [int(r["authorization_id"]) for r in rows if int(r["authorization_id"]) not in hero_ids][:len(stream_ids)]


def test_plan_puts_a_decline_in_every_nth_non_hero_slot(recorded):
    rows = rows_of(recorded)
    heroes = [r for r in rows if r["is_hero_cohort"] and not r["is_fraud"]][:3]
    hero_ids = {int(h["authorization_id"]) for h in heroes}
    declines = [r for r in rows if int(r["authorization_id"]) not in hero_ids][-20:]
    decline_ids = [int(d["authorization_id"]) for d in declines]
    sent = [int(r["authorization_id"]) for r in fs.plan(rows, heroes, 15, declines, 5)]
    for slot, aid in enumerate(sent, start=1):
        if slot % 15 == 0:
            assert aid in hero_ids, slot  # the hero slot wins over the decline slot
        elif slot % 5 == 0:
            assert aid in decline_ids, slot
        else:
            assert aid not in hero_ids and aid not in decline_ids, slot
    assert [a for a in sent if a in decline_ids] == decline_ids[:len([a for a in sent if a in decline_ids])]
    assert len(sent) == len(set(sent))
    stream_ids = [a for a in sent if a not in hero_ids and a not in decline_ids]
    expected = [int(r["authorization_id"]) for r in rows
                if int(r["authorization_id"]) not in hero_ids and int(r["authorization_id"]) not in decline_ids]
    assert stream_ids == expected[:len(stream_ids)]


def test_plan_ends_when_heroes_run_out(recorded):
    rows = rows_of(recorded)
    hero = [r for r in rows if r["is_hero_cohort"] and not r["is_fraud"]][:1]
    assert len(list(fs.plan(rows, hero, 15))) == 29  # slot 15 is the hero, slot 30 has none left


class FakeClock:
    def __init__(self, per_call_s=0.05):
        self.t, self.per_call_s = 1000.0, per_call_s

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


def scorer(recorded, clock, fail=()):
    by_id = {int(r["authorization_id"]): resp for r, resp in recorded}

    def score(request):
        clock.t += clock.per_call_s
        aid = int(request["authorization_id"])
        if aid in fail:
            return 503, None
        return 200, by_id[aid]
    return score


def test_one_minute_at_one_tps_sends_sixty(recorded):
    clock, sink = FakeClock(), []
    rows = [r for r, _ in recorded] * 2
    s = fs.run(iter(rows), scorer(recorded, clock), sink.append, run_id="77", tps=1.0, max_s=60, logic_for=lambda r: None,
               clock=clock, sleep=clock.sleep)
    assert s["sent"] == len(sink) and 54 <= len(sink) <= 66
    assert [r["event_id"] for r in sink[:2]] == ["job-77-1", "job-77-2"]  # run ids stored the gate-row way (T7)


def test_a_slow_endpoint_catches_up_to_the_rate(recorded):
    clock, sink = FakeClock(per_call_s=1.5), []
    fs.run(iter(rows_of(recorded)), scorer(recorded, clock), sink.append, run_id="1", tps=1.0, max_s=60,
           logic_for=lambda r: None, clock=clock, sleep=clock.sleep)
    assert len(sink) == 60  # every due slot is sent; sends fall behind, none are dropped


def test_max_s_caps_the_run(recorded):
    clock, sink = FakeClock(), []
    fs.run(iter(rows_of(recorded)), scorer(recorded, clock), sink.append, run_id="1", tps=2.0, max_s=10,
           logic_for=lambda r: None, clock=clock, sleep=clock.sleep)
    assert len(sink) == 20


def test_endpoint_errors_are_skipped_then_stop_the_run(recorded):
    clock, sink = FakeClock(), []
    rows = rows_of(recorded)
    one_bad = {int(rows[0]["authorization_id"])}
    s = fs.run(iter(rows[:5]), scorer(recorded, clock, fail=one_bad), sink.append, run_id="1", tps=1.0, max_s=60,
               logic_for=lambda r: None, clock=clock, sleep=clock.sleep)
    assert s["sent"] == 4 and s["errors"] == {"503": 1}
    all_bad = {int(r["authorization_id"]) for r in rows}
    with pytest.raises(SystemExit, match="endpoint errors in a row"):
        fs.run(iter(rows), scorer(recorded, clock, fail=all_bad), sink.append, run_id="1", tps=1.0, max_s=600,
               logic_for=lambda r: None, clock=clock, sleep=clock.sleep)


def test_the_host_follows_the_endpoint_recommendation(recorded):
    row, resp = next((r, x) for r, x in recorded if x["recommendation"] == "decline")
    approved = {**copy.deepcopy(resp), "recommendation": "approve"}
    now = datetime(2026, 10, 22, tzinfo=timezone.utc)
    declined = json.loads(fs.feed_row("9", 1, row, resp, None, now)["context"])
    flipped = json.loads(fs.feed_row("9", 2, row, approved, None, now)["context"])
    assert (declined["auth_status"], declined["response_code"]) == ("declined", "59")
    assert (flipped["auth_status"], flipped["response_code"]) == ("approved", "00")


def test_request_is_the_interface_shape_with_replay_ref(recorded):
    row, _ = recorded[0]
    req = lt.request_of({k: str(v) if k in ("authorization_id", "amount_requested") else v for k, v in row.items()})
    assert list(req) == [*lt.contract.REQUEST_FIELDS, "replay_ref"]
    assert req["replay_ref"] == str(row["authorization_id"]) and isinstance(req["authorization_id"], int)


def test_rules_fired_only_under_network_rules():
    row = {"amount_requested": 900.0, "payment_channel": "online", "is_card_present": False, "is_cross_border": True,
           "mcc_group": "TRV"}
    rule = {"name": "cross_border_travel", "points": 120, "when": {"is_cross_border": True, "mcc_group_in": ["TRV"]}}
    other = {"name": "big_ticket", "points": 50, "when": {"amount_gte": 5000}}
    logic = {"deciding_source": "network_di_rules", "static_rules": [rule, other]}
    assert lt.rules_fired(logic, row) == ["cross_border_travel"]
    assert lt.rules_fired({**logic, "deciding_source": "issuer_inhouse"}, row) == []
    assert lt.rules_fired(None, row) == []


def app_models():
    if str(APP_SRC) not in sys.path:
        sys.path.insert(0, str(APP_SRC))
    return pytest.importorskip("fraud_false_decline_demo.backend.models", exc_type=ImportError)


def test_every_feed_row_validates_against_the_app_model(recorded):
    models = app_models()
    now = datetime(2026, 10, 22, tzinfo=timezone.utc)
    for i, (row, resp) in enumerate(recorded):
        fr = fs.feed_row("5", i + 1, row, resp, None, now)
        assert list(fr) == list(lt.FEED_COLUMNS) and fr["injected"] is False
        item = models.AuthorizationOut.model_validate(
            {"request": json.loads(fr["request"]), "response": json.loads(fr["response"]), "context": json.loads(fr["context"])})
        assert item.request.replay_ref == str(row["authorization_id"])
        assert fr["routing_version"] == item.response.routing_version


def test_batch_writer_lands_rows_within_the_flush_window():
    batches, lock = [], threading.Lock()

    def write(b):
        with lock:
            batches.append((time.monotonic(), list(b)))
    w = fs.BatchWriter(write, flush_s=0.1)
    t0 = time.monotonic()
    for i in range(5):
        w({"i": i})
    time.sleep(0.35)
    with lock:
        assert batches and batches[0][0] - t0 < 0.3 and [r["i"] for r in batches[0][1]] == list(range(5))
    w({"i": 5})
    w.close()
    assert [r["i"] for _, b in batches for r in b] == list(range(6))


def test_batch_writer_surfaces_an_append_failure():
    def write(_):
        raise RuntimeError("PERMISSION_DENIED")
    w = fs.BatchWriter(write, flush_s=0.05)
    w({"i": 0})
    time.sleep(0.2)
    with pytest.raises(RuntimeError, match="PERMISSION_DENIED"):
        w({"i": 1})
    with pytest.raises(RuntimeError, match="PERMISSION_DENIED"):
        w.close()


def ddl_columns(stmt):
    return re.findall(r"^\s*`(\w+)` ", stmt, flags=re.M)


def test_ddl_has_every_column_the_app_reads_and_writes():
    stmts = lt.ddl_statements("cat_x")
    assert len(stmts) == 3 and all("`cat_x`" in s and "${catalog}" not in s for s in stmts)
    assert all(s.startswith("CREATE TABLE IF NOT EXISTS") for s in stmts)
    feed, pick, _ = stmts
    assert tuple(ddl_columns(feed)) == lt.FEED_COLUMNS
    src = DATASOURCE.read_text()
    append = re.search(r"INSERT INTO fraud_ops\.feed_event \(([^)]*)\)", src).group(1)
    assert {c.strip() for c in append.split(",")} <= set(ddl_columns(feed))
    picked = re.search(r"SELECT (.*) FROM fraud_ops\.injector_pick", src).group(1)
    assert {c.strip() for c in picked.split(",")} <= set(ddl_columns(pick))
    assert "picked_at" in ddl_columns(pick)


def test_feed_job_streams_long_enough_for_a_reset_an_hour_before_the_call():
    # Live audit 10/24 P1-6: a 30-minute run had stopped by call time. The run length and the job timeout move together.
    import yaml
    job = yaml.safe_load((ROOT / "resources" / "jobs_live.yml").read_text())["resources"]["jobs"]["feed_simulator"]
    params = job["tasks"][0]["spark_python_task"]["parameters"]
    minutes = float(params[params.index("--max-minutes") + 1])
    assert minutes >= 120
    assert job["timeout_seconds"] > minutes * 60


def test_the_reset_hero_leads_the_first_hero_slot(recorded):
    # Live audit round 3 P1-7: the beat 1 hero (the injector pick) was not in the feed. demo_reset passes her id, and
    # she is sent in the first hero slot; the other heroes keep their order and nobody is sent twice.
    rows = rows_of(recorded)
    heroes = [r for r in rows if r["is_hero_cohort"] and not r["is_fraud"]][:3]
    lead = heroes[-1]
    sent = list(fs.plan(rows, fs.lead_first(heroes, lead["authorization_id"]), 15))
    assert int(sent[14]["authorization_id"]) == int(lead["authorization_id"])
    ids = [int(r["authorization_id"]) for r in sent]
    assert len(ids) == len(set(ids))
    assert [int(r["authorization_id"]) for r in sent[29::15]] == [int(h["authorization_id"]) for h in heroes[:2]][:len(sent[29::15])]


def test_lead_first_uses_the_fetched_row_and_ignores_no_lead(recorded):
    rows = rows_of(recorded)
    heroes = [r for r in rows if r["is_hero_cohort"] and not r["is_fraud"]][:2]
    outsider = next(r for r in rows if int(r["authorization_id"]) not in {int(h["authorization_id"]) for h in heroes})
    assert fs.lead_first(heroes, "") == heroes
    assert fs.lead_first(heroes, outsider["authorization_id"], outsider)[0] is outsider
    assert fs.lead_first(heroes, outsider["authorization_id"], None) == heroes


def test_feed_job_takes_the_lead_hero_as_a_job_parameter():
    import yaml
    job = yaml.safe_load((ROOT / "resources" / "jobs_live.yml").read_text())["resources"]["jobs"]["feed_simulator"]
    assert {"name": "lead_authorization", "default": ""} in job["parameters"]
    params = job["tasks"][0]["spark_python_task"]["parameters"]
    assert params[params.index("--lead-authorization") + 1] == "{{job.parameters.lead_authorization}}"
    reset = (ROOT / "src" / "demo" / "reset.py").read_text()
    assert 'job_parameters={"lead_authorization": lead}' in reset and "injector_pick ORDER BY picked_at DESC" in reset
