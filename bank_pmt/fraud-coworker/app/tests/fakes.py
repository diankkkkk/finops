"""Phase A fakes for the live data plane: a statement-execution API that records which credential ran
each statement, an in-memory Lakebase routing store and a feed job. Table contents come from the mock
fixtures reshaped into the gate 2 column layout, so the live mapping is exercised on real payloads.

The fake answers by the statement's `route` query tag, not by parsing SQL. The SQL itself is checked
against the workspace in Phase B."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, cast

from databricks.sdk.service.jobs import Run, RunLifeCycleState, RunOutput, RunResultState, RunState, RunTask
from databricks.sdk.service.serving import EndpointState, EndpointStateReady, ServingEndpointDetailed
from databricks.sdk.service.sql import (
    ColumnInfo,
    ColumnInfoTypeName,
    ResultData,
    ResultManifest,
    ResultSchema,
    ServiceError,
    StatementResponse,
    StatementState,
    StatementStatus,
)

from fins_coworker import OBOIdentity

from fraud_false_decline_demo.backend.t7safe import group_long_runs
from fins_coworker.mechanics.read_cache import ReadCache, Window

from fraud_false_decline_demo.backend.live.read_cache import WINDOWS
from fraud_false_decline_demo.backend.datasource import LiveDataSource
from fraud_false_decline_demo.backend.live.scoring import ScoringEndpoint
from fraud_false_decline_demo.backend.live.warehouse import Warehouse

FIXTURES = Path(__file__).resolve().parents[1] / "src" / "fraud_false_decline_demo" / "backend" / "fixtures"
SERVICE_TOKEN = "app-sp-service-credential"
CATALOG = "test_catalog"


def _load(name: str) -> Any:
    return json.loads((FIXTURES / f"{name}.json").read_text())


JSON_STRING_FIELDS = ("scores", "inhouse_reasons", "timing_ms")


def served(response: dict[str, Any], json_strings: bool) -> dict[str, Any]:
    """A response record as `fraud-demo-scoring` serves it: nested, or the gate 1 R7 fallback where
    `scores`, `inhouse_reasons` and `timing_ms` are JSON strings (gate 1 `src/serving/contract.encode`)."""
    if not json_strings:
        return response
    return {k: json.dumps(v) if k in JSON_STRING_FIELDS else v for k, v in response.items()}


def _history_row(a: dict[str, Any]) -> dict[str, Any]:
    """`v_authorization_enriched` joined to `v_score_wide`, in the `_RESCORE_SQL` column layout."""
    ctx = a["context"]
    return {**a["request"], **{k: ctx[k] for k in ("account_tier", "tenure_days", "is_hero_cohort", "is_fraud",
                                                    "label_source", "auth_status", "response_code")}}


@dataclass
class Executed:
    token: str
    route: str
    statement: str
    catalog: str | None
    warehouse_id: str
    parameters: dict[str, tuple[str | None, str | None]]


@dataclass
class Tables:
    """Gate 2 tables as the warehouse returns them: JSON columns as strings, typed columns per manifest."""

    feed_event: list[dict[str, Any]] = field(default_factory=list)
    warehouse_down: bool = False
    segment_metrics: list[dict[str, Any]] = field(default_factory=list)
    routing_proposal: list[dict[str, Any]] = field(default_factory=list)
    # History rows not in the feed (rescored on detail) and what the endpoint returns for each.
    history: list[dict[str, Any]] = field(default_factory=list)
    predictions: dict[int, dict[str, Any]] = field(default_factory=dict)
    # The broker's UC side: insert commit per proposal, the Delta log, rule versions and the audit.
    commit_versions: dict[str, list[int]] = field(default_factory=dict)
    # The change-feed start per proposal (its created_at less the margin); ids in commit_versions default to one.
    proposal_starts: dict[str, str] = field(default_factory=dict)
    commit_version_starts: list[str] = field(default_factory=list)
    delta_history: list[dict[str, Any]] = field(default_factory=list)
    rule_version: dict[int, dict[str, Any]] = field(default_factory=dict)
    audit: list[dict[str, Any]] = field(default_factory=list)
    # FR-4 injector: `fraud_ops.injector_pick` (the version-N response recorded at pick time) and what was appended.
    injector_pick: list[dict[str, Any]] = field(default_factory=list)
    injected: list[dict[str, Any]] = field(default_factory=list)
    # FR-13: what `gate_t5` wrote per layer, keyed by the Jobs run id.
    t5_refusal: list[dict[str, Any]] = field(default_factory=list)
    # Gate 1 `fraud_ops.t4_offline_result`: the passing run (the mock fixture rows), plus a planted run and validation
    # rows that the "Cases like it" read must skip.
    t4_offline_result: list[dict[str, Any]] = field(default_factory=list)
    # Gate 1 `fraud_ops.t4_source_matrix`, keyed by the same T4 run ids: the passing run's rows and the planted run's.
    t4_source_matrix: list[dict[str, Any]] = field(default_factory=list)
    # Gate 3: `fraud_ops.gate_run` T4 rows (metrics JSON as a string, as the warehouse returns it).
    gate_run: list[dict[str, Any]] = field(default_factory=list)
    # CS-10: tokens whose principal holds MODIFY on fraud.rule_version (a planted grant defect). Empty: UC refuses.
    uc_modify_tokens: set[str] = field(default_factory=set)
    auditor_writes: list[dict[str, Any]] = field(default_factory=list)
    # Reset the demo (10/24): fraud_ops.demo_reset_request. Only the tokens in `reset_write_tokens` hold MODIFY on it (the
    # approvers group); the rows are what the insert wrote, as the table holds them. `reset_queued` answers the newest.
    reset_write_tokens: set[str] = field(default_factory=set)
    reset_requests: list[dict[str, Any]] = field(default_factory=list)
    # True once a demo run starts after the newest request (begin_run wrote its row): the request is served.
    reset_served: bool = False

    @classmethod
    def from_fixtures(cls, n_feed: int = 40, json_strings: bool = False) -> Tables:
        everything = _load("authorizations")
        auths, rest = everything[:n_feed], everything[n_feed:]
        feed = [{"request": json.dumps(a["request"]), "response": json.dumps(served(a["response"], json_strings)),
                 "context": json.dumps(a["context"]), "authorization_id": a["request"]["authorization_id"],
                 "received_at": _arrival(k)}
                for k, a in enumerate(reversed(auths))]  # newest first, like ORDER BY scored_at DESC
        metrics = [{**m, "window_label": "the last 15 days"} for m in _load("segment_metrics")]
        proposals = []
        for p in _load("proposals"):
            digest = hashlib.sha256(json.dumps({"proposal_id": p["proposal_id"]}).encode()).hexdigest()
            proposals.append({
                "proposal_id": p["proposal_id"], "created_at": p["created_at"], "proposed_by": "33e72d77-agent-sp",
                "proposed_by_name": p["proposed_by"], "segment_codes": json.dumps(p["segment_codes"]),
                "current_rows": json.dumps(p["current_rows"]), "proposed_rows": json.dumps(p["proposed_rows"]),
                "replay": json.dumps(p["replay"]), "card": json.dumps({"title": p["title"], "the_pattern": p["finding"]}),
                "trail": json.dumps(p["agent_trail"]), "proposal_digest": digest, "applied_version": None,
                "approver_email": None, "executed_at": None, "approval_envelope_digest": None,
                "evidence_refs": json.dumps(["segment_metrics:mr-1", "t4:t4-1", "replay:rp-1"]),
            })
        pick_id = _load("meta")["injector_authorization_id"]
        pick = next(a for a in everything if a["request"]["authorization_id"] == pick_id)
        injector_pick = [{"pick_id": f"pick-{pick_id}", "request": json.dumps(pick["request"]),
                          "context": json.dumps(pick["context"]), "response": json.dumps(served(pick["response"], json_strings))}]
        t4 = [{**r, "run_id": "t4-run-7"} for r in _load("t4_offline_result")]
        t4 += [{**r, "run_id": "t4-run-8", "run_ts": "2026-10-21T09:00:00Z", "plant": "swap_scores", "passed": False,
                "fdr_inhouse": 0.5} for r in t4]
        t4 += [{**r, "split": "validation", "fdr_inhouse": 0.4} for r in t4 if r["run_id"] == "t4-run-7"]
        matrix = [{**r, "run_id": "t4-run-7"} for r in _load("t4_source_matrix")]
        matrix += [{**r, "run_id": "t4-run-8", "run_ts": "2026-10-21T09:00:00Z", "plant": "swap_scores",
                    "is_lowest_fdr": r["source"] == "network_di"} for r in matrix]
        hero = next(r for r in t4 if r["run_id"] == "t4-run-7" and r["scope"] == "hero" and r["split"] == "test")
        gate_run = [{"gate_id": "T4", "run_id": "t4-run-7", "run_ts": hero["run_ts"], "git_sha": "abc1234", "passed": True,
                     "metrics": json.dumps({k: hero[k] for k in ("n_good", "n_fraud", "fdr_baseline", "fdr_inhouse",
                                                                  "catch_baseline", "catch_inhouse", "t_star")})}]
        return cls(feed_event=feed, segment_metrics=metrics, routing_proposal=proposals, injector_pick=injector_pick,
                   t4_offline_result=t4, t4_source_matrix=matrix, gate_run=gate_run,
                   history=[_history_row(a) for a in rest],
                   predictions={a["request"]["authorization_id"]: served(a["response"], json_strings) for a in rest})


def _arrival(k: int) -> str:
    """The k-th newest feed row's scored_at, one second apart (k = -1 is a row newer than all of them)."""
    return f"2026-10-22T21:{(59 - (k + 1) // 60) % 60:02d}:{59 - (k + 1) % 60:02d}Z"


