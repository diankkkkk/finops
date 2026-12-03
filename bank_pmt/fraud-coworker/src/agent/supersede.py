"""Which pending routing proposals are still current (DEMO-OPS, 2026-10-22).

`fraud_ops.routing_proposal` is append-only and only the agent SP writes it, so a proposal is never deleted or
updated. A pending proposal (no `fraud_ops.routing_change_audit` row) is superseded by state when either:

- its signed `current_rows` no longer equal the active `fraud.rule_version` rows for its segments (the
  approval would refuse it with 409 `proposal_changed`), or
- its stored replay rows no longer equal what `fraud.replay_routing` returns now for the same segments,
  source, threshold and the latest hero window (for example the function changed, as c55ea92 made revenue
  kept net of the fraud-loss change, so a card drafted before it shows the old figure), or
- its T4 evidence (`evidence_refs` t4:...) is not the champion T4 run the latest segment metrics read
  (`fraud.read_segment_metrics` t4_run_id). A rerun T4 with identical results is still a newer row, and the
  preflight compares run ids strictly (freeze sweep 10/24, FREEZE-CANDIDATE-b703691.md), or
- it was drafted before the current demo run started (the latest `fraud_ops.demo_run` started_at, DEMO-OPS 2026-10-24).
  A reset starts a new run and drafts a fresh proposal in it; an older draft on the same routing would otherwise
  block that draft and leave the screens with nothing to approve.

The portfolio agent counts only current pending proposals, so a superseded one no longer blocks a fresh
draft, and the demo reset and the preflight use the same rule. Read only: nothing here writes.
"""
import json

from src.agent.card import review_threshold

# What the approver signs per row (app backend governance.SIGNED_FIELDS).
SIGNED_FIELDS = ("segment_code", "deciding_source", "decline_threshold", "review_threshold", "static_rules",
                 "fraud_rule_id", "rule_version_id", "version_number")
REPLAY_KEYS = ("n_auth", "n_good", "n_fraud", "declined_good_current", "declined_good_proposed", "approvals_recovered",
               "newly_declined_good", "net_good_declines_avoided", "fraud_caught_current", "fraud_caught_proposed",
               "fraud_loss_current", "fraud_loss_proposed", "fraud_loss_delta", "avg_ticket", "revenue_kept",
               "avg_fraud_amount")
TOLERANCE = 0.005  # half a cent: money columns are rounded to cents on both sides


def _json(v):
    return json.loads(v) if isinstance(v, str) else v


def signed(row):
    """The signed fields of one routing row, normalized so the UC, Lakebase and JSON forms compare equal."""
    rules = _json(row.get("static_rules")) or []
    return {"segment_code": str(row["segment_code"]), "deciding_source": str(row["deciding_source"]),
            "decline_threshold": float(row["decline_threshold"]), "review_threshold": float(row["review_threshold"]),
            "static_rules": json.dumps(rules, sort_keys=True), "fraud_rule_id": int(row["fraud_rule_id"]),
            "rule_version_id": int(row["rule_version_id"]), "version_number": str(row["version_number"])}


def routing_reasons(current_rows, active):
    """Why the proposal's `current_rows` differ from `active` (segment_code -> row), one line per segment."""
    out = []
    for row in _json(current_rows):
        code = row["segment_code"]
        if code not in active:
            out.append(f"{code}: no active routing row")
        elif signed(row) != signed(active[code]):
            now = signed(active[code])
            out.append(f"{code}: routing changed since the draft (version {signed(row)['version_number']} drafted, "
                       f"{now['version_number']} active)")
    return out


def _num(v):
    return None if v is None else float(v)


def replay_reasons(stored_rows, fresh_rows, tol=TOLERANCE):
    """Why the stored replay rows differ from a fresh `fraud.replay_routing` call, one line per field."""
    stored = {r["segment_code"]: r for r in _json(stored_rows)}
    fresh = {r["segment_code"]: r for r in fresh_rows}
    if set(stored) != set(fresh):
        return [f"replay segments changed: drafted {sorted(stored)}, now {sorted(fresh)}"]
    out = []
    for code in sorted(stored):
        for k in REPLAY_KEYS:
            a, b = _num(stored[code].get(k)), _num(fresh[code].get(k))
            if (a is None) != (b is None) or (a is not None and abs(a - b) > tol):
                out.append(f"{code}.{k}: drafted {a}, replay now {b}")
    return out


def replay_args(proposal, window):
    """The `fraud.replay_routing` arguments the proposal was drafted with: its segments, the proposed source and
    threshold (review equals decline, as the agent replays at t*) and the hero window."""
    rows = _json(proposal["proposed_rows"])
    sources = {r["deciding_source"] for r in rows}
    thresholds = {float(r["decline_threshold"]) for r in rows}
    if len(sources) != 1 or len(thresholds) != 1:
        raise ValueError(f"{proposal['proposal_id']}: proposed rows differ in source or threshold")
    t = thresholds.pop()
    return {"segment_codes": json.dumps(sorted(_json(proposal["segment_codes"]))), "deciding_source": sources.pop(),
            "decline_threshold": t, "review_threshold": review_threshold(t),
            "window_start": window["window_start"], "window_end": window["window_end"]}


def evidence_t4(proposal):
    """The T4 run id the proposal cites (evidence_refs entry t4:<run id>), or None."""
    for ref in _json(proposal.get("evidence_refs")) or []:
        kind, _, value = str(ref).partition(":")
        if kind == "t4":
            return value
    return None


