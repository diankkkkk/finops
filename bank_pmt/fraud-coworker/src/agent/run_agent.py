"""Portfolio agent runner (FR-7, FR-8): the portfolio_agent job, run_as the agent SP (Q2).

mode=scheduled|run_now scans on thread watch-<date> (graph.py, the kit case lifecycle without the pause).
A passing draft is appended to fraud_ops.routing_proposal here, by runner code as the agent SP, never by a tool.
The runner then seeds thread proposal_id, which pauses at the kit's human_approve. mode=resume (the app
triggers it after an approval) reads fraud.rule_version for the proposed rows, resumes the thread only
when the new version is there, and records routing_version_confirmed. It writes nothing to routing.
Only current pending proposals hold a scan at no_change: one whose drafted routing or replay no longer
matches today's is superseded by state (supersede.py) and does not block a fresh draft.

The checkpointer is PostgresSaver on Lakebase schema agent, built fresh per run on a fresh OAuth token
(the Disputes pattern). Every SQL statement is parameterized; the catalog comes from the bundle variable.
"""
import contextlib
import datetime as dt
import hashlib
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.agent import graph as G  # noqa: E402
from src.agent import spend  # noqa: E402
from src.agent import supersede  # noqa: E402
from src.common import t7safe  # noqa: E402
from src.agent.supersede import SparkStore  # noqa: E402
from src.common import config  # noqa: E402

MODES = ("scheduled", "run_now", "resume")
LAKEBASE_SCHEMA = "agent"


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def proposal_digest(proposal_id, segment_codes, current_rows, proposed_rows, replay, evidence_refs):
    """sha256 of the canonical JSON the Data model names. The broker attests this exact value (FR-10)."""
    body = {"proposal_id": proposal_id, "segment_codes": segment_codes, "current_rows": current_rows,
            "proposed_rows": proposed_rows, "replay": replay, "evidence_refs": evidence_refs}
    return hashlib.sha256(canonical(body).encode()).hexdigest()


# --- reads and the one write, as the agent SP --------------------------------------------------------------

def sql(catalog):
    t = lambda schema, name: config.table(catalog, schema, name)  # noqa: E731
    return {
        "latest_metrics": f"SELECT max_by(metrics_run_id, computed_at) AS metrics_run_id FROM {t('fraud', 'segment_metrics')}",
        "current_rows": supersede.sql(catalog)["active_rows"],
        "proposals_today": f"SELECT count(*) AS n FROM {t('fraud_ops', 'routing_proposal')} WHERE startswith(proposal_id, :prefix) AND run_id IS NULL",
        "applied": f"""SELECT max(CAST(version_number AS INT)) AS version FROM {t('fraud', 'rule_version')}
                      WHERE array_contains(from_json(:rule_version_ids, 'ARRAY<BIGINT>'), rule_version_id)
                        AND rule_version_status = 'active'""",
        "insert": f"""INSERT INTO {t('fraud_ops', 'routing_proposal')}
                     (proposal_id, created_at, proposed_by, proposed_by_name, agent_run_id, thread_id, mlflow_trace_id,
                      segment_codes, current_rows, proposed_rows, replay, card, evidence_refs, trail, proposal_digest,
                      copy_check)
                     VALUES (:proposal_id, CAST(:created_at AS TIMESTAMP), :proposed_by, :proposed_by_name, :agent_run_id,
                             :thread_id, :mlflow_trace_id, from_json(:segment_codes, 'ARRAY<STRING>'), :current_rows,
                             :proposed_rows, :replay, :card, from_json(:evidence_refs, 'ARRAY<STRING>'), :trail,
                             :proposal_digest, :copy_check)""",
    }


def read_current_rows(store, q):
    return supersede.read_active_rows(store, q["current_rows"])


def next_proposal_id(store, q, today):
    prefix = f"prop-{today:%Y%m%d}-"
    return f"{prefix}{int(store.query(q['proposals_today'], prefix=prefix)[0]['n']) + 1}"


def trail_rows(events):
    """TrailRow shape (seq, event, source, time HH:MM:SS, content_hash) for the app's proposals screen."""
    return [{"seq": i, "event": e["event"], "source": e["source"], "time": e["time"][11:19], "content_hash": e["content_hash"]}
            for i, e in enumerate(events, 1)]