_STR, _LONG, _DOUBLE, _BOOL = ColumnInfoTypeName.STRING, ColumnInfoTypeName.LONG, ColumnInfoTypeName.DOUBLE, ColumnInfoTypeName.BOOLEAN
_HISTORY_TYPES = {"authorization_id": _LONG, "pan_record_id": _LONG, "cardholder_account_id": _LONG,
                  "amount_requested": _DOUBLE, "network_di_score": _DOUBLE, "is_card_present": _BOOL,
                  "is_cross_border": _BOOL, "tenure_days": _LONG, "is_hero_cohort": _BOOL, "is_fraud": _BOOL}
_METRIC_TYPES = {"n_auth": _LONG, "n_good": _LONG, "n_fraud": _LONG, "declined_good": _LONG, "declined_fraud": _LONG,
                 "false_decline_rate": _DOUBLE, "fraud_catch": _DOUBLE, "approval_rate": _DOUBLE, "is_hero_segment": _BOOL}


def _response(columns: list[tuple[str, ColumnInfoTypeName]], rows: list[dict[str, Any]], n: int) -> StatementResponse:
    def cell(v: Any) -> str | None:
        if v is None:
            return None
        if isinstance(v, bool):
            return "true" if v else "false"
        return str(v)

    return StatementResponse(
        statement_id=f"stmt-{n}",
        status=StatementStatus(state=StatementState.SUCCEEDED),
        manifest=ResultManifest(schema=ResultSchema(columns=[ColumnInfo(name=c, type_name=t) for c, t in columns])),
        result=ResultData(data_array=cast(list[list[str]], [[cell(r[c]) for c, _ in columns] for r in rows])),
    )


