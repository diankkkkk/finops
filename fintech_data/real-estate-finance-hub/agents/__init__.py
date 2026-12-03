"""Agent registry + trigger dispatcher for the Finance Intelligence Hub.

Each agent shares a lightweight BaseAgent that records runs to
<catalog>.<schema>.agent_run_history and writes an immutable audit record.
Agents run synchronously here (demo scale); in production the heavy steps are
Databricks Jobs / Structured Streaming as defined in databricks.yml.
"""
import json
import time
import uuid
import threading

import config
from utils import db


# ── Static metadata (from real_estate_finance_hub_spec.json) ───────────────────────
AGENT_META = {
    "property_data_sync": {
        "name": "Property data sync", "icon": "ti-database", "color": "navy",
        "schedule_label": "Nightly · 61K properties", "status_hint": "idle",
        "description": "Nightly ETL syncing the property ERP + the rent-roll system property data, rent rolls, occupancy and work orders into Delta Lake, then reconciling the unified ledger and refreshing caches.",
        "steps": [("sync_erp", "Sync property ERP data"), ("sync_rentroll", "Sync rent-roll data"),
                   ("reconcile_ledger", "Reconcile unified ledger"), ("refresh_caches", "Refresh dashboard caches")],
    },
    "scenario_agent": {
        "name": "Scenario agent", "icon": "ti-git-branch", "color": "coral",
        "schedule_label": "Fires on lever change · live", "status_hint": "live",
        "description": "Applies lever deltas to the base financial model, reprojects NOI and cashflow, runs Monte Carlo sensitivity, and writes a narrative summary. Also parses plain-English scenarios.",
        "steps": [("parse_input", "Parse lever values or NL instruction"), ("apply_deltas", "Apply deltas to base model"),
                   ("reproject", "Reproject NOI, cashflow, margin"), ("monte_carlo", "Monte Carlo sensitivity sweep"),
                   ("narrative", "Generate narrative summary")],
    },
    "anomaly_detector": {
        "name": "Anomaly detector", "icon": "ti-wave-sine", "color": "navy",
        "schedule_label": "Continuous streaming", "status_hint": "live",
        "description": "Streams the transaction feed and uses z-score + isolation forest to flag unusual spikes in any expense or revenue category by market, auto-resolving low-confidence flags or escalating via Slack.",
        "steps": [("stream_feed", "Stream transaction feed"), ("zscore", "Z-score outlier detection"),
                   ("isolation_forest", "Isolation forest scoring"), ("triage", "Auto-resolve or escalate")],
    },
    "budget_watchdog": {
        "name": "Budget watchdog", "icon": "ti-alarm", "color": "gold",
        "schedule_label": "Every 6h · 12 markets", "status_hint": "alert",
        "description": "Pulls actuals vs budgets across all 12 markets every 6 hours, computes run-rate burn per market, flags categories on track to exceed budget by >5%, and drafts a reallocation memo.",
        "steps": [("pull_actuals", "Pull actuals vs budgets"), ("burn_rate", "Compute burn rate by market"),
                   ("flag_breaches", "Flag breaches >5% over budget"), ("reallocation_memo", "Draft reallocation proposal")],
    },
    "report_narrator": {
        "name": "Report narrator", "icon": "ti-file-analytics", "color": "purple",
        "schedule_label": "Weekly Mon 8 AM + on demand", "status_hint": "idle",
        "description": "Identifies the top 3 KPI variances, attributes root cause, drafts a board-ready executive narrative in the CFO voice, and distributes via email + Slack.",
        "steps": [("gather_kpis", "Gather portfolio KPI deltas"), ("identify_variances", "Identify top 3 variances"),
                   ("draft_narrative", "Draft executive narrative"), ("distribute", "Email + Slack to stakeholders")],
    },
    "acquisition_screener": {
        "name": "Acquisition screener", "icon": "ti-home-search", "color": "green",
        "schedule_label": "Weekly market scan", "status_hint": "idle",
        "description": "Pulls MLS + off-market data across target markets, scores each property against the 5.5% cap-rate hurdle and NOI-yield thresholds, ranks the top 20, and drafts an underwriting summary per property.",
        "steps": [("pull_mls", "Pull MLS + off-market data"), ("score_cap_rate", "Score cap rate vs hurdle"),
                   ("rank_candidates", "Rank top 20 candidates"), ("generate_summaries", "Generate underwriting summaries")],
    },
    "investor_reporting_agent": {
        "name": "Investor reporting agent", "icon": "ti-presentation", "color": "teal",
        "schedule_label": "Quarterly · day +3 post-earnings", "status_hint": "idle",
        "description": "Assembles, AI-drafts and distributes the full investor supplemental package with parallel drafting and a CFO approval gate before publishing to the IR portal and analysts.",
        "steps": [("pull_financials", "Pull financials from Delta Lake"), ("pull_ops_metrics", "Pull ops metrics"),
                   ("pull_peer_data", "Pull peer REIT data"), ("validate_reconcile", "Validate & reconcile vs GL"),
                   ("draft_commentary", "AI draft: mgmt commentary"), ("draft_tables", "AI draft: supplemental tables"),
                   ("draft_variance", "AI draft: variance attribution"), ("draft_qa", "AI draft: analyst Q&A prep"),
                   ("cfo_review", "Route to CFO for approval"), ("assemble_package", "Assemble PDF package"),
                   ("publish_ir_portal", "Publish to IR portal"), ("distribute_analysts", "Email analyst list"),
                   ("sec_filing", "Prepare 8-K exhibit"), ("audit_log", "Write immutable audit log")],
    },
}


