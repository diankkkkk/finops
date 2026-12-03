"""Portfolio agent graph (FR-7, Design Agent graph) on the fins-coworker-kit case lifecycle
(fins_coworker.compile_langgraph, in-process engine; parent note 8). Wrapped by responses_agent.py.

Design node -> kit stage: load -> entry, triage (fast tier) -> investigate, investigate (heavy tier) -> the
gather/tools loop, then classify (code checks on the tool results) and decide, draft -> draft,
await_approval -> human_approve. persist and verify_applied are runner code (src/agent/run_agent.py):
the scan runs on thread watch-<date> and ends at finish; the runner appends fraud_ops.routing_proposal, then
seeds thread proposal_id, which pauses at human_approve until the app resumes it.
The only tools are the three read-only UC functions (FR-6), from UCFunctionToolkit. The agent never
writes routing. The models choose the cohort and the arguments; code checks every argument against tool outputs.
"""
import csv
import datetime as dt
import hashlib
import io
import json
import operator
from collections.abc import Mapping
from typing import Annotated, Callable, TypedDict

from fins_coworker import (ClassificationResult, GatherResult, GraphDependencies, GraphRunMode, NodeDelta,
                           compile_langgraph)
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage, messages_from_dict, messages_to_dict

from src.agent import prompts, spend
from src.agent.card import pattern_ratio, review_threshold, segment_check

TOOL_NAMES = ("read_segment_metrics", "replay_routing", "draft_routing_proposal")
NODE_TOOLS = {"triage": ("read_segment_metrics",), "investigate": ("read_segment_metrics", "replay_routing"),
              "draft": ("draft_routing_proposal",)}
NODE_TIER = {"triage": "fast", "investigate": "heavy"}
PROJECT = "fraud-false-decline-demo"
MAX_TOOL_STEPS = 6  # model turns per node (triage tool loop; the investigate gather rounds)

# Column types of the two table functions (pinned to the SQL RETURNS by tests/unit/test_agent_graph.py).
INT_COLS = {"n_auth", "n_good", "n_fraud", "declined_good", "declined_fraud", "declined_good_current",
            "declined_good_proposed", "approvals_recovered", "newly_declined_good", "net_good_declines_avoided",
            "fraud_caught_current", "fraud_caught_proposed"}
FLOAT_COLS = {"false_decline_rate", "fraud_catch", "approval_rate", "t_star", "fraud_loss_current", "fraud_loss_proposed",
              "fraud_loss_delta", "avg_ticket", "revenue_kept", "avg_fraud_amount"}
BOOL_COLS = {"is_hero_segment"}


def function_names(catalog):
    return [f"{catalog}.fraud.{n}" for n in TOOL_NAMES]


def short(tool_name):
    """UCFunctionToolkit names tools catalog__schema__function."""
    return tool_name.split("__")[-1].split(".")[-1]


def uc_tools(catalog, client=None):
    """{short name: tool} for exactly the three UC functions."""
    import os

    from databricks_langchain import UCFunctionToolkit

    # unitycatalog-ai truncates function results at 100 rows; read_segment_metrics(scope='segment') returns 290
    # (72 segments x 4 sources, 10/22), and the agent refuses a truncated read, so lift the cap for these tools.
    for var in ("UCAI_DATABRICKS_SERVERLESS_EXECUTION_RESULT_ROW_LIMIT", "UCAI_DATABRICKS_WAREHOUSE_EXECUTE_FUNCTION_ROW_LIMIT"):
        os.environ.setdefault(var, "1000")
    kw = {"client": client} if client is not None else {}
    tools = {short(t.name): t for t in UCFunctionToolkit(function_names=function_names(catalog), **kw).tools}
    assert tuple(sorted(tools)) == tuple(sorted(TOOL_NAMES)), sorted(tools)
    return tools


def actor(operator, agent_run_id):
    """The kit's acting identity for a run: the agent SP is the operator its tokens count against (G9)."""
    return {"analyst": operator, "run": f"portfolio_agent.{agent_run_id}"}


def request_tags(node, agent_run_id, operator=None):
    """The FR-9 tags; with an operator, also the kit's tag set (tier, analyst, run) for per-operator attribution."""
    tags = {"project": PROJECT, "feature": f"portfolio_agent.{node}", "agent_run_id": str(agent_run_id)}
    if operator is None:
        return tags
    return {**spend.kit_tags(NODE_TIER[node], actor(operator, agent_run_id)), **tags}