class FakeStatementExecution:
    def __init__(self, token: str, tables: Tables, log: list[Executed]):
        self._token, self._tables, self._log = token, tables, log

    def execute_statement(self, *, statement, warehouse_id, catalog=None, parameters=None, query_tags=None, **_):
        route = next(t.value for t in query_tags or [] if t.key == "route")
        params = {p.name: (p.type, p.value) for p in parameters or []}
        self._log.append(Executed(self._token, route, statement, catalog, warehouse_id, params))
        t, n = self._tables, len(self._log)
        if route in ("startup_probe", "warm_warehouse"):
            if t.warehouse_down:
                return StatementResponse(statement_id=f"stmt-{n}", status=StatementStatus(
                    state=StatementState.FAILED, error=ServiceError(message="warehouse is stopped and cannot start")))
            return _response([("ok", _LONG)], [{"ok": 1}], n)
        if route == "ai_spend_today":  # G9: no rows yet, so the budget starts at zero
            return _response([("analyst", _STR), ("tokens", _LONG)], [], n)
        if route == "ai_spend_insert":  # G9: an append; the fake keeps no rows
            return _response([], [], n)
        if route == "feed":
            limit = int(params["limit"][1])
            rows = [{**r, "run_rows": len(t.feed_event)} for r in t.feed_event[:limit]]
            return _response([("request", _STR), ("response", _STR), ("context", _STR), ("received_at", _STR),
                              ("run_rows", _LONG)], rows, n)
        if route == "feed_cursor":
            return _response([("run_rows", _LONG)], [{"run_rows": len(t.feed_event)}], n)
        if route == "authorization":
            want = int(params["authorization_id"][1])
            rows = [r for r in t.feed_event if r["authorization_id"] == want][:1]
            return _response([("request", _STR), ("response", _STR), ("context", _STR), ("received_at", _STR)], rows, n)
        if route == "rescore":
            want = int(params["authorization_id"][1])
            cols = list(t.history[0]) if t.history else ["authorization_id"]
            return _response([(c, _HISTORY_TYPES.get(c, _STR)) for c in cols],
                             [r for r in t.history if r["authorization_id"] == want], n)
        if route == "ledger_proposal":
            want = params["proposal_id"][1]
            cols = ["proposal_id", "proposal_digest", "proposed_by", "segment_codes", "current_rows", "proposed_rows", "evidence_refs",
                    "replay"]
            return _response([(c, _STR) for c in cols], [r for r in t.routing_proposal if r["proposal_id"] == want], n)
        if route == "ledger_commit_start":
            want = str(params["proposal_id"][1])
            start = t.proposal_starts.get(want) or ("2026-01-01 00:00:00" if want in t.commit_versions else None)
            return _response([("start", _STR)], [{"start": start}] if start else [], n)
        if route == "ledger_commit_version":
            t.commit_version_starts.append(str(params["start"][1]))
            versions = t.commit_versions.get(str(params["proposal_id"][1]), [])
            return _response([("_commit_version", _LONG)], [{"_commit_version": v} for v in versions], n)
        if route == "ledger_history":
            return _response([("version", _LONG), ("userName", _STR)], t.delta_history, n)
        if route == "audit_applied":
            want = params["proposal_digest"][1]
            cols = [("rule_version_id", _LONG), ("segment_code", _STR), ("version_number", _STR), ("proposal_digest", _STR),
                    ("approver_email", _STR)]
            return _response(cols, [a for a in t.audit if a["proposal_digest"] == want], n)
        if route == "audit_change":
            want = params["proposal_digest"][1]
            return _response([(c, _LONG if c == "rule_version_id" else _STR) for c in _AUDIT_COLUMNS],
                             [a for a in t.audit if a["proposal_digest"] == want], n)
        if route == "rule_version_merge":
            self._merge(params)
            return _response([("num_affected_rows", _LONG)], [{"num_affected_rows": 0}], n)
        if route == "audit_insert":
            v = {k: val for k, (_, val) in params.items()}
            for r in json.loads(v.pop("rows_json") or "[]"):
                t.audit.append({**v, **r, "lakebase_committed_at": None})
            return _response([("num_affected_rows", _LONG)], [{"num_affected_rows": 0}], n)
        if route == "injector_pick":
            return _response([(c, _STR) for c in ("pick_id", "request", "context", "response")], t.injector_pick[:1], n)
        if route == "inject_append":
            v = {k: val for k, (_, val) in params.items()}
            t.injected.append({**v, "injected": "injected" in statement and "true)" in statement})
            t.feed_event.insert(0, {"request": v["request"], "response": v["response"], "context": v["context"],
                                    "authorization_id": int(v["authorization_id"] or 0), "received_at": _arrival(-1)})
            return _response([("num_affected_rows", _LONG)], [{"num_affected_rows": 1}], n)
        if route == "agent_run_proposal":
            want = params["agent_run_id"][1]
            return _response([("drafted", _LONG)], [{"drafted": sum(1 for r in t.routing_proposal if r.get("agent_run_id") == want)}], n)
        if route == "t5_refusal":
            # `run_id` is a STRING column (`job-1_052_...`): a BIGINT parameter matches nothing.
            want = params["run_id"][1] if params["run_id"][0] == "STRING" else None
            cols = [("layer", _STR), ("principal", _STR), ("refused", _BOOL), ("error_class", _STR), ("message", _STR),
                    ("at", _STR), ("checksums_unchanged", _BOOL)]
            # Filters only as the SQL does: a statement without the plant or principal filter returns those rows too.
            demo_only = "plant = 'none'" in statement
            who = params["principal"][1] if "principal = :principal" in statement else None
            return _response(cols, [r for r in t.t5_refusal if r["run_id"] == want and (r["plant"] == "none" or not demo_only)
                                    and (who is None or r["principal"] == who)], n)
        if route == "t5_latest":
            # `_T5_LATEST_SQL`, filtering only as the statement does: passed unplanted T5 rows at :git_sha, triggers
            # app or gate, newest first. Rows carry config as a JSON string, as the warehouse returns it.
            sha = params["git_sha"][1]
            rows = [r for r in t.gate_run if r["gate_id"] == "T5" and r.get("plant", "none") == "none" and r["passed"]
                    and (r["git_sha"] == sha or "git_sha = :git_sha" not in statement)
                    and json.loads(r.get("config") or "{}").get("trigger") in ("app", "gate")]
            rows.sort(key=lambda r: r["run_ts"], reverse=True)
            cols = [("run_id", _STR), ("git_sha", _STR), ("recorded_at", _STR), ("trigger", _STR)]
            return _response(cols, [{"run_id": r["run_id"], "git_sha": r["git_sha"], "recorded_at": r["run_ts"],
                                     "trigger": json.loads(r["config"])["trigger"]} for r in rows[:1]], n)
        if route == "comparison":
            cols = list(t.segment_metrics[0]) if t.segment_metrics else ["segment_code"]
            return _response([(c, _METRIC_TYPES.get(c, _STR)) for c in cols], t.segment_metrics, n)
        if route == "source_matrix":
            # `_SOURCE_MATRIX_SQL`: the matrix rows of the latest passing unplanted T4 run, filtering only as the SQL does.
            runs = [r for r in t.t4_offline_result if r["scope"] == "hero" and r["split"] == "test"
                    and (r["plant"] == "none" or "plant = 'none'" not in statement)
                    and (r["passed"] or "AND passed" not in statement)]
            run = max(runs, key=lambda r: r["run_ts"])["run_id"] if runs else None
            rows = [{**r, "window_label": "the last 15 days"} for r in t.t4_source_matrix
                    if r["run_id"] == run or "JOIN run" not in statement]
            cols = [("run_id", _STR), ("segment_code", _STR), ("source", _STR), ("n_good", _LONG), ("n_fraud", _LONG),
                    ("threshold_used", _DOUBLE), ("fdr", _DOUBLE), ("catch", _DOUBLE), ("is_lowest_fdr", _BOOL),
                    ("window_label", _STR)]
            return _response(cols, rows, n)
        if route == "cases":
            # `_CASES_SQL`, filtering only as the statement does: the latest passing unplanted run, its test rows.
            runs = [r for r in t.t4_offline_result if r["scope"] == "hero" and r["split"] == "test"
                    and (r["plant"] == "none" or "plant = 'none'" not in statement)
                    and (r["passed"] or "AND passed" not in statement)]
            run = max(runs, key=lambda r: r["run_ts"])["run_id"] if runs else None
            wanted = params["segment_codes"][1].split(",")
            rows = [{**r, "window_label": "the last 15 days"} for r in t.t4_offline_result
                    if r["run_id"] == run and r["scope"] in wanted and (r["split"] == "test" or "t.split = 'test'" not in statement)]
            cols = [("run_id", _STR), ("scope", _STR), ("n_good", _LONG), ("n_fraud", _LONG), ("fdr_baseline", _DOUBLE),
                    ("fdr_inhouse", _DOUBLE), ("catch_baseline", _DOUBLE), ("catch_inhouse", _DOUBLE), ("t_star", _DOUBLE),
                    ("window_label", _STR)]
            return _response(cols, rows, n)
        if route == "record_audit":
            cols = [("rule_version_id", _LONG), ("segment_code", _STR), ("version_number", _STR), ("proposal_id", _STR),
                    ("proposal_digest", _STR)]
            return _response(cols, [{c: a.get(c) for c, _ in cols} for a in t.audit], n)
        if route == "record_rule_versions":
            want = set(json.loads(params["rule_version_ids"][1] or "[]"))
            return _response([("rule_version_id", _LONG)], [{"rule_version_id": i} for i in t.rule_version if i in want], n)
        if route == "gate_rows":
            cols = [("gate_id", _STR), ("run_id", _STR), ("run_ts", _STR), ("git_sha", _STR), ("passed", _BOOL),
                    ("metrics", _STR)]
            return _response(cols, t.gate_run, n)
        if route == "gate_matrix":
            want = params["run_id"][1]
            cols = [("run_id", _STR), ("segment_code", _STR), ("source", _STR), ("n_good", _LONG), ("n_fraud", _LONG),
                    ("threshold_used", _DOUBLE), ("fdr", _DOUBLE), ("catch", _DOUBLE), ("is_lowest_fdr", _BOOL)]
            return _response(cols, [r for r in t.t4_source_matrix if r["run_id"] == want], n)
        if route == "proposals":
            # `_PROPOSALS_SQL`: each proposal left-joined to its `fraud_ops.routing_change_audit` rows.
            rows = []
            for r in t.routing_proposal:
                audit = [x for x in t.audit if x["proposal_id"] == r["proposal_id"]]
                if audit:
                    r = {**r, "applied_version": max(x["version_number"] for x in audit),
                         "approver_email": max(x["approver_email"] for x in audit),
                         "executed_at": max(x["executed_at"] for x in audit),
                         "approval_envelope_digest": max(x["approval_envelope_digest"] for x in audit)}
                rows.append(r)
            cols = list(rows[0]) if rows else ["proposal_id"]
            return _response([(c, _STR) for c in cols], rows, n)
        if route == "auditor_record":
            cols = [("proposal_id", _STR), ("segment_code", _STR), ("version_number", _STR), ("approver_email", _STR),
                    ("executed_at", _STR)]
            return _response(cols, [{c: str(a.get(c, "")) for c, _ in cols} for a in t.audit][:10], n)
        if route == "reset_request":
            if self._token not in t.reset_write_tokens:
                return StatementResponse(statement_id=f"stmt-{n}", status=StatementStatus(
                    state=StatementState.FAILED, error=ServiceError(
                        message="[UNAUTHORIZED_ACCESS] PERMISSION_DENIED: User does not have MODIFY on Table "
                                "'cat.fraud_ops.demo_reset_request'. SQLSTATE: 42501")))
            # The SQL states current_timestamp() and current_user(); the fake records what the caller bound.
            t.reset_requests.append({"request_id": str(params["request_id"][1]), "by": self._token})
            t.reset_served = False  # a new request is unserved until a demo run starts after it
            return _response([("num_affected_rows", _LONG)], [{"num_affected_rows": 1}], n)
        if route == "reset_queued":
            return _response([("request_id", _STR), ("requested_at", _STR), ("requested_by", _STR)],
                             [] if t.reset_served else [{"request_id": r["request_id"], "requested_at": "2026-10-24 15:00:00",
                                                         "requested_by": "spencer.cook@databricks.com"}
                                                        for r in t.reset_requests[-1:]], n)
        if route == "auditor_write_probe":
            if self._token not in t.uc_modify_tokens:
                return StatementResponse(statement_id=f"stmt-{n}", status=StatementStatus(
                    state=StatementState.FAILED, error=ServiceError(
                        message="[INSUFFICIENT_PERMISSIONS] Insufficient privileges: User does not have MODIFY on Table "
                                "'cat.fraud.rule_version'. SQLSTATE: 42501")))
            # Past the privilege check, the statement's own SELECT decides how many rows land (review M1).
            if "WHERE false" in statement:
                return _response([("num_affected_rows", _LONG)], [{"num_affected_rows": 0}], n)
            t.auditor_writes.append({k: val for k, (_, val) in params.items()})
            return _response([("num_affected_rows", _LONG)], [{"num_affected_rows": 1}], n)
        raise AssertionError(f"fake warehouse has no answer for route {route!r}")


    def _merge(self, params: dict[str, tuple[str | None, str | None]]) -> None:
        """`_RULE_VERSION_MERGE_SQL` semantics: insert unknown new ids, supersede matched active old ids."""
        v = {k: val for k, (_, val) in params.items()}
        for r in json.loads(v["rows_json"] or "[]"):
            row = self._tables.rule_version.get(r["rule_version_id"])
            if r["is_new"] and row is None:
                self._tables.rule_version[r["rule_version_id"]] = {
                    "rule_version_id": r["rule_version_id"], "fraud_rule_id": r["fraud_rule_id"],
                    "version_number": v["version_number"], "condition_logic": r["condition_logic"],
                    "risk_score_threshold": r["risk_score_threshold"], "rule_version_status": "active",
                    "approved_by": v["approver_email"], "activation_timestamp": v["executed_at"]}
            elif not r["is_new"] and row is not None and row["rule_version_status"] == "active":
                row["rule_version_status"] = "superseded"


