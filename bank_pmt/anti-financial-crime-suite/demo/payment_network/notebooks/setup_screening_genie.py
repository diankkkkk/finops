"""Create/update the "AFC Screening — Ask the Data" Genie space over the payment_messages table and
grant the suite app's service principal CAN_RUN, so the Screening scene's "Ask the data (Genie)" link
works in THIS workspace. Idempotent: finds the space by title and updates it, else creates it.

Run:  python demo/payment_network/notebooks/setup_screening_genie.py \
          --profile fevm-afc --catalog afc_catalog --warehouse-id <id> --app-name afc-demo
Prints the space id; set it in the app (DEMO_SCREENING_GENIE_SPACE_ID) so the deep-link lights up.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import uuid

CATALOG, SCHEMA, WAREHOUSE_ID = "afc_catalog", "silver", ""
_PROFILE = "afc"
TITLE = "AFC Screening — Ask the Data"
# Single-schema mode folds silver into one physical schema with a silver_ table prefix.
_SINGLE = False
_DEMO_SCHEMA = ""


def _tbl(name: str) -> str:
    """Fully-qualified table — single-mode-aware (silver -> silver_ prefix in one demo schema)."""
    return f"{CATALOG}.{_DEMO_SCHEMA}.silver_{name}" if _SINGLE else f"{CATALOG}.{SCHEMA}.{name}"


def api(method: str, path: str, body: dict | None = None) -> dict:
    args = ["databricks", "api", method, path, "-p", _PROFILE]
    if body is not None:
        args += ["--json", json.dumps(body)]
    p = subprocess.run(args, capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit(f"API {method} {path} failed:\n{p.stderr}\n{p.stdout}")
    return json.loads(p.stdout) if p.stdout.strip() else {}


def _qid() -> str:
    return uuid.uuid4().hex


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


def build_serialized_space() -> dict:
    cols = ["payment_id", "customer_id", "account_id", "rail", "amount", "currency", "debtor_name",
            "creditor_name", "origin_state", "dest_state", "aml_score", "sanctions_score", "fraud_score",
            "screening_status", "verdict", "event_ts"]
    return {
        "version": 2,
        "data_sources": {"tables": [
            {"identifier": _tbl("payment_messages"),
             "column_configs": [{"column_name": c, "enable_format_assistance": True,
                                 "enable_entity_matching": True} for c in sorted(cols)]}]},
        "config": {"sample_questions": [{"id": _qid(), "question": [q]} for q in [
            "How many payments were screened, and what share passed?",
            "Which payments have the highest sanctions score?",
            "What is the screening pass rate by rail?",
            "Which destination states see the most payments?",
            "Show the largest payments that still cleared screening",
        ]]},
        "instructions": {
            "text_instructions": [{"id": _qid(), "content": [
                "Real-time payment screening. payment_messages holds screened payments with per-dimension ",
                "scores (aml_score, sanctions_score, fraud_score), a screening_status and a verdict. ",
                "Answer with the value first, then one line of context."]}],
            "example_question_sqls": [], "join_specs": []},
    }


def main():
    global _PROFILE, CATALOG, WAREHOUSE_ID, _SINGLE, _DEMO_SCHEMA
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=_PROFILE)
    ap.add_argument("--catalog", default=CATALOG)
    ap.add_argument("--warehouse-id", required=True)
    ap.add_argument("--schema-mode", default="multi", help="multi | single")
    ap.add_argument("--demo-schema", default="", help="single-mode physical schema")
    ap.add_argument("--parent-path", default="",
                    help="Workspace folder to create the space in (default: the current user's home)")
    ap.add_argument("--app-name", default="afc-demo",
                    help="App whose service principal is granted CAN_RUN on the space (blank to skip)")
    a = ap.parse_args()
    _PROFILE, CATALOG, WAREHOUSE_ID = a.profile, a.catalog, a.warehouse_id
    _SINGLE = (a.schema_mode or "multi").strip() == "single"
    _DEMO_SCHEMA = a.demo_schema.strip()
    if _SINGLE and not _DEMO_SCHEMA:
        raise SystemExit("--schema-mode single requires --demo-schema")

    serialized = json.dumps(build_serialized_space())
    description = "Ask the real-time payment screening data in plain English: volumes, scores, verdicts."
    parent = a.parent_path.strip()
    if not parent:
        parent = f"/Users/{api('get', '/api/2.0/preview/scim/v2/Me').get('userName')}"
    sid = find_space(TITLE)
    if sid:
        api("patch", f"/api/2.0/genie/spaces/{sid}",
            {"serialized_space": serialized, "title": TITLE, "description": description, "warehouse_id": WAREHOUSE_ID})
        action = "updated"
    else:
        p = subprocess.run(["databricks", "genie", "create-space", WAREHOUSE_ID, serialized,
                            "--title", TITLE, "--description", description, "--parent-path", parent,
                            "--output", "json", "-p", _PROFILE], capture_output=True, text=True)
        if p.returncode != 0:
            raise SystemExit(f"create-space failed:\n{p.stderr}\n{p.stdout}")
        sid = (json.loads(p.stdout) if p.stdout.strip() else {}).get("space_id", "")
        action = "created"

    if a.app_name:
        p = subprocess.run(["databricks", "apps", "get", a.app_name, "--output", "json", "-p", _PROFILE],
                           capture_output=True, text=True)
        sp = ""
        if p.returncode == 0 and p.stdout.strip():
            sp = (json.loads(p.stdout).get("service_principal_client_id") or "").strip()
        if not sp:
            raise SystemExit(f"could not resolve the service principal for app {a.app_name!r}.")
        api("patch", f"/api/2.0/permissions/genie/{sid}",
            {"access_control_list": [{"service_principal_name": sp, "permission_level": "CAN_RUN"}]})
        print(f"  granted app SP {sp} CAN_RUN on the space")
        _grant_rtm_job_view(sp)

    print(f"Genie space '{TITLE}' {action}: {sid}")
    print(f"\nSet in the app:  DEMO_SCREENING_GENIE_SPACE_ID={sid}")


def _grant_rtm_job_view(sp: str) -> None:
    """Grant the app SP CAN_VIEW on the RTM streaming job so the Screening scene's "Live payment
    stream" link can resolve to the specific job (the app lists jobs as its SP; without visibility it
    falls back to the generic /jobs list). Job is matched by name so no job id is hardcoded."""
    p = subprocess.run(["databricks", "jobs", "list", "--output", "json", "-p", _PROFILE],
                       capture_output=True, text=True)
    if p.returncode != 0 or not p.stdout.strip():
        print("  (skipped RTM job grant: could not list jobs)")
        return
    job_id = ""
    for j in json.loads(p.stdout):
        if "Payment Network live stream" in ((j.get("settings") or {}).get("name") or ""):
            job_id = str(j.get("job_id"))
            break
    if not job_id:
        print("  (skipped RTM job grant: 'Payment Network live stream' job not found)")
        return
    api("patch", f"/api/2.0/permissions/jobs/{job_id}",
        {"access_control_list": [{"service_principal_name": sp, "permission_level": "CAN_VIEW"}]})
    print(f"  granted app SP {sp} CAN_VIEW on RTM job {job_id}")


if __name__ == "__main__":
    main()
