"""AC-10 (offline part) and the graph paths behind AC-11 and AC-13, on scripted models and fake UC tools.
Loading fraud_ml.portfolio_agent@champion from the registry is the workspace half (tests/gates/test_gate2_agent.py)."""
import ast
import csv
import io
import json
import re
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from src.agent import card as C
from src.agent import copy_scorers as S
from src.agent import graph as G
from src.agent import log_agent, replay_reference as rr
from tests.unit.test_card_copy import CURRENT
from tests.unit.test_replay_reference import CUR, END, ROWS, START

ROOT = Path(__file__).resolve().parents[2]
CAT = "cat"
HERO = ["T3MXTRV", "T3OXTRV"]
T_STAR = 612.37
WIN = {"window_label": "the last 15 days", "window_start": START.isoformat() + "Z", "window_end": END.isoformat() + "Z"}


def mrow(code, source, n_good, dg, n_fraud, df):
    return {"metrics_run_id": "m-1", **WIN, "segment_code": code, "score_source": source, "n_auth": n_good + n_fraud,
            "n_good": n_good, "n_fraud": n_fraud, "declined_good": dg, "declined_fraud": df,
            "false_decline_rate": dg / n_good, "fraud_catch": df / n_fraud, "approval_rate": 0.9,
            "is_hero_segment": code in HERO, "t_star": T_STAR, "t4_run_id": "t4-run-7"}


SEGMENT = [mrow("T3OXTRV", "network_di", 1000, 180, 50, 45), mrow("T3OXTRV", "issuer_inhouse", 1000, 90, 50, 47),
           mrow("T3MXTRV", "network_di", 500, 95, 20, 18), mrow("T3MXTRV", "issuer_inhouse", 500, 40, 20, 19),
           mrow("T1PDGRO", "network_di", 20000, 900, 300, 200), mrow("T2ODRET", "network_di", 10000, 600, 100, 80)]
HERO_ROWS = [mrow("HERO", "network_di", 900, 160, 40, 37), mrow("HERO", "issuer_inhouse", 900, 90, 40, 38)]