def tier_models(heavy_endpoint, fast_endpoint, agent_run_id, operator=None, budget=None, gateway_model=""):
    """One chat model per model node, each carrying the FR-9 request tags for AI Gateway usage tracking. With a
    budget (spend.OperatorBudget) each model checks the operator's ceiling before a call and meters it after.
    With `gateway_model` (a three-level AI Gateway model service, Demo PRD Rev 3 F8) every node calls that service
    through the AI Gateway route; empty keeps the two serving endpoints."""
    from databricks_langchain import ChatDatabricks

    endpoint = {"heavy": heavy_endpoint, "fast": fast_endpoint}
    if gateway_model:
        models = {node: ChatDatabricks(model=gateway_model, use_ai_gateway=True) for node in NODE_TIER}
    else:
        # No temperature: the Claude 5.5 endpoints reject the parameter (10/22, first live run).
        models = {node: ChatDatabricks(model=endpoint[tier],
                                       # In the request body: extra_params go straight to the OpenAI client, which
                                       # rejects an unknown usage_context argument (10/22, first live run).
                                       extra_params={"extra_body": {"usage_context": request_tags(node, agent_run_id, operator)}})
                  for node, tier in NODE_TIER.items()}
    if budget is None:
        return models
    return {node: spend.Metered(m, budget, actor(operator, agent_run_id)) for node, m in models.items()}


def _cast(col, v):
    if v is None or v == "":
        return None
    if col in INT_COLS:
        return int(float(v))
    if col in FLOAT_COLS:
        return float(v)
    if col in BOOL_COLS:
        return v if isinstance(v, bool) else str(v).lower() == "true"
    return v


def parse_rows(text):
    """Rows from a UC table function tool result ({"format": "CSV", "value": ...}) or a JSON list."""
    data = json.loads(text) if isinstance(text, str) else text
    if isinstance(data, dict):
        if data.get("truncated"):
            raise ValueError("tool result truncated")
        data = list(csv.DictReader(io.StringIO(data["value"])))
    return [{k: _cast(k, v) for k, v in r.items()} for r in data]


def parse_scalar(text):
    data = json.loads(text) if isinstance(text, str) else text
    return json.loads(data["value"]) if isinstance(data, dict) and "value" in data else data


def event(name, source, payload=None):
    body = json.dumps(payload if payload is not None else name, sort_keys=True, default=str)
    return {"event": name, "source": source, "time": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "content_hash": hashlib.sha256(body.encode()).hexdigest()[:12]}


class AgentState(TypedDict, total=False):
    """Domain state beside the kit's framework state. No key may share a kit node name (draft, tools, ...)."""
    mode: str                       # scheduled | run_now | resume
    agent_run_id: str
    thread_id: str
    pending_proposal_ids: list[str]
    latest_metrics_run_id: str
    last_seen_metrics_run_id: str
    current_rows: dict[str, dict]   # segment_code -> active routing row (RoutingRow shape), read by the runner
    metrics: list[dict]
    segment_codes: list[str]
    deciding_source: str
    inv_messages: list[dict]        # the heavy-tier conversation, as langchain message dicts
    inv_pending: list[dict]         # tool calls from the last gather round
    inv_calls: list[dict]           # [{name, args, out}] tool results of the investigate loop
    hero: dict
    replay: list[dict]
    card_draft: dict
    copy_check: dict
    proposal_id: str
    proposal_digest: str
    applied_version: str
    outcome: str                    # set by confirm_applied; otherwise outcome() reads the kit state
    trail: Annotated[list[dict], operator.add]


# Run-scoped keys, reset by entry so a watch thread never carries one scan's results into the next.
RUN_KEYS = {"metrics": None, "segment_codes": None, "deciding_source": None, "inv_messages": [], "inv_pending": [],
            "inv_calls": [], "hero": None, "replay": None, "card_draft": None, "copy_check": None, "outcome": None}


class ToolRefused(Exception):
    pass


def budget_halt(e, node):
    """A spent model budget ends the run with outcome budget_spent and says so in the trail (G9)."""
    return NodeDelta.halt("budget_spent", {"trail": [event("budget_spent", f"spend_ledger.{node}",
                                                           {"operator": e.operator, "spent": e.spent, "ceiling": e.ceiling})]})


