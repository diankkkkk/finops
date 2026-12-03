"""Gate 2 portfolio agent, workspace half (AC-9, AC-10, AC-11, AC-12, AC-13). The parent runs these after
deploying the merged gate-2 branch and running create_functions, apply_grants_gate2, configure_gateway and
log_portfolio_agent. They drive bundle jobs and assert on UC, Lakebase and registry state, not exit codes.
"""
import datetime as dt
import json
import re
from decimal import Decimal

import pytest

from src.agent import graph as G
from src.agent import replay_reference as rr
from src.common import segments
from tests.gates.conftest import PROFILE, REPO, TARGET, run_bundle_job

pytestmark = pytest.mark.timeout(1200)
HEAVY, FAST = "databricks-claude-sonnet-5-5", "databricks-claude-haiku-5-5"
TEST_START, TEST_END = "2026-09-28T00:00:00Z", "2026-10-13T00:00:00Z"  # the T4 test split, half-open
INPUTS = [  # three fixed replay inputs (AC-9)
    (list(segments.HERO_SEGMENTS), "issuer_inhouse", 700.0, 700.0, TEST_START, TEST_END),
    (["T3OXTRV"], "plaid", 650.0, 600.0, TEST_START, "2026-10-06T00:00:00Z"),
    (["T1PDGRO", "T2ODRET"], "ews", 800.0, 800.0, "2026-10-01T00:00:00Z", TEST_END),
]
EXACT = {"n_auth", "n_good", "n_fraud", "declined_good_current", "declined_good_proposed", "approvals_recovered",
         "newly_declined_good", "net_good_declines_avoided", "fraud_caught_current", "fraud_caught_proposed"}


def bundle_var(name):
    import yaml

    for path in [REPO / "databricks.yml", *sorted((REPO / "resources").glob("*.yml"))]:
        doc = yaml.safe_load(path.read_text()) or {}
        if name in (doc.get("variables") or {}) and "default" in doc["variables"][name]:
            return doc["variables"][name]["default"]
    return json.loads((REPO / ".databricks" / "bundle" / TARGET / "variable-overrides.json").read_text())[name]


@pytest.fixture(scope="module")
def agent_sp():
    return bundle_var("agent_sp_application_id")


def _ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)


def _array(codes):
    return "array(" + ", ".join(f"'{c}'" for c in codes) + ")"


def test_uc_function_tools_read_only_and_match_reference(sql, catalog, agent_sp):
    run_bundle_job("create_functions")
    run_bundle_job("apply_grants_gate2")
    for fn in G.TOOL_NAMES:
        grants = sql(f"SHOW GRANTS ON FUNCTION `{catalog}`.`fraud`.`{fn}`")
        execute = {g["Principal"] for g in grants if g["ActionType"] in ("EXECUTE", "ALL PRIVILEGES")}
        owner = sql(f"DESCRIBE FUNCTION EXTENDED `{catalog}`.`fraud`.`{fn}`")
        owners = {r["function_desc"].split(":", 1)[1].strip() for r in owner if r["function_desc"].startswith("Owner:")}
        assert execute - owners == {agent_sp}, (fn, execute, owners)
    for fn in ("read_segment_metrics.sql", "replay_routing.sql"):
        body = (REPO / "src/schema/functions" / fn).read_text().split("RETURN\n", 1)[1]
        assert not re.search(r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|GRANT|TRUNCATE)\b\s+\w", re.sub(r"--.*", "", body), re.I)

    t = lambda s, n: f"`{catalog}`.`{s}`.`{n}`"  # noqa: E731
    cur = {r["seg"]: {"deciding_source": r["src"], "decline_threshold": float(r["dec"])} for r in sql(
        f"""SELECT get_json_object(condition_logic, '$.segment_code') AS seg, get_json_object(condition_logic, '$.deciding_source') AS src,
                   get_json_object(condition_logic, '$.decline_threshold') AS dec
            FROM {t('fraud', 'rule_version')} WHERE rule_version_status = 'active' AND NOT is_fallback_rule""")}
    for codes, source, decline, review, start, end in INPUTS:
        live = sql(f"""SELECT * FROM {t('fraud', 'replay_routing')}({_array(codes)}, '{source}', {decline}, {review},
                       TIMESTAMP'{start[:19]}', TIMESTAMP'{end[:19]}')""")
        rows = [{"segment_code": r["segment_code"], "request_timestamp": _ts(r["request_timestamp"]),
                 "amount_requested": r["amount_requested"], "is_fraud": r["is_fraud"] == "true",
                 "fraud_score": float(r["fraud_score"]) if r["fraud_score"] else None,
                 "issuer_inhouse_score": float(r["issuer_inhouse_score"]) if r["issuer_inhouse_score"] else None,
                 "network_di_score": float(r["network_di_score"]) if r["network_di_score"] else None,
                 "plaid_score": float(r["plaid_score"]) if r["plaid_score"] else None,
                 "ews_score": float(r["ews_score"]) if r["ews_score"] else None}
                for r in sql(f"""SELECT e.segment_code, date_format(e.request_timestamp, "yyyy-MM-dd'T'HH:mm:ss.SSSSSS") AS request_timestamp,
                                        CAST(e.amount_requested AS STRING) AS amount_requested, e.is_fraud, e.fraud_score,
                                        w.issuer_inhouse_score, w.network_di_score, w.plaid_score, w.ews_score
                                 FROM {t('idm_ext', 'v_authorization_enriched')} e
                                 JOIN {t('idm_ext', 'v_score_wide')} w ON w.authorization_id = e.authorization_id
                                 WHERE array_contains({_array(codes)}, e.segment_code)
                                   AND e.request_timestamp >= TIMESTAMP'{start[:19]}' AND e.request_timestamp < TIMESTAMP'{end[:19]}'""")]
        ref = rr.replay(rows, cur, codes, source, decline, review, _ts(start), _ts(end))
        assert [r["segment_code"] for r in live] == [r["segment_code"] for r in ref], codes
        for got, want in zip(live, ref):
            for col in rr.COLUMNS[1:]:
                if col in EXACT:
                    assert int(got[col]) == want[col], (codes, got["segment_code"], col)
                else:
                    assert abs(Decimal(got[col]) - Decimal(str(want[col]))) <= Decimal("0.01"), (codes, got["segment_code"], col)


