"""AC-16: the Lakebase online store seed is complete and labeled batch_seed, routing matches
rule_version version 1, and the bundle has no RTM or Kafka job. Run after seed_online_store."""
import json
import re

import pytest
import yaml

from tests.gates.conftest import REPO, bundle_var

pytestmark = pytest.mark.timeout(600)


@pytest.fixture(scope="module")
def pg(ws):
    import psycopg
    endpoint = f"projects/{bundle_var('lakebase_project_id')}/branches/production/endpoints/primary"
    host = ws.postgres.get_endpoint(name=endpoint).status.hosts.host
    token = ws.postgres.generate_database_credential(endpoint=endpoint).token
    conn = psycopg.connect(host=host, dbname="fraud_online", user=ws.current_user.me().user_name, password=token,
                           sslmode="require", connect_timeout=30)
    yield conn
    conn.close()


def one(conn, q):
    return conn.execute(q).fetchone()[0]


def test_seed_complete_and_labeled_batch(pg, sql, catalog):
    c = f"`{catalog}`"
    n_pan = int(sql(f"SELECT count(*) AS n FROM {c}.cardholder.pan_record")[0]["n"])
    n_acct = int(sql(f"SELECT count(*) AS n FROM {c}.cardholder.cardholder_account")[0]["n"])
    assert one(pg, "SELECT count(*) FROM features.card_features") == n_pan
    assert one(pg, "SELECT count(DISTINCT pan_record_id) FROM features.card_features") == n_pan
    assert one(pg, "SELECT count(*) FROM features.vendor_signals") == n_acct
    assert one(pg, "SELECT count(*) FROM features.card_features WHERE feature_source <> 'batch_seed'") == 0

    uc = {r["rule_code"]: r for r in sql(f"""
        SELECT r.rule_code, v.rule_version_id, v.fraud_rule_id, v.version_number, v.condition_logic
        FROM {c}.fraud.rule_version v JOIN {c}.fraud.fraud_rule r USING (fraud_rule_id)
        WHERE v.version_number = '1' AND v.rule_version_status = 'active'""")}
    cur = pg.execute("SELECT segment_code, deciding_source, decline_threshold, review_threshold, static_rules, "
                     "fraud_rule_id, rule_version_id, version_number FROM routing.segment_routing_active")
    lb = {r[0]: r for r in cur.fetchall()}
    assert len(lb) == 73 and set(lb) == set(uc)
    for code, (seg, src, dec, rev, rules, rid, vid, ver) in lb.items():
        u, logic = uc[code], json.loads(uc[code]["condition_logic"])
        assert (int(u["fraud_rule_id"]), int(u["rule_version_id"]), u["version_number"]) == (rid, vid, ver), code
        assert (logic["deciding_source"], float(logic["decline_threshold"]), float(logic["review_threshold"])) == (src, dec, rev)
        assert rules == logic["static_rules"], code


def test_bundle_has_no_rtm_or_kafka_job():
    pattern = re.compile(r"kafka|confluent|rtm|real.?time|readStream", re.I)
    for f in sorted((REPO / "resources").glob("*.yml")):
        jobs = (yaml.safe_load(f.read_text()) or {}).get("resources", {}).get("jobs", {})
        for key, job in jobs.items():
            text = yaml.safe_dump(job)
            assert not pattern.search(key) and not pattern.search(text), f"{f.name}: job {key} looks like RTM/Kafka"
