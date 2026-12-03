"""Create a Genie space for the Fund Operations Demo.

Usage:
    python3 scripts/create_genie_space.py

Outputs the GENIE_SPACE_ID (consumed by post_deploy.py).
"""

import json
import os
import subprocess
import sys

PROFILE = os.environ.get("DATABRICKS_PROFILE", "")
CATALOG = os.environ.get("CATALOG_NAME", "fund_ops_demo_catalog")
SCHEMA = os.environ.get("SCHEMA_NAME", "fund_ops_demo")
WAREHOUSE_ID = os.environ.get("WAREHOUSE_ID", os.environ.get("DATABRICKS_WAREHOUSE_ID", ""))
FQ = f"{CATALOG}.{SCHEMA}"

TABLES = [
    "funds", "custodians", "accounting_systems", "pricing_sources", "benchmarks",
    "securities", "nav_daily", "nav_components", "positions", "recon_breaks",
    "performance_attribution", "security_attribution", "fund_returns", "nav_pack", "nav_pack_approvals",
]

INSTRUCTIONS = """You are a CFO-level fund operations analytics assistant for Summit Harbor Capital, a multi-strategy alternative asset manager (~$85B AUM across 12 funds). You answer questions about NAV, reconciliation breaks, and performance attribution.

Key tables:
- nav_daily: daily NAV per fund (nav_usd = internal NAV, custodian_nav_usd = custodian's independent NAV, nav_diff_bps = difference in basis points). Latest as_of_date is 2026-07-17.
- nav_components: NAV decomposed into governed inputs (component_type in market/accrual/cash/fee), each tagged with source_id + source_kind for lineage.
- recon_breaks: reconciliation exceptions. break_type in (pricing, position, cash, corporate_action); status in (open, escalated, auto_resolved, resolved). resolution_source='AI' means straight-through auto-resolution. is_material = amount over the materiality threshold.
- performance_attribution: monthly return decomposition per fund per sector (allocation_effect_bps, selection_effect_bps, interaction_effect_bps, total_active_bps). Period format 'YYYY-MM'. funds.portfolio_manager lets you aggregate attribution by portfolio manager.
- security_attribution: security-level selection effect within a sector (fund_id, period, sector, security_id, ticker, security_name, selection_effect_bps) — drill-down under performance_attribution's sector selection effect.
- fund_returns: monthly portfolio_return_pct vs benchmark_return_pct, active_return_bps.
- nav_pack: month-end NAV packs with approval status (draft, pending_approval, approved).

Key joins:
- nav_daily.fund_id = funds.fund_id
- recon_breaks.fund_id = funds.fund_id; recon_breaks.custodian_id = custodians.custodian_id
- performance_attribution.fund_id = funds.fund_id; .benchmark_id = benchmarks.benchmark_id
- funds.custodian_id = custodians.custodian_id; funds.system_id = accounting_systems.system_id

Definitions:
- Active return (bps) = portfolio return minus benchmark return, x100.
- A break is "material" when amount_usd >= materiality_threshold.
- Machine-driven resolution rate = auto_resolved breaks / total resolved breaks."""

SAMPLE_QUESTIONS = [
    "What is the total NAV across all funds as of the latest date?",
    "Which funds have the largest NAV disagreement with their custodian in basis points?",
    "How many reconciliation breaks were auto-resolved by AI versus a human?",
    "Show the performance attribution for the Harbor Global Equity Fund for the latest month",
    "Which funds have open or escalated breaks right now?",
]


def run_cli(*args):
    cmd = ["databricks"] + list(args)
    if PROFILE:
        cmd += ["--profile", PROFILE]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"ERROR: {result.stderr.strip()}")
        return None
    return result.stdout.strip()


def main():
    if not PROFILE:
        print("ERROR: DATABRICKS_PROFILE not set.")
        sys.exit(1)

    wh_id = WAREHOUSE_ID
    if not wh_id:
        raw = run_cli("api", "get", "/api/2.0/sql/warehouses")
        if raw:
            warehouses = json.loads(raw).get("warehouses", [])
            if warehouses:
                wh_id = warehouses[0]["id"]
                print(f"  Auto-detected warehouse: {wh_id}")

    table_ids = [f"{FQ}.{t}" for t in TABLES]

    import hashlib
    sample_q = []
    for i, q in enumerate(SAMPLE_QUESTIONS):
        qid = hashlib.md5(f"sample-{i}-{q}".encode()).hexdigest()
        sample_q.append({"id": qid, "question": [q]})

    serialized = json.dumps({
        "version": 2,
        "instructions": {"text_instructions": [{"content": [INSTRUCTIONS]}]},
        "config": {"sample_questions": sample_q},
        "data_sources": {"tables": [{"identifier": t} for t in sorted(table_ids)]},
    })

    display_name = "Summit Harbor Fund Operations Assistant"
    description = "CFO-level fund operations analytics assistant. Ask about NAV, custodian reconciliation, break resolution, and performance attribution."

    existing_id = None
    list_raw = run_cli("api", "get", "/api/2.0/genie/spaces")
    if list_raw and isinstance(list_raw, str):
        try:
            list_raw = json.loads(list_raw)
        except json.JSONDecodeError:
            list_raw = None
    if list_raw and isinstance(list_raw, dict):
        for space in list_raw.get("spaces", []):
            if space.get("title") == display_name:
                existing_id = space.get("space_id", "")
                break

    if existing_id:
        print(f"  Space '{display_name}' already exists ({existing_id}) — updating...")
        payload = {"title": display_name, "description": description, "serialized_space": serialized}
        run_cli("api", "patch", f"/api/2.0/genie/spaces/{existing_id}", "--json", json.dumps(payload))
        space_id = existing_id
    else:
        payload = {"title": display_name, "description": description, "serialized_space": serialized}
        if wh_id:
            payload["warehouse_id"] = wh_id
        raw = run_cli("api", "post", "/api/2.0/genie/spaces", "--json", json.dumps(payload))
        if not raw:
            print("ERROR: Failed to create Genie space")
            sys.exit(1)
        if isinstance(raw, str):
            raw = json.loads(raw)
        space_id = raw.get("space_id", "") if isinstance(raw, dict) else ""
        if not space_id:
            print("ERROR: No space_id in response")
            sys.exit(1)

    print(f"\nGenie space {'updated' if existing_id else 'created'}: {space_id}")
    print(f"\nGENIE_SPACE_ID={space_id}")


if __name__ == "__main__":
    main()