def test_agent_logged_with_three_read_only_tools_champion(catalog):
    import mlflow
    from mlflow.pyfunc import ResponsesAgent

    mlflow.set_tracking_uri(f"databricks://{PROFILE}")
    mlflow.set_registry_uri(f"databricks-uc://{PROFILE}")
    client = mlflow.MlflowClient()
    mv = client.get_model_version_by_alias(f"{catalog}.fraud_ml.portfolio_agent", "champion")
    model = mlflow.models.Model.load(f"models:/{catalog}.fraud_ml.portfolio_agent@champion")
    res = model.resources["databricks"]
    assert sorted(f["name"] for f in res["function"]) == sorted(G.function_names(catalog))
    assert sorted(e["name"] for e in res["serving_endpoint"]) == sorted([HEAVY, FAST])
    assert set(res) == {"function", "serving_endpoint"}
    loaded = mlflow.pyfunc.load_model(f"models:/{catalog}.fraud_ml.portfolio_agent/{mv.version}")
    assert isinstance(loaded.unwrap_python_model(), ResponsesAgent)


def _proposals(sql, catalog):
    return sql(f"SELECT proposal_id, proposed_by, segment_codes, card, copy_check, thread_id FROM `{catalog}`.`fraud_ops`.`routing_proposal` "
               "ORDER BY created_at")


def _pending(sql, catalog):
    return sql(f"""SELECT p.proposal_id FROM `{catalog}`.`fraud_ops`.`routing_proposal` p
                   LEFT ANTI JOIN `{catalog}`.`fraud_ops`.`routing_change_audit` a ON a.proposal_id = p.proposal_id""")


def test_run_now_drafts_one_attested_proposal(sql, catalog, agent_sp, ws):
    assert not _pending(sql, catalog), "AC-11 needs no pending proposal"
    before = {r["proposal_id"] for r in _proposals(sql, catalog)}
    run_bundle_job("portfolio_agent", mode="run_now")
    new = [r for r in _proposals(sql, catalog) if r["proposal_id"] not in before]
    assert len(new) == 1, new
    p = new[0]
    assert sorted(json.loads(p["segment_codes"])) == sorted(segments.HERO_SEGMENTS)
    assert p["proposed_by"] == agent_sp and p["thread_id"] == p["proposal_id"]
    checks = json.loads(p["copy_check"])["checks"]
    assert len(checks) == 6 and all(c["passed"] for c in checks.values()), checks
    # The commit author is the agent SP (the attestor's check, P10).
    start = sql(f"""SELECT CAST(created_at - INTERVAL 10 MINUTES AS STRING) AS start
                    FROM `{catalog}`.`fraud_ops`.`routing_proposal` WHERE proposal_id = '{p['proposal_id']}'""")[0]["start"]
    ver = sql(f"""SELECT _commit_version FROM table_changes('`{catalog}`.`fraud_ops`.`routing_proposal`', TIMESTAMP '{start}')
                  WHERE proposal_id = '{p['proposal_id']}' AND _change_type = 'insert'""")[0]["_commit_version"]
    hist = sql(f"DESCRIBE HISTORY `{catalog}`.`fraud_ops`.`routing_proposal`")
    assert {h["userName"] for h in hist if h["version"] == ver} == {agent_sp}
    # The kit checkpoint for the proposal thread waits at human_approve (Lakebase schema agent).
    snap = _checkpoint(ws, p["proposal_id"], pause=True)
    assert snap.next == ("human_approve",), snap.next


