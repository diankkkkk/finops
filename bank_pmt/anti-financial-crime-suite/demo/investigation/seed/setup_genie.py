#!/usr/bin/env python3
"""Create/update the 'AFC Investigations — Ask the Ledger' Genie space over the investigation
case/decision tables (spec Scene 7 Panel F / Scene 6). The natural-language proof surface: a compliance
lead asks 'which cases did the agent recommend file_sar on', 'what did the human decide', in plain
English, and Genie answers from the governed tables — no hand-built dashboard (golden rule 9, native).

Reads only. Idempotent: finds an existing space by title and updates it, else creates it. Prints the
space id + URL; set INV_GENIE_SPACE_ID in the app so the 'Ask the ledger' deep-link lights up.

Run: python3 demo/investigation/seed/setup_genie.py --profile afc
"""
from __future__ import annotations
import os

import argparse
import json
import subprocess
import sys

CATALOG = "anti_financial_crime_catalog"
SCHEMA = "investigations_demo"
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
TITLE = "AFC Investigations — Ask the Ledger"
_PROFILE = "afc"
# Single-schema mode folds investigations_demo into one physical schema with an inv_ table prefix.
_SINGLE = False
_DEMO_SCHEMA = ""


def _tbl(name: str) -> str:
    """Fully-qualified investigation table — single-mode-aware (investigations_demo -> inv_ prefix)."""
    return f"{CATALOG}.{_DEMO_SCHEMA}.inv_{name}" if _SINGLE else f"{CATALOG}.{SCHEMA}.{name}"


def api(method: str, path: str, body: dict | None = None) -> dict:
    args = ["databricks", "api", method, path, "-p", _PROFILE]
    if body is not None:
        args += ["--json", json.dumps(body)]
    p = subprocess.run(args, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"API {method} {path} failed:\n{p.stderr}\n{p.stdout}")
    return json.loads(p.stdout) if p.stdout.strip() else {}


import uuid


def find_space(title: str) -> str:
    token = None
    while True:
        q = f"?page_token={token}" if token else ""
        body = api("get", f"/api/2.0/genie/spaces{q}")
        for s in body.get("spaces", []):
            if s.get("title") == title:
                return s.get("space_id", s.get("id", ""))
        token = body.get("next_page_token")
        if not token:
            return ""


def _qid() -> str:
    return uuid.uuid4().hex


def build_serialized_space() -> dict:
    """The Genie space definition (contract v2): data_sources.tables + config.sample_questions +
    instructions. Learned from an existing space via GET ?include_serialized_space=true."""
    tables = [
        (_tbl("v_agent_decisions"), ["recommendation", "investigation_risk", "confidence",
                                     "routed_for_review", "actor", "case_id"]),
        (_tbl("cases"), ["case_id", "case_type", "case_status", "case_priority", "customer_id"]),
        (_tbl("alerts"), ["alert_id", "case_id", "alert_score", "typology_code"]),
        (_tbl("ownership_structures"), ["parent_party_name", "child_party_name",
                                        "ownership_percentage", "chain_depth"]),
        (_tbl("transactions"), ["leg_key", "amount", "ramp_week", "transaction_type"]),
    ]
    return {
        "version": 2,
        "data_sources": {"tables": [
            {"identifier": ident,
             "column_configs": [{"column_name": c, "enable_format_assistance": True,
                                 "enable_entity_matching": True} for c in sorted(cols)]}
            for ident, cols in sorted(tables, key=lambda t: t[0])]},   # API requires sort by identifier
        "config": {"sample_questions": [{"id": _qid(), "question": [q]} for q in [
            "Which cases did the agent recommend file_sar on, and were they routed for human review?",
            "What is the agent's recommendation mix across the case queue?",
            "Show the beneficial-ownership chain and the effective ownership percentage",
            "How many transactions sit within 4% of the $10,000 CTR threshold?",
            "Which cases have an investigation risk of high?",
        ]]},
        "instructions": {
            "text_instructions": [{"id": _qid(), "content": [
                "AFC investigation ledger. The agent RECOMMENDS a next best action; a human disposes.\n",
                "v_agent_decisions has one row per agent_decision span (recommendation, investigation_risk, ",
                "confidence, routed_for_review), joined to cases on case_id. file_sar and exit_relationship ",
                "are always routed for human review. Every leg in transactions sits below the $10,000 CTR ",
                "threshold by construction (structuring). Answer with the value first, then one line of context."]}],
            "example_question_sqls": [], "join_specs": []},
    }