class FakeConfig:
    host = "https://workspace.example.com"


class FakeWorkspaceClient:
    def __init__(self, token: str, tables: Tables, log: list[Executed]):
        self.token = token
        self.config = FakeConfig()
        self.api_client = None
        self.statement_execution = FakeStatementExecution(token, tables, log)
        self.serving_endpoints = FakeServingEndpoints(tables=tables)
        self.postgres = FakePostgres()
        self.jobs = FakeJobsApi()


class FakeRoutingStore:
    """Lakebase `routing.segment_routing_active` as the app SP sees it: the 72 v1 segment rows plus the
    gate 1 `FALLBACK` row (73). `n_rows` trims it, for the startup probe."""

    def __init__(self, n_rows: int = 73) -> None:
        self.reads, self.closed = 0, False
        v1 = _load("routing_v1")
        fallback = {**v1[0], "segment_code": "FALLBACK", "fraud_rule_id": 1999, "rule_version_id": 2999}
        self._rows = (v1 + [fallback])[:n_rows]

    def rows(self) -> list[dict[str, Any]]:
        self.reads += 1
        return self._rows

    def close(self) -> None:
        self.closed = True

    def connect(self) -> Any:
        raise AssertionError("startup never opens an approval transaction")


class FakeServingEndpoints:
    """`get` for the startup probe; `query` replays the recorded prediction for each request."""

    def __init__(self, ready: str = "READY", tables: Tables | None = None) -> None:
        self.ready, self.gets, self._tables = ready, 0, tables
        self.queries: list[tuple[str, list[dict[str, Any]]]] = []

    def query(self, *, name: str, dataframe_records: list[dict[str, Any]]) -> Any:
        self.queries.append((name, dataframe_records))
        assert self._tables is not None
        preds = [self._tables.predictions[r["authorization_id"]] for r in dataframe_records]
        return type("QueryEndpointResponse", (), {"predictions": preds})()

    def get(self, name: str) -> ServingEndpointDetailed:
        self.gets += 1
        return ServingEndpointDetailed(name=name, state=EndpointState(ready=EndpointStateReady(self.ready)))