def t4_reasons(proposal, current_t4):
    """Why the proposal's T4 evidence is not the current champion T4 run (empty when it is, or when unknown)."""
    if not current_t4:
        return []
    cited = evidence_t4(proposal)
    if cited != current_t4:
        return [f"cites T4 {cited}; the current champion T4 run is {current_t4}"]
    return []


def stale_reasons(proposal, active, fresh_replay, current_t4=None):
    """Empty when the pending proposal is current. `fresh_replay(args) -> rows` runs fraud.replay_routing;
    `current_t4` is the champion T4 run id the latest segment metrics read."""
    reasons = routing_reasons(proposal["current_rows"], active)
    if reasons:
        return reasons  # the replay compares against today's routing, so a routing change is the whole story
    card = _json(proposal["card"])
    return t4_reasons(proposal, current_t4) + replay_reasons(
        card.get("replay_rows") or [], fresh_replay(replay_args(proposal, proposal["_window"])))


def partition(pending, active, window, fresh_replay):
    """(current, superseded) for the pending proposal rows. superseded: [{proposal_id, reasons}]."""
    current, superseded = [], []
    for p in pending:
        reasons = stale_reasons({**p, "_window": window}, active, fresh_replay, window.get("t4_run_id"))
        if reasons:
            superseded.append({"proposal_id": p["proposal_id"], "reasons": reasons})
        else:
            current.append(p)
    return current, superseded


class SparkStore:
    """spark.sql with named parameters, as the job's run_as principal (the agent SP, or the deployer)."""

    def __init__(self, spark):
        self.spark = spark

    def query(self, statement, **params):
        return [r.asDict(recursive=True) for r in self.spark.sql(statement, args=params or None).collect()]

    def execute(self, statement, **params):
        self.spark.sql(statement, args=params or None).collect()


def read_active_rows(store, statement):
    """segment_code -> the active routing row, from the `active_rows` statement."""
    rows = {}
    for r in store.query(statement):
        rows[r["segment_code"]] = {**r, "static_rules": json.loads(r["static_rules"] or "[]"),
                                   "fraud_rule_id": int(r["fraud_rule_id"]), "rule_version_id": int(r["rule_version_id"]),
                                   "version_number": str(r["version_number"])}
    return rows


def _stamp(v):
    """Whole-second UTC text of a timestamp (a datetime from Spark or an ISO string from the warehouse): comparable."""
    return str(v).replace("T", " ").rstrip("Z")[:19]


def sql(catalog):
    t = lambda schema, name: f"`{catalog}`.`{schema}`.`{name}`"  # noqa: E731
    return {
        "demo_run_start": f"SELECT max(started_at) AS started_at FROM {t('fraud_ops', 'demo_run')} WHERE presenter IS NULL",
        "active_rows": f"""SELECT get_json_object(condition_logic, '$.segment_code') AS segment_code,
                              get_json_object(condition_logic, '$.deciding_source') AS deciding_source,
                              CAST(get_json_object(condition_logic, '$.decline_threshold') AS DOUBLE) AS decline_threshold,
                              CAST(get_json_object(condition_logic, '$.review_threshold') AS DOUBLE) AS review_threshold,
                              get_json_object(condition_logic, '$.static_rules') AS static_rules,
                              fraud_rule_id, rule_version_id, version_number,
                              date_format(activation_timestamp, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS updated_at
                       FROM {t('fraud', 'rule_version')}
                       WHERE rule_version_status = 'active' AND NOT is_fallback_rule""",
        "pending_full": f"""SELECT p.proposal_id, p.created_at, p.segment_codes, p.current_rows, p.proposed_rows, p.card,
                                   p.evidence_refs
                            FROM {t('fraud_ops', 'routing_proposal')} p
                            LEFT ANTI JOIN {t('fraud_ops', 'routing_change_audit')} a ON a.proposal_id = p.proposal_id
                            WHERE p.run_id IS NULL
                            ORDER BY p.created_at""",
        "hero_window": f"""SELECT date_format(window_start, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS window_start,
                                  date_format(window_end, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS window_end, t4_run_id
                           FROM {t('fraud', 'read_segment_metrics')}('hero') LIMIT 1""",
        "replay": f"""SELECT * FROM {t('fraud', 'replay_routing')}(from_json(:segment_codes, 'ARRAY<STRING>'),
                        :deciding_source, CAST(:decline_threshold AS DOUBLE), CAST(:review_threshold AS DOUBLE),
                        CAST(:window_start AS TIMESTAMP), CAST(:window_end AS TIMESTAMP))""",
    }


def current_pending(store, catalog, active=None):
    """(current, superseded) read through `store.query(sql, **params) -> [dict]` (agent SP or deployer).
    `active` defaults to the active fraud.rule_version rows."""
    q = sql(catalog)
    if active is None:
        active = read_active_rows(store, q["active_rows"])
    pending = store.query(q["pending_full"])
    # A draft from an earlier demo run is not current: the reset starts a new run and drafts in it (DEMO-OPS 2026-10-24).
    run = store.query(q["demo_run_start"])
    started = _stamp(run[0]["started_at"]) if run and run[0]["started_at"] is not None else None
    earlier = [{"proposal_id": p["proposal_id"], "reasons": ["drafted in an earlier demo run"]}
               for p in pending if started and _stamp(p["created_at"]) < started]
    pending = [p for p in pending if not (started and _stamp(p["created_at"]) < started)]
    if not pending:
        return [], earlier
    windows = store.query(q["hero_window"])
    if not windows:
        return [], earlier + [{"proposal_id": p["proposal_id"], "reasons": ["no hero segment_metrics row to replay against"]}
                              for p in pending]
    current, superseded = partition(pending, active, windows[0], lambda args: store.query(q["replay"], **args))
    return current, earlier + superseded
