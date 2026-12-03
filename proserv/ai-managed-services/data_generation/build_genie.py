import json, uuid
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
# Warehouse: set by src/deploy/deploy_genie.py (DAB) or GENIE_WAREHOUSE_ID when run directly.
WH = __import__("os").environ.get("GENIE_WAREHOUSE_ID") or __import__("os").environ.get("DATABRICKS_WAREHOUSE_ID", "")
import os as _os
# GENIE_SCHEMA=vantage_live_d849bb builds the LIVE space (title gets " · Live").
S = _os.environ.get("GENIE_CATALOG", "solution_builder") + "." + _os.environ.get("GENIE_SCHEMA", "demo_managed_services_incident_cockpit_d849bb")
LIVE = "vantage_live" in S

def nid(): return uuid.uuid4().hex

sample_questions = [
    "What's our first-contact resolution and open backlog over the last 28 days versus the cohort?",
    "Which clients are flagged as affected, and why is their payments backlog rising?",
    "Where are payments incidents losing time? Break it down by queue.",
    "Is this structural or normal variation across the cohort?",
    "What does the benchmark client do differently?",
    "Which clients are at risk and how much credit is exposed?",
    "What should I change this week, and what does each option cost?",
]

AO = f"(SELECT as_of_ts FROM {S}.silver_scan_metadata)"
example_sqls = [
    ("What's our FCR over the last 28 days versus the cohort?",
     f"SELECT CASE WHEN is_affected THEN 'Affected' ELSE 'Cohort' END AS grp, ROUND(MEASURE(`fcr_rate`),1) AS fcr_rate, ROUND(MEASURE(`handoffs_per_incident`),2) AS hpi, MEASURE(`open_backlog`) AS open_backlog, MEASURE(`sla_breaches`) AS sla_breaches FROM {S}.mv_service WHERE date > DATE_SUB(CAST({AO} AS DATE), 28) GROUP BY ALL"),
    ("Why is payments backlog rising? Show handoffs per incident by week, affected vs cohort.",
     f"SELECT week, aff_hpi, cohort_hpi, hpi_delta, is_escalating FROM {S}.gold_signal_escalation ORDER BY week"),
    ("Which clients are affected and why?",
     f"SELECT client_name, payments_hpi_28d, practice_median_hpi, payments_incidents_28d FROM {S}.silver_client_signal WHERE is_affected ORDER BY payments_hpi_28d DESC"),
    ("What is the root cause of the handoff spike?",
     f"SELECT hpi_now, hpi_baseline, hpi_nonmistriaged, mistriage_pct, handoff_growth_from_mistriage_pct, top_categories, volume_change_pct, gap_shift_window, breaches_in_gap_pct, specialists_on_gap_shift, specialists_total FROM {S}.gold_signal_root_cause"),
    ("What are the root causes of each finding, and what was ruled out?",
     f"SELECT finding_id, kind, rank, statement FROM {S}.gold_finding_root_causes ORDER BY finding_id, rank"),
    ("Which shift has a specialist coverage gap?",
     f"SELECT shift_window, breaches, breach_share_pct, specialists, specialist_share_pct, is_coverage_gap FROM {S}.gold_signal_coverage_gap ORDER BY gap_score DESC"),
    ("Where do payments incidents lose time? Break down by queue.",
     f"SELECT queue, COUNT(*) AS incidents, SUM(CASE WHEN is_mistriaged THEN 1 ELSE 0 END) AS mistriaged, ROUND(AVG(handoff_count),2) AS avg_handoffs FROM {S}.silver_incidents WHERE is_payments AND is_affected AND created_ts > {AO} - INTERVAL 28 DAYS GROUP BY queue ORDER BY incidents DESC"),
    ("What does the benchmark client do differently?",
     f"SELECT client_name, intake_design, itsm_tool, payments_handoffs_per_incident, payments_fcr_pct, queues_used, kb_usage_pct, auto_resolve_pct FROM {S}.gold_client_ops_profile WHERE practice = 'Financial Services' ORDER BY payments_handoffs_per_incident"),
    ("Which clients are at risk and how much credit is exposed?",
     f"SELECT client_name, health_status, credits_exposed_usd, breach_window_days, p2_attainment_pct, sla_critical_floor_pct, breaches_remaining_before_floor FROM {S}.gold_client_scorecard WHERE health_status='at_risk' ORDER BY credits_exposed_usd DESC"),
    ("What should I change this week and what does each path cost?",
     f"SELECT finding_id, title, evidence_pct, evidence_label, timeframe, expected_impact, effort, addresses_root_cause, msa_constraint FROM {S}.gold_remediation_paths ORDER BY finding_id, evidence_pct DESC"),
]