class BaseAgent:
    agent_id = "base"

    def __init__(self):
        self.meta = AGENT_META[self.agent_id]
        self.steps = self.meta["steps"]
        self.result = None  # {title, md, summary} — the artifact a run produced, for the UI

    # -- run lifecycle --------------------------------------------------------
    def _init_run(self, params):
        """Create the run_id and write the initial 'running' row (fast, one write)."""
        run_id = f"run-{uuid.uuid4().hex[:10]}"
        step_state = [{"id": sid, "label": lbl, "status": "pending"} for sid, lbl in self.steps]
        self._write_run(run_id, "running", step_state, params.get("triggered_by", "manual"))
        return run_id, step_state

    def _execute(self, run_id, step_state, params):
        triggered_by = params.get("triggered_by", "manual")
        status, err = "success", None
        try:
            for i, (sid, _lbl) in enumerate(self.steps):
                step_state[i]["status"] = "active"
                self._write_run(run_id, "running", step_state, triggered_by)
                result = self._do_step(sid, params)
                step_state[i]["status"] = result or "done"
                if result == "alert":
                    status = "alert"
        except Exception as e:  # noqa
            status, err = "failed", str(e)[:300]
        self._write_run(run_id, status, step_state, triggered_by, completed=True, error=err)
        db.log_audit_event(params.get("user", "system"), "agent_run", "agent",
                           self.agent_id, "", json.dumps({"status": status}), run_id)
        return run_id

    def run(self, params=None):
        """Run synchronously (used by scheduled jobs / notebooks)."""
        params = params or {}
        run_id, step_state = self._init_run(params)
        return self._execute(run_id, step_state, params)

    def run_async(self, params=None):
        """Kick off the run in a background thread; return run_id immediately."""
        params = params or {}
        run_id, step_state = self._init_run(params)
        threading.Thread(target=self._execute, args=(run_id, step_state, params),
                         daemon=True).start()
        return run_id

    def _do_step(self, step_id, params):
        """Override per agent. Return 'done'/'alert'/'active' or None (=done)."""
        time.sleep(0.05)
        return "done"

    def _write_run(self, run_id, status, steps, triggered_by, completed=False, error=None):
        def esc(s):
            return str(s).replace("'", "''")
        steps_json = esc(json.dumps(steps))
        completed_sql = "current_timestamp()" if completed else "NULL"
        err_sql = f"'{esc(error)}'" if error else "NULL"
        # upsert pattern: delete prior row then insert (small demo scale)
        db.execute(f"DELETE FROM {config.FQ}.agent_run_history WHERE run_id='{run_id}'")
        db.execute(
            f"INSERT INTO {config.FQ}.agent_run_history VALUES ("
            f"'{run_id}', '{self.agent_id}', current_timestamp(), {completed_sql}, "
            f"'{status}', '{steps_json}', '{esc(triggered_by)}', {err_sql})")

    def get_status(self, run_id):
        return get_agent_status(run_id)