def main():
    global _PROFILE, CATALOG, WAREHOUSE_ID, _SINGLE, _DEMO_SCHEMA
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="afc")
    ap.add_argument("--catalog", default=CATALOG)
    ap.add_argument("--warehouse-id", default=WAREHOUSE_ID)
    ap.add_argument("--schema-mode", default="multi", help="multi | single")
    ap.add_argument("--demo-schema", default="", help="single-mode physical schema")
    ap.add_argument("--parent-path", default="",
                    help="Workspace folder to create the space in (default: the current user's home)")
    ap.add_argument("--app-name", default="afc-demo",
                    help="App whose service principal is granted CAN_RUN on the space (blank to skip)")
    a = ap.parse_args()
    _PROFILE = a.profile
    CATALOG = a.catalog
    WAREHOUSE_ID = a.warehouse_id
    _SINGLE = (a.schema_mode or "multi").strip() == "single"
    _DEMO_SCHEMA = a.demo_schema.strip()
    if _SINGLE and not _DEMO_SCHEMA:
        raise SystemExit("--schema-mode single requires --demo-schema")

    serialized = json.dumps(build_serialized_space())
    description = ("Ask the AFC investigation ledger in plain English: the agent's next-best-action "
                  "recommendations, the cases/alerts behind them, the beneficial-ownership chains, and the "
                  "transaction flow. The agent recommends; a human disposes.")
    # Default the space's parent folder to the current user's home (the hardcoded author path does not
    # exist in an arbitrary workspace).
    parent = a.parent_path.strip()
    if not parent:
        _me = api("get", "/api/2.0/preview/scim/v2/Me")
        parent = f"/Users/{_me.get('userName')}"

    sid = find_space(TITLE)
    if sid:
        api("patch", f"/api/2.0/genie/spaces/{sid}",
            {"serialized_space": serialized, "title": TITLE, "description": description,
             "warehouse_id": WAREHOUSE_ID})
        action = "updated"
    else:
        # create via the CLI create-space (WAREHOUSE_ID SERIALIZED_SPACE), which the API shape requires
        p = subprocess.run(["databricks", "genie", "create-space", WAREHOUSE_ID, serialized,
                            "--title", TITLE, "--description", description, "--parent-path", parent,
                            "--output", "json", "-p", _PROFILE], capture_output=True, text=True)
        if p.returncode != 0:
            raise SystemExit(f"create-space failed:\n{p.stderr}\n{p.stdout}")
        sid = (json.loads(p.stdout) if p.stdout.strip() else {}).get("space_id", "")
        action = "created"

    # The in-app "Ask the ledger" queries Genie as the app's service principal, so it needs CAN_RUN on
    # the space (creating the space does not grant the app SP). Resolve the SP from the app and grant it.
    if a.app_name:
        p = subprocess.run(["databricks", "apps", "get", a.app_name, "--output", "json", "-p", _PROFILE],
                           capture_output=True, text=True)
        sp = ""
        if p.returncode == 0 and p.stdout.strip():
            sp = (json.loads(p.stdout).get("service_principal_client_id") or "").strip()
        if not sp:
            raise SystemExit(f"could not resolve the service principal for app {a.app_name!r}; deploy the "
                             f"app first, or pass --app-name '' to skip and grant access manually.")
        api("patch", f"/api/2.0/permissions/genie/{sid}",
            {"access_control_list": [{"service_principal_name": sp, "permission_level": "CAN_RUN"}]})
        print(f"  granted app SP {sp} CAN_RUN on the space")

    print(f"Genie space '{TITLE}' {action}: {sid}")
    print(f"\nSet in the app so the deep-link lights up:  INV_GENIE_SPACE_ID={sid}")


if __name__ == "__main__":
    main()