text = ["\n".join([
    "## PURPOSE",
    "- Service-delivery analytics for a Service Delivery Director at a managed-services provider (MSP) running IT/service operations for clients across four practices (verticals).",
    "",
    "## CLOCK",
    "- 'Now' is the scan clock silver_scan_metadata.as_of_ts — NEVER current_date(). 'Last 28 days' = created_ts > as_of_ts - INTERVAL 28 DAYS.",
    "",
    "## DISAMBIGUATION",
    "- The monitored incident segment (currently 'payments') is defined in silver_focus_segment (label, categories, specialist_skills, intake_queue). Segment incidents = is_payments = true (category IN silver_focus_segment.categories). Read the table rather than assuming category names.",
    "- 'Affected clients' = is_affected = true. It is COMPUTED in silver_client_signal (segment handoffs/incident over 28 days >= practice median + gold_detection_rules.handoff_divergence_threshold). Never assume names; query it.",
    "- 'The cohort' = non-affected clients in the same practice over the SAME 28-day window. Use pooled rates (SUM/SUM), never averages of per-client percentages. gold_signal_handoff_divergence holds the cohort hpi and FCR.",
    "- 'Benchmark client' = gold_signal_benchmark (lowest-hpi non-affected client in the affected practice).",
    "- 'Mis-triaged' = segment incident first routed to silver_focus_segment.intake_queue with >= gold_detection_rules.mistriage_min_handoffs handoffs (is_mistriaged).",
    "- FCR is a % of RESOLVED incidents only.",
    "- 'hpi' / handoffs_per_incident = average queue handoffs per incident (a routing-churn measure). It is NOT backlog. Backlog = open incidents (open_backlog). Always say 'handoffs per incident' in answers.",
    "- Headline KPIs (FCR, handoffs per incident, open backlog, SLA breaches, credits, mistriage rate, KB usage, auto-resolve, reopen rate) come from mv_service via MEASURE().",
    "- Health status, breach window and alert thresholds are computed: gold_client_scorecard / gold_client_health_snapshot, gold_sla_breach_window, gold_detection_rules.",
    "- To explain WHY something fired, or what a threshold is, read silver_detection_rules (rule_id, value, unit, description, used_by) — one documented row per rule.",
    "",
    "- Margin, ARR at renewal risk, practice roll-ups, scope creep and the VP findings (VPF-*) are NOT in this space — they live in the Portfolio Commercial space.",
    "",
    "## WHERE TO LOOK",
    "- Weekly escalation: gold_signal_escalation. Root cause decomposition: gold_signal_root_cause. Root-cause list per finding (cause / ruled_out / benchmark): gold_finding_root_causes. Shift coverage gaps: gold_signal_coverage_gap. Findings + evidence: gold_findings. Options: gold_remediation_paths. Which causes the playbook covers (covered / blocked / no_play + reason): gold_playbook_coverage.",
    "- Trends at portfolio/practice/client grain: gold_kpi_trend (filter scope_type). Operating model per client: gold_client_ops_profile.",
    "",
    "## CONSTRAINTS",
    "- Cross-client comparisons use normalized benchmark views only — never expose one client's row-level data when answering a cohort question.",
    "",
    "## Instructions you must follow when providing summaries",
    "- Lead with the answer, then the evidence. State the time window used. Quote numbers from the query results, never from memory.",
])]