# Concrete agents (imported lazily to avoid circulars during registry build)
from .property_data_sync import PropertyDataSyncAgent  # noqa: E402
from .scenario_agent import ScenarioAgent  # noqa: E402
from .anomaly_detector import AnomalyDetectorAgent  # noqa: E402
from .budget_watchdog import BudgetWatchdogAgent  # noqa: E402
from .report_narrator import ReportNarratorAgent  # noqa: E402
from .acquisition_screener import AcquisitionScreenerAgent  # noqa: E402
from .investor_reporting_agent import InvestorReportingAgent  # noqa: E402

AGENT_REGISTRY = {
    "property_data_sync": PropertyDataSyncAgent,
    "scenario_agent": ScenarioAgent,
    "anomaly_detector": AnomalyDetectorAgent,
    "budget_watchdog": BudgetWatchdogAgent,
    "report_narrator": ReportNarratorAgent,
    "acquisition_screener": AcquisitionScreenerAgent,
    "investor_reporting_agent": InvestorReportingAgent,
}


def trigger_agent(agent_id, params=None):
    """Trigger an agent by ID (non-blocking). Returns run_id immediately."""
    if agent_id not in AGENT_REGISTRY:
        raise ValueError(f"Unknown agent: {agent_id}")
    return AGENT_REGISTRY[agent_id]().run_async(params or {})


def get_agent_status(run_id):
    df = db.query(f"SELECT run_id, agent_id, status, steps_json, started_at, completed_at "
                  f"FROM {config.FQ}.agent_run_history WHERE run_id='{run_id}'", ttl=2)
    if df.empty:
        return {"run_id": run_id, "status": "unknown", "steps": []}
    row = df.iloc[0]
    try:
        steps = json.loads(row["steps_json"])
    except Exception:
        steps = []
    return {"run_id": run_id, "agent_id": row["agent_id"], "status": row["status"], "steps": steps}


def _parse_steps(s):
    try:
        return json.loads(s)
    except Exception:
        return []


def latest_run(agent_id):
    df = db.query(f"SELECT run_id, status, steps_json FROM {config.FQ}.agent_run_history "
                  f"WHERE agent_id='{agent_id}' ORDER BY started_at DESC LIMIT 1", ttl=2)
    if df.empty:
        return None
    row = df.iloc[0]
    return {"run_id": row["run_id"], "status": row["status"], "steps": _parse_steps(row["steps_json"])}