class FakePostgres:
    def __init__(self) -> None:
        self.minted = 0

    def generate_database_credential(self, *, endpoint: str) -> Any:
        self.minted += 1
        return type("Credential", (), {"token": f"lakebase-credential-{self.minted}"})()


class FakeJobsApi:
    """Jobs API `run_now`, `list_runs(active_only)` and `cancel_all_runs` for one job."""

    def __init__(self) -> None:
        self.active: list[int] = []
        self.calls: list[tuple[str, int]] = []

    def list_runs(self, *, job_id: int, active_only: bool = False, limit: int | None = None) -> list[Any]:
        return [type("Run", (), {"run_id": r, "job_id": job_id})() for r in self.active][:limit]

    def run_now(self, *, job_id: int) -> Any:
        self.calls.append(("run_now", job_id))
        self.active.append(len(self.calls))
        return type("Wait", (), {"run_id": self.active[-1]})()

    def cancel_all_runs(self, *, job_id: int) -> None:
        self.calls.append(("cancel_all_runs", job_id))
        self.active.clear()


class FakeAgentJobsApi:
    """Jobs API over SDK `Run` objects for `portfolio_agent` and `gate_t5`: `run_now` queues a run, `set` moves
    it through its lifecycle, `get_run` and `list_runs` (newest first) read it back."""

    def __init__(self) -> None:
        self.runs: dict[int, Run] = {}
        self.calls: list[tuple[str, int, dict[str, str] | None]] = []
        self.logs: dict[int, str] = {}  # task run id -> its printed output (CS-5 reads the PORTFOLIO_AGENT line)

    def run_now(self, *, job_id: int, job_parameters: dict[str, str] | None = None) -> Any:
        self.calls.append(("run_now", job_id, job_parameters))
        run_id = 900_000 + len(self.runs) + 1
        self.runs[run_id] = Run(run_id=run_id, job_id=job_id, start_time=1_792_000_000_000 + run_id,
                                state=RunState(life_cycle_state=RunLifeCycleState.PENDING),
                                tasks=[RunTask(task_key="run", run_id=run_id * 10)])
        return type("Wait", (), {"run_id": run_id})()

    def set(self, run_id: int, life: str, result: str | None = None) -> None:
        self.runs[run_id].state = RunState(life_cycle_state=RunLifeCycleState(life),
                                           result_state=RunResultState(result) if result else None)

    def get_run(self, run_id: int) -> Run:
        self.calls.append(("get_run", run_id, None))
        return self.runs[run_id]

    def get_run_output(self, run_id: int) -> RunOutput:
        self.calls.append(("get_run_output", run_id, None))
        return RunOutput(logs=self.logs.get(run_id))

    def list_runs(self, *, job_id: int, limit: int | None = None, **_: Any) -> list[Run]:
        return sorted((r for r in self.runs.values() if r.job_id == job_id), key=lambda r: -(r.run_id or 0))[:limit]