# A repeated call (same tool, same arguments) is not run again: the model gets this note instead of a second copy of a
# result it already holds. The fast tier re-read read_segment_metrics three times in one triage on go/fins-demo
# (10/28, 49K characters each, 220K of the run's 400K tokens).
REPEAT_NOTE = "Same call as before, with the same arguments; its result is above and has not changed. Answer from it."


def call_key(name, args):
    return name, json.dumps(args, sort_keys=True, default=str)


def tool_loop(model, tools, system, user):
    """Let the model call the node's tools until it answers. Returns (answer, [(name, args, result)]), one entry per
    distinct call."""
    bound = model.bind_tools(list(tools.values()))
    by_name = {t.name: t for t in tools.values()}
    msgs, calls, seen = [SystemMessage(system), HumanMessage(user)], [], set()
    for _ in range(MAX_TOOL_STEPS):
        ai = bound.invoke(msgs)
        msgs.append(ai)
        if not ai.tool_calls:
            return message_text(ai.content), calls
        for tc in ai.tool_calls:
            if tc["name"] not in by_name:
                raise ToolRefused(f"tool {tc['name']} is not bound to this node")
            key = call_key(tc["name"], tc["args"])
            if key in seen:
                msgs.append(ToolMessage(content=REPEAT_NOTE, tool_call_id=tc["id"]))
                continue
            seen.add(key)
            out = by_name[tc["name"]].invoke(tc["args"])
            calls.append((short(tc["name"]), tc["args"], out))
            msgs.append(ToolMessage(content=str(out), tool_call_id=tc["id"]))
    raise ToolRefused(f"no answer after {MAX_TOOL_STEPS} tool steps")


