# Genie space #2 — Portfolio Commercial (Delivery VP). Split from the
# service-ops space so "at risk", "margin" and "findings" each mean ONE thing
# per space. Set GENIE_VP_SPACE_ID to update in place; empty → create.
import json, os, uuid
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
# Warehouse: set by src/deploy/deploy_genie.py (DAB) or GENIE_WAREHOUSE_ID when run directly.
WH = __import__("os").environ.get("GENIE_WAREHOUSE_ID") or __import__("os").environ.get("DATABRICKS_WAREHOUSE_ID", "")
import os as _os
# GENIE_SCHEMA=vantage_live_d849bb builds the LIVE space (title gets " · Live").
S = _os.environ.get("GENIE_CATALOG", "solution_builder") + "." + _os.environ.get("GENIE_SCHEMA", "demo_managed_services_incident_cockpit_d849bb")
LIVE = "vantage_live" in S
TITLE = "Portfolio Commercial (Delivery VP) · Live_d849bb" if LIVE else "Portfolio Commercial (Delivery VP)_d849bb"

def nid(): return uuid.uuid4().hex

sample_questions = [
    "How is blended margin trending versus the baseline quarter, and which practices drive it?",
    "Which fixed-fee accounts have scope creep and what is each one leaking?",
    "How much ARR is at renewal risk and on which accounts?",
    "Where are senior architects concentrated, and which accounts have named-resource clauses?",
    "Which practice is the reference model and what is porting it worth?",
    "Show the evidence behind the VP findings.",
]

example_sqls = [
    ("How is blended margin trending versus the baseline quarter?",
     f"SELECT current_quarter, baseline_quarter, blended_margin_pct, blended_margin_q1_pct, margin_delta_bps_vs_q1, arr_at_renewal_risk_usd, accounts_at_renewal_risk, nrr_pct, nrr_delta_pts FROM {S}.gold_vp_kpis"),
    ("Margin by practice versus the baseline quarter",
     f"SELECT practice, blended_margin_pct, margin_target_pct, margin_delta_bps_vs_q1, revenue_usd, arr_at_risk_usd, avg_scope_creep_pct, pyramid_ratio FROM {S}.gold_practice_rollup ORDER BY margin_delta_bps_vs_q1"),
    ("Margin by practice by quarter",
     f"SELECT practice, quarter, revenue_usd, delivered_cost_usd, effort_hours, margin_pct FROM {S}.gold_practice_quarterly ORDER BY practice, quarter"),
    ("Which fixed-fee accounts have scope creep and what is each one leaking?",
     f"SELECT client_name, practice, effort_growth_pct, revenue_change_pct, annual_leak_usd, renewal_in_days, renews_within_horizon FROM {S}.gold_scope_creep_engagements ORDER BY annual_leak_usd DESC"),
    ("Show the evidence behind the VP findings, per account or practice.",
     f"SELECT finding_id, subject, practice, effort_growth_pct, revenue_change_pct, annual_leak_usd, renewal_in_days, primary_architects, arr_usd, named_resource_clause, margin_pct, pyramid_ratio FROM {S}.gold_vp_finding_evidence ORDER BY finding_id, subject"),
    ("Which accounts are at renewal risk?",
     f"SELECT client_name, practice, health_status, arr_usd, renewal_in_days, named_resource_clause FROM {S}.gold_client_scorecard WHERE health_status IN ('at_risk','watch') ORDER BY renewal_in_days"),
]