def result_summary(agent_id):
    """A friendly one-line description of what the agent most recently produced."""
    FQ = config.FQ
    try:
        if agent_id == "investor_reporting_agent":
            df = db.query(f"SELECT package_id, quarter FROM {FQ}.ir_packages WHERE published_to_ir_portal "
                          f"ORDER BY created_at DESC LIMIT 1", ttl=8)
            if not df.empty:
                r = df.iloc[0]
                return f"IR package {r['package_id']} ({r['quarter']}) published to the IR portal, emailed to analysts, 8-K exhibit prepared."
        elif agent_id == "budget_watchdog":
            n = db.scalar(f"SELECT count(*) FROM {FQ}.budget_variance_log WHERE variance_pct>5", 0, ttl=8)
            df = db.query(f"SELECT market, category, variance_pct FROM {FQ}.budget_variance_log "
                          f"WHERE variance_pct>5 ORDER BY variance_pct DESC LIMIT 1", ttl=8)
            if not df.empty:
                r = df.iloc[0]
                return f"{int(n)} markets over budget — {r['market']} {r['category']} +{float(r['variance_pct']):.0f}%. Reallocation memo drafted."
        elif agent_id == "acquisition_screener":
            df = db.query(f"SELECT address, cap_rate FROM {FQ}.acquisition_pipeline ORDER BY rank LIMIT 1", ttl=8)
            if not df.empty:
                r = df.iloc[0]
                return f"Top candidate: {r['address']} at {float(r['cap_rate']):.2f}% cap rate. 20 deals ranked & underwritten."
        elif agent_id == "anomaly_detector":
            n = db.scalar(f"SELECT count(*) FROM {FQ}.anomaly_alerts WHERE status IN ('open','investigating')", 0, ttl=8)
            df = db.query(f"SELECT category, market, amount FROM {FQ}.anomaly_alerts "
                          f"WHERE status IN ('open','investigating') ORDER BY zscore DESC LIMIT 1", ttl=8)
            if not df.empty:
                r = df.iloc[0]
                return f"{int(n)} open anomalies — largest {r['category']} in {r['market']} ${float(r['amount']):,.0f}."
        elif agent_id == "report_narrator":
            df = db.query(f"SELECT period, narrative_text FROM {FQ}.narrative_log ORDER BY created_at DESC LIMIT 1", ttl=8)
            if not df.empty:
                r = df.iloc[0]
                return f"{r['period']} board narrative drafted & distributed: “{str(r['narrative_text'])[:90]}…”"
        elif agent_id == "property_data_sync":
            n = db.scalar(f"SELECT count(*) FROM {FQ}.property_master", 0, ttl=30)
            return f"Synced {int(n)} properties; rent rolls, occupancy and the unified ledger reconciled."
        elif agent_id == "scenario_agent":
            return "Live — re-projects NOI and runs Monte Carlo on every lever change."
    except Exception:
        pass
    return None


def execute_and_report(agent_id, params=None):
    """Run an agent SYNCHRONOUSLY and return the concrete artifact it produced, so a
    UI trigger shows real output (a drafted memo, freshly-flagged anomalies, a
    narrative) — not just a 'run started' acknowledgement.

    UI runs are EPHEMERAL by default (persist=False): agents compute and stash their
    result on `self.result` but do NOT write to the shared demo tables. Returns
    {run_id, status, artifact_title, artifact_md, what_changed}."""
    if agent_id not in AGENT_REGISTRY:
        raise ValueError(f"Unknown agent: {agent_id}")
    p = {"persist": False, "triggered_by": "ui"}
    p.update(params or {})
    agent = AGENT_REGISTRY[agent_id]()
    run_id = agent.run(p)
    status = get_agent_status(run_id).get("status", "success")
    res = getattr(agent, "result", None) or {}
    title, md, changed = res.get("title"), res.get("md"), res.get("summary")
    if not md:  # agents without a rich result → fall back to a canned summary
        md = result_summary(agent_id)
    return {"run_id": run_id, "status": status, "artifact_title": title,
            "artifact_md": md, "what_changed": changed}


def latest_runs():
    """Latest run per agent in a single query → {agent_id: {run_id, status, steps}}."""
    df = db.query(
        f"SELECT run_id, agent_id, status, steps_json FROM ("
        f"  SELECT *, row_number() OVER (PARTITION BY agent_id ORDER BY started_at DESC) rn "
        f"  FROM {config.FQ}.agent_run_history) WHERE rn = 1", ttl=2)
    out = {}
    for _, r in df.iterrows():
        out[r["agent_id"]] = {"run_id": r["run_id"], "status": r["status"],
                              "steps": _parse_steps(r["steps_json"])}
    return out
