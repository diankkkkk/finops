"""
Create (or update) the 4 Helix Genie spaces from versioned templates, with
their FULL curation — tables, sample questions, AND the instructions / joins /
SQL expressions / trusted queries — applied via API (the `serialized_space`
blob). This is the reproducible replacement for the manual "paste Section B in
the Genie UI" step in docs/bundle/genie-knowledge.md.

Templates live in bundle/seed/genie/<key>.json (captured from the canonical
FEVM spaces, table refs flattened to __CATALOG__/__SCHEMA__ placeholders). The
script substitutes the target catalog/schema at install time, so a fresh
deployment to any flat schema works by setting two env vars.

Usage (scripts/setup.sh calls --ensure; the other modes are for manual use):
    # Idempotent: update the spaces in --ids that still exist, create the rest, write the id map.
    python bundle/seed/genie_spaces.py --ensure --ids bond-risk=01f...,... --out ids.json \
        --profile <profile> --warehouse <warehouse-id> --app-sp <app-sp-client-id>

    # Always create new spaces / only re-apply curation to given ids:
    python bundle/seed/genie_spaces.py --create ...
    python bundle/seed/genie_spaces.py --update --ids key=id,... ...

Env: HELIX_SEED_CATALOG, HELIX_SEED_SCHEMA (required).
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

from databricks.sdk import WorkspaceClient

GENIE_DIR = pathlib.Path(__file__).parent / "genie"
KEYS = ["bond-risk", "equity-markets", "stress-testing", "research"]


def load_template(key: str, catalog: str, schema: str) -> dict:
    doc = json.loads((GENIE_DIR / f"{key}.json").read_text())
    sub = lambda s: s.replace("__CATALOG__", catalog).replace("__SCHEMA__", schema)
    ss = json.loads(sub(doc["serialized_space"]))
    # The Genie export proto requires data_sources.tables sorted by identifier.
    # Flattening to a single schema reorders the original (schema-sorted) list,
    # so re-sort here.
    tables = (ss.get("data_sources") or {}).get("tables")
    if isinstance(tables, list):
        tables.sort(key=lambda t: t.get("identifier", ""))
    return {
        "title": doc["title"],
        "description": sub(doc.get("description", "")),
        "serialized_space": json.dumps(ss),
    }


def grant_can_edit(w: WorkspaceClient, space_id: str, app_sp: str) -> None:
    w.api_client.do(
        "PATCH",
        f"/api/2.0/permissions/genie/{space_id}",
        body={"access_control_list": [
            {"service_principal_name": app_sp, "permission_level": "CAN_EDIT"}
        ]},
    )


def create_space(w: WorkspaceClient, tpl: dict, warehouse: str, parent: str = "") -> str:
    body = {
        "title": tpl["title"],
        "description": tpl["description"],
        "warehouse_id": warehouse,
        "serialized_space": tpl["serialized_space"],
    }
    if parent:
        body["parent_path"] = parent
    r = w.api_client.do("POST", "/api/2.0/genie/spaces", body=body)
    return r["space_id"]


def update_space(w: WorkspaceClient, space_id: str, tpl: dict) -> None:
    # Omit the etag to skip optimistic-concurrency conflict detection — we are
    # the sole writer here and always overwrite with the template.
    # No title: re-sending it renames the space's workspace file, which fails if another space in
    # the same folder has that title. The title never changes in practice.
    body = {
        "description": tpl["description"],
        "serialized_space": tpl["serialized_space"],
    }
    w.api_client.do("PATCH", f"/api/2.0/genie/spaces/{space_id}", body=body)


def space_exists(w: WorkspaceClient, space_id: str) -> bool:
    try:
        w.api_client.do("GET", f"/api/2.0/genie/spaces/{space_id}")
        return True
    except Exception:  # noqa: BLE001 - deleted / never existed / no access
        return False


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ensure", action="store_true", help="Update existing (--ids) or create missing; idempotent.")
    p.add_argument("--create", action="store_true", help="Create new spaces.")
    p.add_argument("--update", action="store_true", help="Update existing spaces (needs --ids).")
    p.add_argument("--ids", default="", help="key=space_id,key=space_id,... (for --update).")
    p.add_argument("--out", default="", help="Write the key -> space_id map as JSON here.")
    p.add_argument("--parent", default="", help="Workspace folder for new spaces (one per install).")
    p.add_argument("--profile", required=True)
    p.add_argument("--warehouse", required=True)
    p.add_argument("--app-sp", required=True, help="App service principal client id")
    args = p.parse_args()

    catalog = os.environ["HELIX_SEED_CATALOG"]
    schema = os.environ["HELIX_SEED_SCHEMA"]
    w = WorkspaceClient(profile=args.profile)
    print(f"[genie] target {catalog}.{schema} on {args.profile} (warehouse {args.warehouse})")

    if args.ensure:
        ids = dict(kv.split("=", 1) for kv in args.ids.split(",") if kv and kv.split("=", 1)[1])
        mapping = {}
        for key in KEYS:
            tpl = load_template(key, catalog, schema)
            sid = ids.get(key)
            if sid and space_exists(w, sid):
                update_space(w, sid, tpl)
                action = "updated"
            else:
                sid = create_space(w, tpl, args.warehouse, args.parent)
                action = "created"
            grant_can_edit(w, sid, args.app_sp)
            mapping[key] = sid
            print(f"  ✓ {key}: {action} + granted CAN_EDIT -> {sid}")
        if args.out:
            pathlib.Path(args.out).write_text(json.dumps(mapping))
        return 0

    if args.update:
        ids = dict(kv.split("=", 1) for kv in args.ids.split(",") if kv)
        for key in KEYS:
            sid = ids.get(key)
            if not sid:
                print(f"  - {key}: no id given, skipping"); continue
            tpl = load_template(key, catalog, schema)
            update_space(w, sid, tpl)
            grant_can_edit(w, sid, args.app_sp)
            print(f"  ✓ {key}: updated + granted CAN_EDIT -> {sid}")
        return 0

    if args.create:
        mapping = {}
        for key in KEYS:
            tpl = load_template(key, catalog, schema)
            sid = create_space(w, tpl, args.warehouse)
            grant_can_edit(w, sid, args.app_sp)
            mapping[key] = sid
            print(f"  ✓ {key}: created + granted CAN_EDIT -> {sid}")
        print("\n[genie] use-cases.ts genieSpaceId mapping:")
        print(json.dumps(mapping, indent=2))
        return 0

    p.error("specify --ensure, --create or --update")


if __name__ == "__main__":
    sys.exit(main())