def message_text(content):
    """The answer text of a model message. With extended thinking the content is a list of blocks (reasoning, then
    text); only the text blocks are the answer (10/22, first live triage)."""
    if isinstance(content, str):
        s = content.strip()
        if not (s.startswith('[{"type"') or s.startswith("[{'type'")):
            return content
        try:  # the blocks can arrive serialized as a JSON string (ChatDatabricks, 10/22)
            content = json.loads(s)
        except ValueError:
            return content
    parts = [b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") in ("text", "output_text")]
    parts += [b for b in content if isinstance(b, str)]
    return "".join(parts)


def _answer(text):
    """The node's JSON answer as an object. Models sometimes wrap it in a one-item list or return a bare list of
    segment codes (10/22, first live triage); both are normalized. The pick is still checked in code (qualifies)."""
    text = text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    data = json.loads(text)
    if isinstance(data, list):
        if len(data) == 1 and isinstance(data[0], dict):
            return data[0]
        if all(isinstance(x, str) for x in data):
            return {"segment_codes": data}
        raise ValueError(f"unexpected answer list: {text[:200]}")
    return data


def _pooled(rows, codes, source, num, den):
    rs = [r for r in rows if r["segment_code"] in codes and r["score_source"] == source]
    d = sum(r[den] for r in rs)
    return sum(r[num] for r in rs) / d if d else None


def segment_failures(metrics, codes):
    """{segment: why it fails} for each candidate segment, on the tool output. Each routed segment on its own must
    have a network FDR at least 2x the rest, an issuer FDR below the network's, and an issuer catch no worse. A
    pooled check let a segment that declines more good customers ride with a strong one (prop-20261022-1: T3PXTRV
    -647 net beside T3OXTRV +695, live 10/22)."""
    _, _, fdr_rest = pattern_ratio(metrics, codes)
    checks = {c: segment_check(metrics, c, fdr_rest) for c in codes}
    return {c: why for c, why in checks.items() if why}


def qualifies(metrics, codes):
    """Design triage rule, checked in code on the tool output: network FDR at least 2x the rest, issuer catch no
    worse, pooled and in every routed segment, and in every routed segment the issuer declines fewer good customers."""
    known = {r["segment_code"] for r in metrics}
    if not codes or not set(codes) <= known:
        return False
    _, fdr_in, fdr_rest = pattern_ratio(metrics, codes)
    catch_issuer = _pooled(metrics, codes, "issuer_inhouse", "declined_fraud", "n_fraud")
    catch_network = _pooled(metrics, codes, "network_di", "declined_fraud", "n_fraud")
    pooled = fdr_rest > 0 and fdr_in >= 2 * fdr_rest and catch_issuer is not None and catch_issuer >= catch_network
    return pooled and not segment_failures(metrics, codes)


def replay_failures(replay, codes):
    """Candidate segments whose own replay row declines more good customers or catches less fraud than today."""
    return sorted(r["segment_code"] for r in replay if r["segment_code"] in codes and
                  (r["net_good_declines_avoided"] < 0 or r["fraud_caught_proposed"] < r["fraud_caught_current"]))


def _same_ts(a, b):
    norm = lambda s: dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")).replace(tzinfo=None)  # noqa: E731
    return norm(a) == norm(b)


def thaw(value):
    """The kit hands nodes frozen state (MappingProxyType, tuples); domain code works on plain values."""
    if isinstance(value, Mapping):
        return {k: thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [thaw(v) for v in value]
    return value


def _hero_and_replays(s):
    calls = s.get("inv_calls") or []
    heroes = [parse_rows(c["out"]) for c in calls if c["name"] == "read_segment_metrics" and c["args"].get("scope") == "hero"]
    hero = heroes[-1][0] if heroes and heroes[-1] else None
    replays = [(c["args"], parse_rows(c["out"])) for c in calls if c["name"] == "replay_routing"]
    return hero, replays


def _valid_replay(s, hero, replays):
    """The last replay whose arguments are exactly the candidate and the hero t* and window (never typed by the model)."""
    ok = [rows for a, rows in replays
          if sorted(a.get("segment_codes") or []) == s["segment_codes"] and a.get("deciding_source") == s["deciding_source"]
          and float(a.get("decline_threshold", -1)) == hero["t_star"]
          and float(a.get("review_threshold", -1)) == review_threshold(hero["t_star"])
          and _same_ts(a.get("window_start"), hero["window_start"]) and _same_ts(a.get("window_end"), hero["window_end"])]
    return ok[-1] if ok else None


def build_graph(models: dict, tools: dict, evaluate: Callable[[dict], dict], checkpointer=None, pause=False):
    """models: {"triage": fast-tier chat model, "investigate": heavy-tier chat model}. tools: uc_tools().
    evaluate(card_draft) runs the copy scorers (copy_scorers.evaluate_card).
    pause=False compiles the scan (draft -> finish); pause=True the proposal thread (draft -> human_approve)."""
    assert set(tools) == set(TOOL_NAMES), sorted(tools)
    node_tools = {n: {k: tools[k] for k in names} for n, names in NODE_TOOLS.items()}
    investigate_tools = {t.name: t for t in node_tools["investigate"].values()}

    def node(fn):
        def run(ctx):
            out = fn(thaw(ctx.state))
            return out if isinstance(out, NodeDelta) else NodeDelta(out)
        return run

    def load(s):
        if s.get("pending_proposal_ids"):
            return NodeDelta.halt("no_change", {**RUN_KEYS, "trail": [event("no_change", "fraud_ops.routing_proposal", s["pending_proposal_ids"])]})
        if s["mode"] == "scheduled" and s.get("latest_metrics_run_id") == s.get("last_seen_metrics_run_id"):
            return NodeDelta.halt("no_change", {**RUN_KEYS, "trail": [event("no_change", "fraud.segment_metrics", s.get("latest_metrics_run_id"))]})
        return {**RUN_KEYS, "last_seen_metrics_run_id": s.get("latest_metrics_run_id")}

    def triage(s):
        try:
            answer, calls = tool_loop(models["triage"], node_tools["triage"], prompts.TRIAGE, "Review the latest metrics.")
        except spend.BudgetSpent as e:
            return budget_halt(e, "triage")
        reads = [parse_rows(out) for name, args, out in calls if name == "read_segment_metrics" and args.get("scope") == "segment"]
        if not reads:
            return NodeDelta.halt("no_candidate", {"trail": [event("metrics_not_read", "fraud.read_segment_metrics")]})
        metrics = reads[-1]
        pick = _answer(answer)
        codes = sorted(pick.get("segment_codes") or [])
        source = pick.get("deciding_source", "issuer_inhouse")
        ok = source == "issuer_inhouse" and qualifies(metrics, codes) and set(codes) <= set(s["current_rows"])
        trail = [event("metrics_read", "fraud.segment_metrics", metrics[0]["metrics_run_id"] if metrics else None)]
        if not ok:
            why = segment_failures(metrics, codes) if codes and set(codes) <= {r["segment_code"] for r in metrics} else {}
            return NodeDelta.halt("no_candidate", {"metrics": metrics, "trail": trail + [event("no_candidate", "triage",
                                                                                                 {"codes": codes, "why": why})]})
        return {"metrics": metrics, "segment_codes": codes, "deciding_source": source,
                "trail": trail + [event("candidate_selected", "fraud.segment_metrics", codes)]}

    def gather(ctx):
        """One heavy-tier turn with the investigate tools bound; tool calls go to the kit's tools stage."""
        s = thaw(ctx.state)
        if s.get("inv_messages"):
            msgs = messages_from_dict(s["inv_messages"])
        else:
            user = prompts.INVESTIGATE.format(segment_codes=s["segment_codes"], deciding_source=s["deciding_source"])
            msgs = [SystemMessage("Check the candidate."), HumanMessage(user)]
        try:
            ai = models["investigate"].bind_tools(list(node_tools["investigate"].values())).invoke(msgs)
        except spend.BudgetSpent as e:
            return GatherResult(pending_tools=False, delta=budget_halt(e, "investigate"))
        msgs.append(ai)
        return GatherResult(pending_tools=bool(ai.tool_calls),
                            delta=NodeDelta({"inv_messages": messages_to_dict(msgs), "inv_pending": list(ai.tool_calls)}))

    def run_tools(s):
        msgs, calls = messages_from_dict(s["inv_messages"]), list(s.get("inv_calls") or [])
        seen = {call_key(c["name"], c["args"]) for c in calls}  # calls carry short names
        for tc in s["inv_pending"]:
            if tc["name"] not in investigate_tools:
                raise ToolRefused(f"tool {tc['name']} is not bound to this node")
            if call_key(short(tc["name"]), tc["args"]) in seen:
                msgs.append(ToolMessage(content=REPEAT_NOTE, tool_call_id=tc["id"]))
                continue
            seen.add(call_key(short(tc["name"]), tc["args"]))
            out = investigate_tools[tc["name"]].invoke(tc["args"])
            calls.append({"name": short(tc["name"]), "args": tc["args"], "out": out})
            msgs.append(ToolMessage(content=str(out), tool_call_id=tc["id"]))
        return {"inv_messages": messages_to_dict(msgs), "inv_pending": [], "inv_calls": calls}

    def classify(ctx):
        """Code, not the model, classifies the candidate (C13); the model's last answer is advisory."""
        s = thaw(ctx.state)
        hero, replays = _hero_and_replays(s)
        used = tuple(c["name"] for c in s.get("inv_calls") or [])
        if hero is None:
            return ClassificationResult("hero_metrics_not_read", tools_used=used)
        replay = _valid_replay(s, hero, replays)
        if replay is None:
            return ClassificationResult("arguments_rejected", tools_used=used)
        total = next(r for r in replay if r["segment_code"] == "ALL")
        if total["net_good_declines_avoided"] <= 0 or total["fraud_caught_proposed"] < total["fraud_caught_current"]:
            return ClassificationResult("no_gain", tools_used=used)
        if replay_failures(replay, s["segment_codes"]):
            return ClassificationResult("segment_no_gain", tools_used=used)
        return ClassificationResult("propose", tools_used=used)

    def decide(s):
        hero, replays = _hero_and_replays(s)
        kind = s["classification"]
        if kind in ("hero_metrics_not_read", "arguments_rejected"):
            source = "fraud.read_segment_metrics" if hero is None else "fraud.replay_routing"
            return NodeDelta.halt("arguments_rejected", {"hero": hero, "trail": [event(
                "hero_metrics_not_read" if hero is None else "replay_arguments_rejected", source)]})
        replay = _valid_replay(s, hero, replays)
        total = next(r for r in replay if r["segment_code"] == "ALL")
        trail = [event("replay_run", "fraud.replay_routing", total)]
        if kind == "segment_no_gain":
            failed = replay_failures(replay, s["segment_codes"])
            return NodeDelta.halt(kind, {"hero": hero, "replay": replay, "trail": trail + [event(kind, "fraud.replay_routing", failed)]})
        if kind != "propose":
            return NodeDelta.halt(kind, {"hero": hero, "replay": replay, "trail": trail + [event(kind, "fraud.replay_routing", total)]})
        action = {"segment_codes": s["segment_codes"], "deciding_source": s["deciding_source"], "decline_threshold": hero["t_star"]}
        return {"hero": hero, "replay": replay, "recommended_action": action, "trail": trail}

    def draft(s):
        codes = s["segment_codes"]
        # Network rows for every segment, plus the issuer rows for the hero segments, so the card can say why a
        # hero segment was left out.
        pattern = [r for r in s["metrics"] if r["score_source"] == "network_di" or
                   (r["score_source"] == "issuer_inhouse" and r.get("is_hero_segment"))]
        args = {"pattern_json": json.dumps(pattern, default=str),
                "replay_json": json.dumps(s["replay"], default=str),
                "current_rows_json": json.dumps([s["current_rows"][c] for c in codes], default=str),
                "deciding_source": s["deciding_source"], "decline_threshold": s["hero"]["t_star"]}
        d = parse_scalar(node_tools["draft"]["draft_routing_proposal"].invoke(args))
        check = evaluate(d)
        if not check["passed"]:
            return NodeDelta.halt("copy_check_failed", {"card_draft": d, "copy_check": check,
                                                        "trail": [event("copy_check_failed", "copy_scorers", check)]})
        return {"card_draft": d, "copy_check": check, "decision_draft": {"title": d["title"], "segment_codes": codes},
                "trail": [event("card_drafted", "fraud.draft_routing_proposal", d["title"])]}

    deps = GraphDependencies(entry=node(load), investigate=node(triage), screen_required=lambda ctx: False,
                             gather=gather, tools=node(run_tools), classify_in_process=classify,
                             decide=node(decide), draft=node(draft))
    mode = GraphRunMode(interactive=pause, checkpointer_available=checkpointer is not None)
    return compile_langgraph(deps, engine_kind="in_process", mode=mode, max_gather_rounds=MAX_TOOL_STEPS,
                             checkpointer=checkpointer, domain_state_schema=AgentState)


def thread_config(thread_id):
    return {"configurable": {"thread_id": str(thread_id)}}


def scan_input(thread_id, agent_run_id, **domain):
    """The kit requires case_id and run_id; the case is the thread (watch-<date> or the proposal id)."""
    return {"case_id": str(thread_id), "run_id": str(agent_run_id), "thread_id": str(thread_id),
            "agent_run_id": str(agent_run_id), **domain}


def seed_proposal_thread(proposal_graph, scan_state, proposal_id, proposal_digest):
    """Copy a persisted scan onto thread proposal_id after its draft and run it to the human_approve pause."""
    cfg = thread_config(proposal_id)
    values = {**{k: v for k, v in scan_state.items() if k != "trail"}, "case_id": proposal_id, "thread_id": proposal_id,
              "proposal_id": proposal_id, "proposal_digest": proposal_digest,
              "decision_draft": {**scan_state["decision_draft"], "proposal_id": proposal_id, "proposal_digest": proposal_digest},
              "trail": list(scan_state.get("trail") or []) + [event("proposal_recorded", "fraud_ops.routing_proposal", proposal_id)]}
    proposal_graph.update_state(cfg, values, as_node="draft")
    proposal_graph.invoke(None, cfg)
    return proposal_graph.get_state(cfg)


def confirm_applied(proposal_graph, proposal_id, version):
    """verify_applied, after the app resumed the thread: records the live routing version it read. Writes nothing to routing."""
    cfg = thread_config(proposal_id)
    if version is None:
        update = {"outcome": "routing_version_not_found", "trail": [event("routing_version_not_found", "fraud.rule_version")]}
    else:
        update = {"applied_version": str(version), "outcome": "routing_version_confirmed",
                  "trail": [event("routing_version_confirmed", "fraud.rule_version", version)]}
    proposal_graph.update_state(cfg, update, as_node="human_approve")
    return proposal_graph.get_state(cfg).values


def outcome(s):
    """The run outcome the runner reports: a halt reason, a drafted scan, a pending proposal or a confirmation."""
    if s.get("outcome"):
        return s["outcome"]
    if s.get("halted"):
        return s["halt_reason"]
    if s.get("paused") and s.get("approval_response") is None:
        return "pending_approval"
    return "drafted" if s.get("card_draft") else ""