class FakeFeedJobs:
    def __init__(self) -> None:
        self.running = False
        self.calls: list[str] = []

    def streaming(self) -> bool:
        return self.running

    def start(self) -> None:
        self.calls.append("start")
        self.running = True

    def stop(self) -> None:
        self.calls.append("stop")
        self.running = False


@dataclass
class LivePlane:
    source: LiveDataSource
    log: list[Executed]
    tables: Tables
    routing_store: FakeRoutingStore
    feed_jobs: FakeFeedJobs
    user_clients: list[FakeWorkspaceClient]
    service: FakeWorkspaceClient


def obo_identity(headers: dict[str, str]) -> OBOIdentity:
    """The identity the app's dependency binds from forwarded user headers."""
    return OBOIdentity.from_headers({k.lower(): v for k, v in headers.items()})


# Route tests read their table changes back at once; the read cache has its own tests (test_read_cache.py).
NO_CACHE = {route: Window(0.0, 0.0) for route in WINDOWS}


def live_plane(tables: Tables | None = None, governance: Any = None, cache: ReadCache | None = None,
               **groups: Any) -> LivePlane:
    """`groups`: approvers_group, auditors_group and me_lookup for the CS-10 auditor tests."""
    tables = tables or Tables.from_fixtures()
    log: list[Executed] = []
    made: list[FakeWorkspaceClient] = []

    def factory(*, host: str, token: str, auth_type: str) -> FakeWorkspaceClient:
        assert auth_type == "pat" and host == FakeConfig.host
        c = FakeWorkspaceClient(token, tables, log)
        made.append(c)
        return c

    service = FakeWorkspaceClient(SERVICE_TOKEN, tables, log)
    warehouse = Warehouse(service, warehouse_id="wh-test", catalog=CATALOG, client_factory=factory)
    store, jobs = FakeRoutingStore(), FakeFeedJobs()
    scoring = ScoringEndpoint(service, "fraud-demo-scoring")
    cache = cache if cache is not None else ReadCache(NO_CACHE)
    return LivePlane(LiveDataSource(warehouse, store, jobs, scoring, governance, _cache=cache, **groups), log, tables, store, jobs,
                     made, service)