def proposal_record(scan, proposal_id, *, proposed_by, proposed_by_name, agent_run_id, created_at, trace_id=None):
    """The fraud_ops.routing_proposal row for a drafted scan. Every figure is a field of the draft (tool outputs)."""
    d, codes = scan["card_draft"], scan["segment_codes"]
    current = [scan["current_rows"][c] for c in codes]
    metrics_run_id = scan["metrics"][0]["metrics_run_id"]
    evidence = [f"segment_metrics:{metrics_run_id}", f"t4:{scan['hero']['t4_run_id']}",
                f"replay:{hashlib.sha256(canonical(d['replay_rows']).encode()).hexdigest()[:16]}"]
    digest = proposal_digest(proposal_id, codes, current, d["proposed_rows"], d["replay"], evidence)
    events = list(scan.get("trail") or []) + [G.event("proposal_recorded", "fraud_ops.routing_proposal", proposal_id)]
    card = {"title": d["title"], **d["card"], "numbers": d["numbers"], "replay_rows": d["replay_rows"]}
    return {"proposal_id": proposal_id, "created_at": created_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "proposed_by": proposed_by, "proposed_by_name": proposed_by_name, "agent_run_id": t7safe.run_ref(agent_run_id),
            "thread_id": proposal_id, "mlflow_trace_id": trace_id, "segment_codes": canonical(codes),
            "current_rows": canonical(current), "proposed_rows": canonical(d["proposed_rows"]),
            "replay": canonical(d["replay"]), "card": canonical(t7safe.rounded(card)), "evidence_refs": canonical(evidence),
            "trail": canonical(trail_rows(events)), "proposal_digest": digest,
            "copy_check": canonical(scan["copy_check"])}


# --- Lakebase checkpointer ----------------------------------------------------------------------------------

@contextlib.contextmanager
def lakebase_saver(project, database, workspace=None, setup=True):
    """PostgresSaver on schema agent, on a fresh connection and a fresh OAuth token for this run only.
    setup=False reads an existing checkpoint without creating tables (gate tests, as the deployer)."""
    import psycopg
    from databricks.sdk import WorkspaceClient
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row

    w = workspace or WorkspaceClient()
    endpoint = f"projects/{project}/branches/production/endpoints/primary"
    host = w.postgres.get_endpoint(name=endpoint).status.hosts.host
    token = w.postgres.generate_database_credential(endpoint=endpoint).token
    with psycopg.connect(host=host, dbname=database, user=w.current_user.me().user_name, password=token,
                         sslmode="require", autocommit=True, prepare_threshold=0, row_factory=dict_row,
                         options=f"-c search_path={LAKEBASE_SCHEMA}") as conn:
        saver = PostgresSaver(conn)
        if setup:
            saver.setup()
        yield saver


# --- one run ------------------------------------------------------------------------------------------------

@dataclass
class Env:
    catalog: str
    store: Any                          # query(sql, **params) -> [dict]; execute(sql, **params)
    saver: Any                          # langgraph checkpointer
    models: dict                        # {"triage": fast tier, "investigate": heavy tier}
    tools: dict                         # graph.uc_tools()
    evaluate: Callable[[dict], dict]    # copy_scorers.evaluate_card
    principal: str                      # the run's own principal (current_user.me().user_name)
    principal_name: str
    agent_sp_application_id: str        # var.agent_sp_application_id
    clock: Callable[[], dt.datetime] = field(default=lambda: dt.datetime.now(dt.timezone.utc))
    trace_id: Callable[[], Any] = field(default=lambda: None)


def execute(mode, proposal_id, agent_run_id, env: Env):
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    # The attestor checks the commit author too (FR-10); refuse to draft as anyone but the agent SP.
    if env.principal != env.agent_sp_application_id:
        raise PermissionError(f"portfolio_agent must run as the agent SP, not {env.principal}")
    q = sql(env.catalog)
    proposal_graph = G.build_graph(env.models, env.tools, env.evaluate, checkpointer=env.saver, pause=True)
    if mode == "resume":
        return resume(env, q, proposal_graph, proposal_id)

    now = env.clock()
    watch = f"watch-{now:%Y-%m-%d}"
    scan_graph = G.build_graph(env.models, env.tools, env.evaluate, checkpointer=env.saver, pause=False)
    current_rows = read_current_rows(env.store, q)
    live, superseded = supersede.current_pending(env.store, env.catalog, current_rows)
    pending = [r["proposal_id"] for r in live]
    latest = env.store.query(q["latest_metrics"])[0]["metrics_run_id"]
    scan = scan_graph.invoke(G.scan_input(watch, agent_run_id, mode=mode, pending_proposal_ids=pending,
                                          latest_metrics_run_id=latest, current_rows=current_rows),
                             G.thread_config(watch))
    result = {"mode": mode, "thread_id": watch, "outcome": G.outcome(scan), "proposal_id": None,
              "trail": [e["event"] for e in scan.get("trail") or []], "superseded": superseded}
    if result["outcome"] != "drafted":
        return result
    pid = next_proposal_id(env.store, q, now)
    rec = proposal_record(scan, pid, proposed_by=env.principal, proposed_by_name=env.principal_name,
                          agent_run_id=agent_run_id, created_at=now, trace_id=env.trace_id())
    env.store.execute(q["insert"], **rec)
    snap = G.seed_proposal_thread(proposal_graph, scan, pid, rec["proposal_digest"])
    return {**result, "thread_id": pid, "proposal_id": pid, "proposal_digest": rec["proposal_digest"],
            "outcome": G.outcome(snap.values), "next": list(snap.next)}