def _checkpoint(ws, thread_id, pause):
    """A thread's checkpoint, read as the deployer without setup (no write to schema agent)."""
    from src.agent.run_agent import lakebase_saver
    from tests.unit.test_agent_graph import evaluate, models, tools

    with lakebase_saver(bundle_var("lakebase_project_id"), "fraud_online", ws, setup=False) as saver:
        return G.build_graph(models(), tools(), evaluate, checkpointer=saver, pause=pause).get_state(G.thread_config(thread_id))


def test_scheduled_run_dedupes_while_pending(sql, catalog, ws):
    assert _pending(sql, catalog), "AC-13 needs a pending proposal (run AC-11 first)"
    before = len(_proposals(sql, catalog))
    since = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    for _ in range(2):
        run_bundle_job("portfolio_agent", mode="scheduled")
    assert len(_proposals(sql, catalog)) == before
    calls = sql(f"""SELECT count(*) AS n FROM system.serving.endpoint_usage u
                    JOIN system.serving.served_entities s ON s.served_entity_id = u.served_entity_id
                    WHERE s.endpoint_name = '{HEAVY}' AND u.request_time >= TIMESTAMP'{since}'
                      AND u.usage_context['feature'] LIKE 'portfolio_agent.%'""")
    assert int(calls[0]["n"]) == 0
    watch = _checkpoint(ws, f"watch-{dt.datetime.now(dt.timezone.utc):%Y-%m-%d}", pause=False).values
    assert [e["event"] for e in watch["trail"][-2:]] == ["no_change", "no_change"]


def _usage(sql, run_id):
    return sql(f"""SELECT s.endpoint_name, u.requester, u.usage_context['project'] AS project,
                          u.usage_context['feature'] AS feature
                   FROM system.serving.endpoint_usage u
                   JOIN system.serving.served_entities s ON s.served_entity_id = u.served_entity_id
                   WHERE s.endpoint_name IN ('{HEAVY}', '{FAST}') AND u.usage_context['agent_run_id'] = '{run_id}'""")


def test_model_calls_through_two_gateway_tiers(sql, catalog, agent_sp, ws):
    import time

    from databricks.sdk.service.serving import AiGatewayRateLimitKey, AiGatewayRateLimitRenewalPeriod

    from src.agent import configure_gateway as cg

    # The tiers: usage tracking, the ops inference table and the agent SP's rate limit (FR-9).
    for tier, name in (("heavy", HEAVY), ("fast", FAST)):
        gw = ws.serving_endpoints.get(name).ai_gateway
        assert gw and gw.usage_tracking_config and gw.usage_tracking_config.enabled, name
        table = gw.inference_table_config
        assert table and table.enabled, name
        assert (table.catalog_name, table.schema_name, table.table_name_prefix) == (catalog, "fraud_ops", cg.TIERS[tier]["prefix"]), name
        ours = [r for r in gw.rate_limits or [] if r.key == AiGatewayRateLimitKey.SERVICE_PRINCIPAL and r.principal == agent_sp]
        assert [(r.calls, r.renewal_period) for r in ours] == [(cg.TIERS[tier]["calls_per_minute"],
                                                                AiGatewayRateLimitRenewalPeriod.MINUTE)], (name, gw.rate_limits)

    # The AC-11 run: its calls, by node and tier, from system.serving.endpoint_usage (it lags, so poll).
    runs = sql(f"SELECT agent_run_id FROM `{catalog}`.`fraud_ops`.`routing_proposal` ORDER BY created_at DESC LIMIT 1")
    assert runs, "AC-12 needs the AC-11 proposal"
    run_id = runs[0]["agent_run_id"]
    deadline = time.monotonic() + 900
    while True:
        calls = _usage(sql, run_id)
        if {r["feature"] for r in calls} >= {f"portfolio_agent.{n}" for n in G.NODE_TIER}:
            break
        assert time.monotonic() < deadline, f"no usage rows for both nodes of agent run {run_id}: {calls}"
        time.sleep(60)
    # requester is "the name or email" of the calling principal; for an SP, its application id or display name.
    names = {agent_sp, *(sp.display_name for sp in ws.service_principals.list(filter=f"applicationId eq '{agent_sp}'"))}
    want = {f"portfolio_agent.{node}": {"heavy": HEAVY, "fast": FAST}[tier] for node, tier in G.NODE_TIER.items()}
    for c in calls:
        assert c["project"] == G.PROJECT, c
        assert want.get(c["feature"]) == c["endpoint_name"], c
        assert c["requester"] in names, (c, names)
