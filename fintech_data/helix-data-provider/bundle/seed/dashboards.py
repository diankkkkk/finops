"""
Create + publish the 4 Helix AI/BI (Lakeview) dashboards from versioned
templates, and grant the app service principal access — reproducible
replacement for the manual dashboard setup. The app embeds these via
@databricks/aibi-client + /api/embed-token (which already reads DATABRICKS_HOST
and mints an SP all-apis token, so no app host edits are needed).

Templates live in bundle/seed/dashboards/<key>.json (captured from the
canonical FEVM dashboards, SQL refs flattened to __CATALOG__/__SCHEMA__
placeholders). Substituted with the target catalog/schema at install time.

Usage (scripts/setup.sh calls --ensure):
    # Idempotent: update + republish the dashboards in --ids that still exist, create the rest.
    python bundle/seed/dashboards.py --ensure --ids bond-risk=01f...,... --out ids.json \
        --profile <profile> --warehouse <warehouse-id> --app-sp <app-sp-client-id> \
        --parent /Workspace/Users/<you>/helix-assets/<app>

Env: HELIX_SEED_CATALOG, HELIX_SEED_SCHEMA (required).
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

from databricks.sdk import WorkspaceClient

DASH_DIR = pathlib.Path(__file__).parent / "dashboards"
KEYS = ["bond-risk", "equity-markets", "stress-testing", "research"]


def load_template(key: str, catalog: str, schema: str) -> dict:
    doc = json.loads((DASH_DIR / f"{key}.json").read_text())
    sub = lambda s: s.replace("__CATALOG__", catalog).replace("__SCHEMA__", schema)
    return {"display_name": doc["display_name"], "serialized_dashboard": sub(doc["serialized_dashboard"])}


def create_publish_grant(w: WorkspaceClient, tpl: dict, warehouse: str, parent: str, app_sp: str) -> str:
    body = {
        "display_name": tpl["display_name"],
        "serialized_dashboard": tpl["serialized_dashboard"],
        "warehouse_id": warehouse,
    }
    if parent:
        body["parent_path"] = parent
    r = w.api_client.do("POST", "/api/2.0/lakeview/dashboards", body=body)
    did = r["dashboard_id"]
    # Publish WITHOUT embedded credentials → the embed runs as the VIEWER
    # (the app passes the logged-in user's OBO token). Viewers in this app are
    # account users, who already have SELECT + warehouse + CAN_VIEW, so no SP
    # scoped-token mint or SP SELECT grant is needed.
    w.api_client.do("POST", f"/api/2.0/lakeview/dashboards/{did}/published",
                    body={"embed_credentials": False, "warehouse_id": warehouse})
    # Grant the app SP CAN_READ (harmless; viewers get access via the account
    # `users` group grant inherited on new dashboards).
    if app_sp:
        try:
            w.api_client.do("PATCH", f"/api/2.0/permissions/dashboards/{did}",
                            body={"access_control_list": [
                                {"service_principal_name": app_sp, "permission_level": "CAN_READ"}]})
        except Exception as e:
            print(f"    (grant warning: {str(e)[:100]})")
    return did


def dashboard_exists(w: WorkspaceClient, did: str) -> bool:
    try:
        d = w.api_client.do("GET", f"/api/2.0/lakeview/dashboards/{did}")
        return d.get("lifecycle_state") != "TRASHED"
    except Exception:  # noqa: BLE001 - deleted / never existed / no access
        return False


def update_publish_grant(w: WorkspaceClient, did: str, tpl: dict, warehouse: str, app_sp: str) -> None:
    w.api_client.do("PATCH", f"/api/2.0/lakeview/dashboards/{did}", body={
        "display_name": tpl["display_name"], "serialized_dashboard": tpl["serialized_dashboard"],
        "warehouse_id": warehouse})
    w.api_client.do("POST", f"/api/2.0/lakeview/dashboards/{did}/published",
                    body={"embed_credentials": False, "warehouse_id": warehouse})
    if app_sp:
        w.api_client.do("PATCH", f"/api/2.0/permissions/dashboards/{did}", body={"access_control_list": [
            {"service_principal_name": app_sp, "permission_level": "CAN_READ"}]})


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ensure", action="store_true", help="Update existing (--ids) or create missing; idempotent.")
    p.add_argument("--create", action="store_true")
    p.add_argument("--ids", default="", help="key=dashboard_id,... (for --ensure)")
    p.add_argument("--out", default="", help="Write the key -> dashboard_id map as JSON here.")
    p.add_argument("--profile", required=True)
    p.add_argument("--warehouse", required=True)
    p.add_argument("--app-sp", required=True, help="App service principal client id")
    p.add_argument("--parent", default="", help="Workspace folder for the dashboards.")
    args = p.parse_args()

    catalog = os.environ["HELIX_SEED_CATALOG"]
    schema = os.environ["HELIX_SEED_SCHEMA"]
    w = WorkspaceClient(profile=args.profile)
    print(f"[dash] target {catalog}.{schema} on {args.profile} (warehouse {args.warehouse})")
    if args.ensure:
        ids = dict(kv.split("=", 1) for kv in args.ids.split(",") if kv and kv.split("=", 1)[1])
        mapping = {}
        for key in KEYS:
            tpl = load_template(key, catalog, schema)
            did = ids.get(key)
            if did and dashboard_exists(w, did):
                update_publish_grant(w, did, tpl, args.warehouse, args.app_sp)
                action = "updated + republished"
            else:
                did = create_publish_grant(w, tpl, args.warehouse, args.parent, args.app_sp)
                action = "created + published"
            mapping[key] = did
            print(f"  ✓ {key}: {action} + granted -> {did}")
        if args.out:
            pathlib.Path(args.out).write_text(json.dumps(mapping))
        return 0
    if not args.create:
        p.error("specify --ensure or --create")
    mapping = {}
    for key in KEYS:
        tpl = load_template(key, catalog, schema)
        did = create_publish_grant(w, tpl, args.warehouse, args.parent, args.app_sp)
        mapping[key] = did
        print(f"  ✓ {key}: created + published + granted -> {did}")
    print("\n[dash] use-cases.ts dashboardId mapping:")
    print(json.dumps(mapping, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