def resume(env, q, proposal_graph, proposal_id):
    if not proposal_id:
        raise ValueError("mode=resume needs proposal_id")
    cfg = G.thread_config(proposal_id)
    snap = proposal_graph.get_state(cfg)
    if snap.next != ("human_approve",):
        return {"mode": "resume", "thread_id": proposal_id, "proposal_id": proposal_id, "outcome": G.outcome(snap.values) or "not_found"}
    ids = [r["rule_version_id"] for r in snap.values["card_draft"]["proposed_rows"]]
    version = env.store.query(q["applied"], rule_version_ids=canonical(ids))[0]["version"]
    if version is None:  # no approval has written the version yet: the thread stays paused
        return {"mode": "resume", "thread_id": proposal_id, "proposal_id": proposal_id, "outcome": "routing_version_not_found"}
    from langgraph.types import Command

    proposal_graph.invoke(Command(resume={"decision": "approved", "routing_version": str(version)}), cfg)
    final = G.confirm_applied(proposal_graph, proposal_id, version)
    return {"mode": "resume", "thread_id": proposal_id, "proposal_id": proposal_id, "outcome": G.outcome(final),
            "applied_version": final["applied_version"]}


# --- AI Gateway status (G7) ---------------------------------------------------------------------------------
# configure_gateway is not approved (Spencer, 10/22), so the agent never needs it. Each run reads the tiers'
# gateway config, read-only, and reports what is absent. A missing feature or a failed read never stops the run.

def gateway_status(configs, agent_sp):
    """{tier: {endpoint, usage_tracking, inference_table, agent_rate_limit, absent}} from
    {tier: (endpoint, AiGatewayConfig | None | Exception)}. A feature is None when the config could not be read."""
    out = {}
    for tier, (endpoint, cfg) in configs.items():
        if isinstance(cfg, Exception):
            out[tier] = {"endpoint": endpoint, "usage_tracking": None, "inference_table": None, "agent_rate_limit": None,
                         "absent": ["unreadable"], "error": f"{type(cfg).__name__}: {cfg}"[:200]}
            continue
        usage = getattr(cfg, "usage_tracking_config", None)
        table = getattr(cfg, "inference_table_config", None)
        limits = getattr(cfg, "rate_limits", None) or []
        found = {"usage_tracking": bool(usage and usage.enabled),
                 "inference_table": bool(table and table.enabled),
                 "agent_rate_limit": any(getattr(r.key, "value", r.key) == "service_principal" and r.principal == agent_sp
                                         for r in limits)}
        out[tier] = {"endpoint": endpoint, **found, "absent": [k for k, v in found.items() if not v]}
    return out


def read_gateway_status(w, settings):
    configs = {}
    for tier, endpoint in (("heavy", settings.llm_heavy_endpoint), ("fast", settings.llm_fast_endpoint)):
        try:
            configs[tier] = (endpoint, w.serving_endpoints.get(endpoint).ai_gateway)
        except Exception as e:  # noqa: BLE001  the status is a note, never a reason to stop
            configs[tier] = (endpoint, e)
    status = gateway_status(configs, settings.agent_sp_application_id)
    for tier, st in status.items():
        if st["absent"]:
            print(f"GATEWAY {tier} tier {st['endpoint']}: absent {', '.join(st['absent'])}; the agent runs without them")
    return status