def as_csv(rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
    return json.dumps({"format": "CSV", "value": buf.getvalue(), "truncated": False})


class FakeTool:
    def __init__(self, short_name, fn):
        self.name, self.fn, self.calls = f"{CAT}__fraud__{short_name}", fn, []

    def invoke(self, args):
        self.calls.append(args)
        return self.fn(**args)


def replay_fn(segment_codes, deciding_source, decline_threshold, review_threshold, window_start, window_end):
    ts = lambda s: G.dt.datetime.fromisoformat(s.replace("Z", ""))  # noqa: E731
    return as_csv(rr.replay(ROWS, CUR, segment_codes, deciding_source, decline_threshold, review_threshold,
                            ts(window_start), ts(window_end)))


def tools():
    return {"read_segment_metrics": FakeTool("read_segment_metrics", lambda scope: as_csv(SEGMENT if scope == "segment" else HERO_ROWS)),
            "replay_routing": FakeTool("replay_routing", replay_fn),
            "draft_routing_proposal": FakeTool("draft_routing_proposal",
                                               lambda **a: json.dumps({"format": "SCALAR", "value": C.draft_routing_proposal(**a)}))}


class FakeChat:
    """Scripted chat model: each step is a list of (tool short name, args) calls or a final answer string."""

    def __init__(self, steps):
        self.steps, self.invocations, self.bound = list(steps), 0, None

    def bind_tools(self, tools):
        self.bound = [t.name for t in tools]
        return self

    def invoke(self, msgs):
        self.invocations += 1
        step = self.steps.pop(0)
        if isinstance(step, str):
            return AIMessage(content=step)
        return AIMessage(content="", tool_calls=[{"name": f"{CAT}__fraud__{n}", "args": a, "id": f"c{self.invocations}{i}"}
                                                 for i, (n, a) in enumerate(step)])


REPLAY_ARGS = {"segment_codes": HERO, "deciding_source": "issuer_inhouse", "decline_threshold": T_STAR,
               "review_threshold": round(T_STAR - 50.0, 2), "window_start": WIN["window_start"], "window_end": WIN["window_end"]}


def models(triage_answer=None, replay_args=None):
    fast = FakeChat([[("read_segment_metrics", {"scope": "segment"})],
                     triage_answer or json.dumps({"segment_codes": HERO, "deciding_source": "issuer_inhouse"})])
    heavy = FakeChat([[("read_segment_metrics", {"scope": "hero"})], [("replay_routing", replay_args or REPLAY_ARGS)],
                      json.dumps({"proceed": True})])
    return {"triage": fast, "investigate": heavy}


def evaluate(d):
    checks = S.check_card(d)
    return {"checks": checks, "passed": all(c["passed"] for c in checks.values())}


def build(ms=None, saver=None, ts=None, pause=False):
    return G.build_graph(ms or models(), ts or tools(), evaluate, checkpointer=saver or InMemorySaver(), pause=pause)


def start(mode="run_now", thread="watch-2026-10-21", **kw):
    domain = {"pending_proposal_ids": [], "latest_metrics_run_id": "m-1",
              "current_rows": {r["segment_code"]: r for r in CURRENT}, **kw}
    return G.scan_input(thread, "901", mode=mode, **domain)


cfg = G.thread_config


# --- AC-10 -----------------------------------------------------------------------------------------------

AGENT_FILES = ["graph.py", "card.py", "prompts.py", "responses_agent.py", "copy_scorers.py", "replay_reference.py", "spend.py"]
WRITE_SQL = re.compile(r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|GRANT|TRUNCATE)\b\s+\w", re.IGNORECASE)
FORBIDDEN_IMPORTS = ("psycopg", "databricks.sdk", "requests", "urllib", "httpx", "sqlalchemy", "pyspark", "subprocess", "socket")


def _imports(path):
    tree = ast.parse(path.read_text())
    return {n.name for node in ast.walk(tree) if isinstance(node, ast.Import) for n in node.names} | \
           {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}


def test_agent_logged_with_three_read_only_tools():
    res = log_agent.resources(CAT, "databricks-claude-sonnet-5-5", "databricks-claude-haiku-5-5")
    assert sorted(r.to_dict()["function"][0]["name"] for r in res if r.type.value == "function") == \
        sorted(f"{CAT}.fraud.{n}" for n in G.TOOL_NAMES)
    assert sorted(r.to_dict()["serving_endpoint"][0]["name"] for r in res if r.type.value == "serving_endpoint") == \
        ["databricks-claude-haiku-5-5", "databricks-claude-sonnet-5-5"]
    assert len(res) == 5
    assert not [r for r in log_agent.PIP_REQUIREMENTS if "[binary]" in r]  # FIPS on serverless
    assert [Path(p).name for p in log_agent.code_paths()] == ["src", "fins_coworker"]
    # The graph binds exactly the three UC functions, and nothing else can be bound.
    assert {t for names in G.NODE_TOOLS.values() for t in names} == set(G.TOOL_NAMES)
    with pytest.raises(AssertionError):
        G.build_graph(models(), {**tools(), "write_routing": FakeTool("write_routing", lambda: None)}, evaluate)
    ms = models()
    build(ms).invoke(start(), cfg("watch-2026-10-21"))
    assert ms["triage"].bound == [f"{CAT}__fraud__read_segment_metrics"]
    assert ms["investigate"].bound == [f"{CAT}__fraud__read_segment_metrics", f"{CAT}__fraud__replay_routing"]
    # Static: no SQL write, Lakebase connection or Jobs call is reachable from a tool or the graph.
    for name in AGENT_FILES:
        mods = _imports(ROOT / "src/agent" / name)
        assert not [m for m in mods if m.startswith(FORBIDDEN_IMPORTS)], (name, mods)
        text = (ROOT / "src/agent" / name).read_text()
        assert not WRITE_SQL.search(re.sub(r'""".*?"""', "", text, flags=re.S)), name
        assert "jobs." not in text and "run_now(" not in text, name
    assert _imports(ROOT / "src/agent/card.py") == {"json"}  # the UC Python function body
    for fn in ("read_segment_metrics.sql", "replay_routing.sql"):
        body = re.sub(r"--.*", "", (ROOT / "src/schema/functions" / fn).read_text().split("RETURN\n", 1)[1])
        assert not WRITE_SQL.search(body), fn
    from mlflow.pyfunc import ResponsesAgent

    from src.agent.responses_agent import PortfolioAgent
    assert issubclass(PortfolioAgent, ResponsesAgent)


def test_column_types_pinned_to_the_sql():
    for fn in ("read_segment_metrics.sql", "replay_routing.sql"):
        sql = (ROOT / "src/schema/functions" / fn).read_text()
        cols = re.findall(r"(\w+) (STRING|BIGINT|DOUBLE|BOOLEAN|TIMESTAMP)", re.search(r"RETURNS TABLE \((.*?)\)\nCOMMENT", sql, re.S).group(1))
        for col, typ in cols:
            assert (col in G.INT_COLS) == (typ == "BIGINT"), col
            assert (col in G.FLOAT_COLS) == (typ == "DOUBLE"), col
            assert (col in G.BOOL_COLS) == (typ == "BOOLEAN"), col


def test_request_tags_per_node():
    assert G.request_tags("triage", 901) == {"project": "fraud-false-decline-demo", "feature": "portfolio_agent.triage",
                                              "agent_run_id": "901"}
    assert G.NODE_TIER == {"triage": "fast", "investigate": "heavy"}


# --- graph paths ---------------------------------------------------------------------------------------

KIT_NODES = {"entry", "investigate", "gather", "tools", "classify", "pre_decision", "decide", "post_decision_pre_draft",
             "draft"}


def test_graph_is_the_kit_case_lifecycle():
    assert KIT_NODES | {"finish"} <= set(build().get_graph().nodes)
    assert KIT_NODES | {"pause_for_human", "human_approve"} <= set(build(pause=True).get_graph().nodes)


def test_run_now_drafts_then_the_proposal_thread_waits_and_confirms():
    saver = InMemorySaver()
    ms = models()
    out = build(ms, saver=saver).invoke(start(), cfg("watch-2026-10-21"))
    assert G.outcome(out) == "drafted" and out["classification"] == "propose"
    assert list(out["_lifecycle"]) == ["entry", "investigate", "gather", "tools", "gather", "tools", "gather", "classify",
                                       "pre_decision", "decide", "post_decision_pre_draft", "draft", "complete"]
    d = out["card_draft"]
    assert all(c["passed"] for c in S.check_card(d).values())
    assert d["numbers"]["decline_threshold"] == T_STAR and d["replay_rows"] == out["replay"]
    assert out["recommended_action"] == {"segment_codes": HERO, "deciding_source": "issuer_inhouse", "decline_threshold": T_STAR}
    assert [e["event"] for e in out["trail"]] == ["metrics_read", "candidate_selected", "replay_run", "card_drafted"]
    assert (ms["triage"].invocations, ms["investigate"].invocations) == (2, 3)
    # The runner persists, then seeds the proposal thread; it pauses at the kit's human_approve.
    pg = build(saver=saver, pause=True)
    snap = G.seed_proposal_thread(pg, out, "prop-20261021-1", "d" * 64)
    assert snap.next == ("human_approve",) and snap.interrupts
    assert snap.interrupts[0].value["decision_draft"]["proposal_digest"] == "d" * 64
    assert G.outcome(snap.values) == "pending_approval"
    assert snap.values["trail"][-1]["event"] == "proposal_recorded"
    done = pg.invoke(Command(resume={"decision": "approved"}), cfg("prop-20261021-1"))
    assert done["approval_response"] == {"decision": "approved"} and done["done"]
    final = G.confirm_applied(pg, "prop-20261021-1", "2")
    assert G.outcome(final) == "routing_version_confirmed" and final["applied_version"] == "2"
    assert final["trail"][-1]["event"] == "routing_version_confirmed"
    assert G.outcome(G.confirm_applied(pg, "prop-20261021-1", None)) == "routing_version_not_found"


def test_scheduled_run_dedupes_with_no_model_call():
    ms = models()
    g = build(ms)
    for _ in range(2):
        out = g.invoke(start("scheduled", pending_proposal_ids=["prop-20261021-1"]), cfg("watch-2026-10-21"))
        assert G.outcome(out) == "no_change" and out["_lifecycle"][-1] == "halted"
    assert [e["event"] for e in out["trail"]] == ["no_change", "no_change"]
    assert (ms["triage"].invocations, ms["investigate"].invocations) == (0, 0)
    ms2 = models()
    out = build(ms2).invoke(start("scheduled", thread="w", last_seen_metrics_run_id="m-1"), cfg("w"))
    assert G.outcome(out) == "no_change" and ms2["triage"].invocations == ms2["investigate"].invocations == 0


def test_a_new_scan_on_the_watch_thread_starts_clean():
    saver = InMemorySaver()
    ts = tools()
    worse = lambda **a: as_csv([{**r, "net_good_declines_avoided": 0} for r in json_rows(replay_fn(**a))])  # noqa: E731
    ts["replay_routing"] = FakeTool("replay_routing", worse)
    assert G.outcome(build(saver=saver, ts=ts).invoke(start(), cfg("watch-2026-10-21"))) == "no_gain"
    out = build(saver=saver).invoke(start(), cfg("watch-2026-10-21"))
    assert G.outcome(out) == "drafted" and len([c for c in out["inv_calls"] if c["name"] == "replay_routing"]) == 1


@pytest.mark.parametrize("args", [{**REPLAY_ARGS, "decline_threshold": 600.0, "review_threshold": 600.0},
                                  {**REPLAY_ARGS, "window_start": "2026-09-13T00:00:00Z"},
                                  {**REPLAY_ARGS, "segment_codes": ["T3OXTRV"]},
                                  {**REPLAY_ARGS, "deciding_source": "plaid"}])
def test_replay_arguments_not_from_tool_outputs_are_rejected(args):
    out = build(models(replay_args=args)).invoke(start(thread="w"), cfg("w"))
    assert G.outcome(out) == "arguments_rejected" and not out.get("card_draft")


def test_candidate_must_meet_the_triage_rule():
    ms = models(triage_answer=json.dumps({"segment_codes": ["T1PDGRO"], "deciding_source": "issuer_inhouse"}))
    out = build(ms).invoke(start(thread="w"), cfg("w"))
    assert G.outcome(out) == "no_candidate" and ms["investigate"].invocations == 0


def test_tool_not_bound_to_the_node_is_refused():
    ms = models()
    ms["triage"].steps.insert(0, [("replay_routing", REPLAY_ARGS)])
    with pytest.raises(G.ToolRefused):
        build(ms).invoke(start(thread="w"), cfg("w"))
    ms = models()
    ms["investigate"].steps.insert(0, [("draft_routing_proposal", {})])
    with pytest.raises(G.ToolRefused):
        build(ms).invoke(start(thread="w"), cfg("w"))


def test_no_gain_drafts_nothing():
    ts = tools()
    worse = lambda **a: as_csv([{**r, "net_good_declines_avoided": 0} for r in json_rows(replay_fn(**a))])  # noqa: E731
    ts["replay_routing"] = FakeTool("replay_routing", worse)
    out = build(ts=ts).invoke(start(thread="w"), cfg("w"))
    assert G.outcome(out) == "no_gain" and not out.get("card_draft") and ts["draft_routing_proposal"].calls == []


def test_failing_card_is_not_drafted():
    ts = tools()
    ts["draft_routing_proposal"] = FakeTool("draft_routing_proposal", lambda **a: json.dumps(
        {"format": "SCALAR", "value": C.draft_routing_proposal(**a).replace("Drafted for your review", "We drafted this")}))
    out = build(ts=ts).invoke(start(thread="w"), cfg("w"))
    assert G.outcome(out) == "copy_check_failed" and out["trail"][-1]["event"] == "copy_check_failed"
    assert out.get("decision_draft") is None


def json_rows(text):
    return list(csv.DictReader(io.StringIO(json.loads(text)["value"])))


# --- per-segment rule (prop-20261022-1, live 10/22) ----------------------------------------------------------

def live_row(code, source, n_good, dg, n_fraud, df, hero=True):
    return {**mrow(code, source, n_good, dg, n_fraud, df), "is_hero_segment": hero}


# fraud.segment_metrics sm-1010924097477395 (the last 15 days to 10/12), hero segments, plus the rest pooled.
LIVE = [live_row("T3MXTRV", "network_di", 5128, 898, 67, 63), live_row("T3MXTRV", "issuer_inhouse", 5128, 228, 67, 62),
        live_row("T3OXTRV", "network_di", 10346, 1757, 443, 410), live_row("T3OXTRV", "issuer_inhouse", 10346, 1062, 443, 426),
        live_row("T3PXTRV", "network_di", 19107, 1274, 303, 271), live_row("T3PXTRV", "issuer_inhouse", 19107, 1921, 303, 281),
        live_row("REST", "network_di", 1_000_000, 2400, 5000, 4000, hero=False)]


def test_each_routed_segment_must_qualify_on_its_own():
    # Pooled, all three pass; on its own T3PXTRV declines more good customers under the issuer model (1,921 vs 1,274)
    # and T3MXTRV catches one fraud fewer (62 vs 63 of 67).
    assert G.segment_failures(LIVE, ["T3MXTRV", "T3OXTRV", "T3PXTRV"]) == {
        "T3MXTRV": "issuer_catches_less_fraud", "T3PXTRV": "issuer_declines_more_good"}
    assert not G.qualifies(LIVE, ["T3OXTRV", "T3PXTRV"]) and not G.qualifies(LIVE, ["T3MXTRV", "T3OXTRV", "T3PXTRV"])
    assert G.qualifies(LIVE, ["T3OXTRV"])


def test_a_pick_with_a_failing_segment_halts_with_the_reason():
    ms = models(triage_answer=json.dumps({"segment_codes": ["T3MXTRV", "T3OXTRV"], "deciding_source": "issuer_inhouse"}))
    ts = tools()
    seg = [r for r in SEGMENT if r["segment_code"] != "T3MXTRV" or r["score_source"] == "network_di"] + \
          [mrow("T3MXTRV", "issuer_inhouse", 500, 120, 20, 19)]  # issuer declines more good customers in T3MXTRV
    ts["read_segment_metrics"] = FakeTool("read_segment_metrics", lambda scope: as_csv(seg if scope == "segment" else HERO_ROWS))
    out = build(ms, ts=ts).invoke(start(thread="w"), cfg("w"))
    assert G.outcome(out) == "no_candidate" and ms["investigate"].invocations == 0
    assert out["trail"][-1]["event"] == "no_candidate"


def test_a_segment_the_replay_shows_harmed_drafts_nothing():
    ts = tools()
    harmed = lambda **a: as_csv([{**r, "net_good_declines_avoided": -5} if r["segment_code"] == "T3MXTRV" else r  # noqa: E731
                                 for r in json_rows(replay_fn(**a))])
    ts["replay_routing"] = FakeTool("replay_routing", harmed)
    out = build(ts=ts).invoke(start(thread="w"), cfg("w"))
    assert G.outcome(out) == "segment_no_gain" and not out.get("card_draft") and ts["draft_routing_proposal"].calls == []