# --- approval broker plane (AC-14): Lakebase approval transaction, proposal ledger, UC rule versions, /Me ---

AGENT_SP = "33e72d77-0000-4000-8000-00000000a6e7"
APP_SP = "8c7d0b5f-0000-4000-8000-0000000000a9"
APPROVERS = "fraud-demo-approvers"


class FakeMe:
    """`/Me` per token: what `user_client(token).api_client.do('GET', '/Me')` returns. Under any valid token, a path
    `.../Users/{id}` returns that person (SCIM: a workspace user reads another user), and raises if there is none."""

    def __init__(self) -> None:
        self.by_token: dict[str, dict[str, Any]] = {}

    def user(self, token: str, subject: str, email: str, groups: tuple[str, ...] = (APPROVERS,)) -> None:
        self.by_token[token] = {"id": subject, "userName": email, "groups": [{"display": g} for g in groups]}

    def service_principal(self, token: str, subject: str, application_id: str, groups: tuple[str, ...] = (APPROVERS,)) -> None:
        self.by_token[token] = {"id": subject, "applicationId": application_id, "displayName": "sp",
                                "schemas": ["urn:ietf:params:scim:schemas:core:2.0:ServicePrincipal"],
                                "groups": [{"display": g} for g in groups]}

    def user_client(self, token: str) -> Any:
        me, everyone = self.by_token.get(token), self.by_token

        class _Api:
            def do(self, method: str, path: str) -> dict[str, Any]:
                if me is None:
                    raise PermissionError("invalid token")
                if "/Users/" in path:
                    wanted = path.rsplit("/", 1)[1]
                    found = next((u for u in everyone.values() if u.get("id") == wanted and "userName" in u), None)
                    if found is None:
                        raise LookupError(f"no user {wanted}")
                    return found
                return me

        class _Client:
            api_client = _Api()

        return _Client()


class FakeLedger:
    """`fraud_ops.routing_proposal` as the app SP reads it: records plus the Delta commit author of each row."""

    def __init__(self) -> None:
        self.records: dict[str, Any] = {}
        self.authors: dict[str, str] = {}

    def add(self, record: Any, author: str = AGENT_SP) -> None:
        self.records[record.proposal_id], self.authors[record.proposal_id] = record, author

    def get(self, proposal_id: str) -> Any:
        return self.records.get(proposal_id)

    def commit_author(self, proposal_id: str) -> str | None:
        return self.authors.get(proposal_id)


_AUDIT_COLUMNS = ("rule_version_id", "segment_code", "version_number", "proposal_id", "proposal_digest",
                  "kit_proposal_digest", "approval_envelope_digest", "idempotency_key", "proposer_subject",
                  "approver_subject", "approver_email", "executed_at", "lakebase_committed_at")


class FakeRuleVersions:
    """`fraud.rule_version` + `fraud_ops.routing_change_audit`: every write and its writer are kept so a test can count them."""

    def __init__(self) -> None:
        self.writes: list[Any] = []
        self.writers: list[Any] = []  # the identity each rule_version write ran as
        self.audit: list[dict[str, Any]] = []

    def applied(self, proposal_digest: str) -> list[dict[str, Any]]:
        return [a for a in self.audit if a["proposal_digest"] == proposal_digest]

    def audit_rows(self, proposal_digest: str) -> list[dict[str, Any]]:
        return [dict(a) for a in self.audit if a["proposal_digest"] == proposal_digest]

    def write(self, change: Any, approver: Any) -> None:
        self.writes.append(change)
        self.writers.append(approver)
        # Every column `_AUDIT_INSERT_SQL` writes (uc.py), so reconstruction reads what the live audit holds.
        self.audit.extend({"rule_version_id": r["rule_version_id"], "segment_code": r["segment_code"],
                           "version_number": change.version, "proposal_id": change.proposal.proposal_id,
                           "proposal_digest": change.proposal.proposal_digest,
                           "kit_proposal_digest": change.kit_proposal_digest,
                           "approval_envelope_digest": change.approval_envelope_digest,
                           "idempotency_key": change.idempotency_key, "proposer_subject": change.proposer_subject,
                           "approver_subject": group_long_runs(change.approver.subject), "approver_email": change.approver.email,
                           "executed_at": change.executed_at, "lakebase_committed_at": None} for r in change.rows)