@dataclass(frozen=True)
class Settings:
    """Workspace wiring. The job passes it as arguments; the logged ResponsesAgent reads FRAUD_DEMO_* variables."""
    catalog: str
    agent_sp_application_id: str
    llm_heavy_endpoint: str
    llm_fast_endpoint: str
    lakebase_project: str
    lakebase_database: str = "fraud_online"
    model_budget_tokens: int = spend.DEFAULT_RUN_BUDGET_TOKENS  # the agent SP's model-token ceiling per run (G9)
    llm_gateway_model: str = ""  # Rev 3 F8: the fraud-agent AI Gateway model service; empty keeps the serving endpoints

    @classmethod
    def from_environment(cls):
        e = os.environ
        return cls(e["FRAUD_DEMO_CATALOG"], e["FRAUD_DEMO_AGENT_SP"], e["FRAUD_DEMO_LLM_HEAVY"], e["FRAUD_DEMO_LLM_FAST"],
                   e["FRAUD_DEMO_LAKEBASE_PROJECT"], e.get("FRAUD_DEMO_LAKEBASE_DATABASE", "fraud_online"),
                   int(e.get("FRAUD_DEMO_AGENT_BUDGET_TOKENS", spend.DEFAULT_RUN_BUDGET_TOKENS)))


def run(settings, mode, proposal_id=None, agent_run_id=None):
    """Build the workspace Env (Spark as the run's principal, a fresh Lakebase saver, both tiers, the three tools)."""
    import mlflow
    from databricks.sdk import WorkspaceClient
    from pyspark.sql import SparkSession

    from src.agent import copy_scorers

    w = WorkspaceClient()
    # Serverless script jobs have no default experiment; the draft node logs to MLflow (10/22, first live run).
    if not mlflow.get_experiment_by_name(f"/Users/{w.current_user.me().user_name}/fraud-demo-mlflow/portfolio_agent"):
        w.workspace.mkdirs(f"/Users/{w.current_user.me().user_name}/fraud-demo-mlflow")
    mlflow.set_experiment(f"/Users/{w.current_user.me().user_name}/fraud-demo-mlflow/portfolio_agent")
    me = w.current_user.me()
    run_id = agent_run_id or dt.datetime.now(dt.timezone.utc).strftime("local-%Y%m%dT%H%M%S")  # no 13+ digit run (T7)
    mlflow.langchain.autolog()
    gateway = read_gateway_status(w, settings)
    budget = spend.OperatorBudget(settings.model_budget_tokens)
    with lakebase_saver(settings.lakebase_project, settings.lakebase_database, w) as saver:
        env = Env(catalog=settings.catalog, store=SparkStore(SparkSession.builder.getOrCreate()), saver=saver,
                  models=G.tier_models(settings.llm_heavy_endpoint, settings.llm_fast_endpoint, run_id,
                                       operator=settings.agent_sp_application_id, budget=budget,
                                       gateway_model=settings.llm_gateway_model),
                  tools=G.uc_tools(settings.catalog), evaluate=copy_scorers.evaluate_card, principal=me.user_name,
                  principal_name=me.display_name or me.user_name,
                  agent_sp_application_id=settings.agent_sp_application_id, trace_id=mlflow.get_last_active_trace_id)
        result = execute(mode, proposal_id, run_id, env)
    used = budget.summary(G.actor(settings.agent_sp_application_id, run_id))
    if result.get("outcome") == "budget_spent":
        print(f"BUDGET portfolio_agent {used['operator']}: {used['tokens']} of {used['ceiling']} model tokens spent; "
              "the run stopped before the next model call and drafted nothing")
    return {**result, "gateway": gateway, "spend": used}


def main():
    ap = config.parser(__doc__)
    ap.add_argument("--mode", choices=MODES, default="scheduled")
    ap.add_argument("--proposal-id", default="")
    ap.add_argument("--agent-run-id", default="", help="the Jobs run id ({{job.run_id}})")
    ap.add_argument("--agent-sp-application-id", required=True)
    ap.add_argument("--llm-heavy-endpoint", required=True)
    ap.add_argument("--llm-fast-endpoint", required=True)
    ap.add_argument("--lakebase-project", required=True)
    ap.add_argument("--lakebase-database", default="fraud_online")
    ap.add_argument("--model-budget-tokens", type=int, default=spend.DEFAULT_RUN_BUDGET_TOKENS)
    ap.add_argument("--llm-gateway-model", default="", help="AI Gateway model service for every agent call (Rev 3 F8)")
    args = ap.parse_args()
    settings = Settings(config.check_catalog(args), args.agent_sp_application_id, args.llm_heavy_endpoint,
                        args.llm_fast_endpoint, args.lakebase_project, args.lakebase_database, args.model_budget_tokens,
                        args.llm_gateway_model)
    result = run(settings, args.mode, args.proposal_id or None, args.agent_run_id or None)
    print("PORTFOLIO_AGENT " + json.dumps(result, default=str))


if __name__ == "__main__":
    main()