def tbl(ident, cfgs=None):
    t = {"identifier": ident}
    if cfgs: t["column_configs"] = sorted(cfgs, key=lambda c: c["column_name"])
    return t

tables = sorted([
    tbl(f"{S}.mv_service"),
    tbl(f"{S}.gold_handoff_weekly"),
    tbl(f"{S}.gold_client_scorecard", [
        {"column_name":"client_name","enable_entity_matching":True,"enable_format_assistance":True},
        {"column_name":"health_status","enable_entity_matching":True},
    ]),
    tbl(f"{S}.gold_cohort_benchmark"),
    tbl(f"{S}.gold_findings", [{"column_name":"severity","enable_entity_matching":True}]),
    tbl(f"{S}.gold_remediation_paths"),
    tbl(f"{S}.gold_signal_escalation"),
    tbl(f"{S}.gold_signal_root_cause"),
    tbl(f"{S}.gold_finding_root_causes"),
    tbl(f"{S}.gold_playbook_coverage"),
    tbl(f"{S}.gold_signal_coverage_gap"),
    tbl(f"{S}.gold_signal_handoff_divergence"),
    tbl(f"{S}.gold_signal_benchmark"),
    tbl(f"{S}.gold_pattern_targets"),
    tbl(f"{S}.gold_sla_breach_window"),
    tbl(f"{S}.gold_client_ops_profile", [{"column_name":"client_name","enable_entity_matching":True}]),
    tbl(f"{S}.gold_client_health_snapshot"),
    tbl(f"{S}.gold_kpi_trend"),
    tbl(f"{S}.gold_detection_rules"),
    tbl(f"{S}.silver_detection_rules"),
    tbl(f"{S}.silver_focus_segment"),
    tbl(f"{S}.silver_client_signal"),
    tbl(f"{S}.silver_scan_metadata"),
    tbl(f"{S}.silver_incidents", [
        {"column_name":"queue","enable_entity_matching":True},
        {"column_name":"category","enable_entity_matching":True},
        {"column_name":"domain","enable_entity_matching":True},
    ]),
], key=lambda t: t["identifier"])

payload = {
    "version": 2,
    "config": {"sample_questions": sorted([{"id": nid(), "question": [q]} for q in sample_questions], key=lambda x: x["id"])},
    "data_sources": {"tables": tables},
    "instructions": {
        "text_instructions": [{"id": nid(), "content": text}],
        "example_question_sqls": sorted([{"id": nid(), "question":[q], "sql":[s]} for q,s in example_sqls], key=lambda x: x["id"]),
    },
}

desc = ("Delivery Manager / service operations for a managed-services provider (MSP): incidents, handoffs, FCR, SLA, backlog, client health, findings FND-* and remediation paths. Every metric is computed from incidents, "
        "contracts and staffing as of the scan clock: affected clients, cohort norms, root cause, SLA breach windows "
        "and remediation options. Ask the suggested questions in order to trace root cause and rank remediations.")

# Imported by src/deploy/deploy_genie.py (DAB) for `payload`/`desc`; run directly to update the demo space.
if __name__ == "__main__":
    import os
    SPACE_ID = os.environ.get("GENIE_SPACE_ID", "")  # set to update an existing space in place; empty → create
    assert WH, "set GENIE_WAREHOUSE_ID (or DATABRICKS_WAREHOUSE_ID)"
    if SPACE_ID:
        resp = w.genie.update_space(space_id=SPACE_ID, title=("Service Ops (Delivery Manager) · Live_d849bb" if LIVE else "Service Ops (Delivery Manager)_d849bb"),
                                    description=desc, warehouse_id=WH, serialized_space=json.dumps(payload))
    else:
        PARENT = f"/Workspace/Users/{w.current_user.me().user_name}/genie_spaces"
        w.workspace.mkdirs(PARENT)
        resp = w.genie.create_space(warehouse_id=WH, title=("Service Ops (Delivery Manager) · Live_d849bb" if LIVE else "Service Ops (Delivery Manager)_d849bb"),
                                    description=desc, parent_path=PARENT, serialized_space=json.dumps(payload))
    print("SPACE_ID", resp.space_id)