class FakeLakebase:
    """`fraud_online` for the approval transaction: active routing rows, claims and executions.

    A transaction works on a copy and replaces the state only on success, so a raise inside the broker's
    consume step leaves nothing behind (Postgres rollback). `fail_upsert` makes the next routing upsert
    raise, to model a Lakebase failure after the UC write committed."""

    def __init__(self) -> None:
        self.active: dict[str, dict[str, Any]] = {r["segment_code"]: dict(r) for r in _load("routing_v1")}
        self.claims: set[tuple[str, str]] = set()
        self.executions: list[Any] = []
        self.fail_upsert = 0
        self.transactions = 0
        self.writers: list[str] = []  # whose Lakebase credential each committed transaction ran on

    def rows(self) -> list[dict[str, Any]]:
        return [dict(r) for r in self.active.values()]

    def executor(self, segment_codes: Any, writer: Any = None) -> Any:
        """Like `LakebaseApprovalExecutor` on `ApproverLakebase`: the connection opens only on the approver's
        own token, and only once the broker reaches its consume step."""
        from fraud_false_decline_demo.backend.live.approval_state import bound, case_version
        from fins_coworker import ApprovalDeniedError
        from fins_coworker.state import CaseHead

        lake, segments = self, list(segment_codes)

        class _Tx:
            def __init__(self) -> None:
                self.active = {k: dict(v) for k, v in lake.active.items()}
                self.claims, self.executions = set(lake.claims), list(lake.executions)

            async def case_head(self, case_id: str) -> CaseHead:
                return CaseHead(case_version=case_version([self.active[s] for s in segments]))

            async def claim_approval(self, proposal: str, approval: str, idempotency: str) -> bool:
                keys = {("proposal", proposal), ("approval", approval), ("idempotency", idempotency)}
                fresh = keys - self.claims
                self.claims |= fresh
                return len(fresh) == 3

            async def complete_approval(self, record: Any) -> None:
                self.executions.append(record)

            def active_rows(self) -> list[dict[str, Any]]:
                return [dict(self.active[s]) for s in segments]

            def upsert_active(self, rows: Any) -> None:
                if lake.fail_upsert:
                    lake.fail_upsert -= 1
                    raise ConnectionError("lakebase connection dropped")
                for r in rows:
                    self.active[r["segment_code"]] = dict(r)

        class _Executor:
            async def transact(self, operation: Any) -> Any:
                if writer is None or not writer.token_value():
                    raise ApprovalDeniedError("the approval transaction runs only on the approver's own Lakebase credential")
                lake.transactions += 1
                tx = _Tx()
                with bound(tx):
                    result = await operation(tx)
                lake.active, lake.claims, lake.executions = tx.active, tx.claims, tx.executions
                lake.writers.append(writer.email)
                return result

        return _Executor()


def proposal_record(segment_codes: tuple[str, ...] = ("T3PXTRV", "T3OXTRV", "T3MXTRV"), proposal_id: str = "prop-20261021-001") -> Any:
    """A drafted proposal at routing version 1: the v1 rows it replaces and version 2 rows on the issuer model."""
    from fraud_false_decline_demo.backend.live.governance import ProposalRecord

    v1 = {r["segment_code"]: r for r in _load("routing_v1")}
    current = [dict(v1[s]) for s in segment_codes]
    proposed = [{"segment_code": s, "deciding_source": "issuer_inhouse", "decline_threshold": 612.0,
                 "review_threshold": 612.0, "static_rules": [], "fraud_rule_id": v1[s]["fraud_rule_id"],
                 "rule_version_id": 900_000_000 + v1[s]["fraud_rule_id"], "version_number": "2"} for s in segment_codes]
    from fraud_false_decline_demo.backend.live.governance import proposal_content_digest

    rec = ProposalRecord(proposal_id=proposal_id, proposal_digest="", proposed_by=AGENT_SP,
                         segment_codes=tuple(segment_codes), current_rows=current, proposed_rows=proposed,
                         evidence_refs=("segment_metrics:mr-1", "t4:t4-1", "replay:rp-1"),
                         replay={"rows": [{"segment_code": s, "good_declines_avoided": 10} for s in segment_codes]})
    # The agent's digest of the content (run_agent.proposal_digest), so the approval's content check holds.
    return replace(rec, proposal_digest=proposal_content_digest(rec))


@dataclass
class BrokerPlane:
    governance: Any
    me: FakeMe
    ledger: FakeLedger
    store: FakeRuleVersions
    lakebase: FakeLakebase
    record: Any = None
    v1: list[dict[str, Any]] = field(default_factory=list)


def broker_plane(now: Any = None) -> BrokerPlane:
    from datetime import UTC, datetime

    from fraud_false_decline_demo.backend.live.governance import Governance

    me, ledger, store, lake = FakeMe(), FakeLedger(), FakeRuleVersions(), FakeLakebase()
    gov = Governance(user_client=me.user_client, agent_sp=AGENT_SP, approvers_group=APPROVERS, ledger=ledger,
                     store=store, routing=lake, executor_for=lake.executor,
                     clock=now or (lambda: datetime.now(UTC)))
    return BrokerPlane(gov, me, ledger, store, lake)