text = ["\n".join([
    "## PURPOSE",
    "- Commercial portfolio analytics for the Delivery VP at a managed-services provider (MSP): margin, ARR at renewal risk, NRR, staffing pyramid, practice roll-ups and the VP findings VPF-01..03.",
    "",
    "## CLOCK",
    "- Quarters come from the data (current_quarter / baseline_quarter columns) — never assume a quarter. 'Now' is silver_scan_metadata.as_of_ts.",
    "",
    "## DISAMBIGUATION",
    "- 'At risk' in this space = ARR at renewal risk: at_risk/watch accounts renewing within the horizon (gold_vp_kpis, gold_client_scorecard.arr_usd / renewal_in_days).",
    "- 'Margin' = delivered margin (revenue − delivered cost) / revenue. Portfolio: gold_vp_kpis. Practice: gold_practice_rollup / gold_practice_quarterly. Changes are in bps vs the baseline quarter.",
    "- 'Scope creep' = fixed-fee engagement whose delivered effort grew vs the baseline quarter while revenue stayed flat: gold_scope_creep_engagements, one row per engagement with its OWN effort_growth_pct and annual_leak_usd. Never apply a practice-level margin or growth figure to an individual account.",
    "- 'Findings' here = VP findings VPF-* (gold_vp_findings_facts; per-account/practice evidence in gold_vp_finding_evidence).",
    "- Qualitative conclusions (reference practice, stable, declining, steepest decline, top-heavy, repricing overdue, decline concentrated, largest lever) are boolean flags in gold_practice_insight_flags / gold_portfolio_insight_flags. Only assert a conclusion when its flag is true.",
    "- Thresholds: gold_detection_rules (wide) / silver_detection_rules (documented).",
    "- Incident/SLA/handoff questions belong to the Service Ops space.",
    "",
    "## Instructions you must follow when providing summaries",
    "- Lead with the answer, then the evidence. Name the quarters compared. Quote numbers from the query results, never from memory.",
])]

def tbl(ident, cfgs=None):
    t = {"identifier": ident}
    if cfgs: t["column_configs"] = sorted(cfgs, key=lambda c: c["column_name"])
    return t

tables = sorted([
    tbl(f"{S}.gold_vp_kpis"),
    tbl(f"{S}.gold_vp_findings_facts", [{"column_name":"finding_id","enable_entity_matching":True}]),
    tbl(f"{S}.gold_vp_finding_evidence", [{"column_name":"subject","enable_entity_matching":True}]),
    tbl(f"{S}.gold_scope_creep_engagements", [{"column_name":"client_name","enable_entity_matching":True}]),
    tbl(f"{S}.gold_practice_rollup", [{"column_name":"practice","enable_entity_matching":True}]),
    tbl(f"{S}.gold_practice_quarterly"),
    tbl(f"{S}.gold_practice_insight_flags"),
    tbl(f"{S}.gold_portfolio_insight_flags"),
    tbl(f"{S}.gold_client_scorecard", [{"column_name":"client_name","enable_entity_matching":True}]),
    tbl(f"{S}.gold_detection_rules"),
    tbl(f"{S}.silver_detection_rules"),
    tbl(f"{S}.silver_scan_metadata"),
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

desc = ("Delivery VP / commercial portfolio for a managed-services provider: blended and practice margin, ARR at renewal "
        "risk, NRR, staffing pyramid, fixed-fee scope creep per account, and the VP findings VPF-* with their evidence.")
# Imported by src/deploy/deploy_genie.py (DAB) for `payload`/`desc`/`TITLE`; run directly to update the demo space.
if __name__ == "__main__":
    SPACE_ID = os.environ.get("GENIE_VP_SPACE_ID", "")  # set to update an existing space in place; empty → create
    assert WH, "set GENIE_WAREHOUSE_ID (or DATABRICKS_WAREHOUSE_ID)"
    if SPACE_ID:
        resp = w.genie.update_space(space_id=SPACE_ID, title=TITLE, description=desc, warehouse_id=WH,
                                    serialized_space=json.dumps(payload))
    else:
        PARENT = f"/Workspace/Users/{w.current_user.me().user_name}/genie_spaces"
        w.workspace.mkdirs(PARENT)
        resp = w.genie.create_space(warehouse_id=WH, title=TITLE, description=desc, parent_path=PARENT,
                                    serialized_space=json.dumps(payload))
    print("SPACE_ID", resp.space_id)
